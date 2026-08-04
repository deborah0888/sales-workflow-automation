import asyncio
import time
import datetime
from sqlalchemy.orm import Session
from app.database.connection import SessionLocal
from app.database.models import Workflow, WorkflowStep
from app.services.notification import manager

# Import agents
from app.agents.planner import PlannerAgent
from app.agents.prioritizer import PrioritizerAgent
from app.agents.strategist import StrategistAgent
from app.agents.action import ActionAgent
from app.agents.verifier import VerifierAgent
from app.agents.janitor import JanitorAgent

async def run_workflow_orchestration(workflow_id: str, main_loop: asyncio.AbstractEventLoop = None):
    """
    Background worker that runs the multi-agent pipeline step-by-step.
    Persists state changes, handles self-correcting retry loops, and
    broadcasts logs live to connected websocket clients.

    This coroutine is expected to run inside its own dedicated event loop
    (see api/workflows.py, which schedules it via FastAPI's background-task
    thread pool rather than awaiting it directly on the main loop). That
    keeps this function's blocking, synchronous SQLAlchemy calls off the
    main event loop, so other API requests and existing websocket
    connections stay responsive while a workflow is running.

    `main_loop` is the *main* server event loop, where WebSocket objects
    managed by `manager` actually live. Since this function may be running
    on a different loop/thread, log broadcasts are dispatched back onto
    `main_loop` via `run_coroutine_threadsafe` rather than awaited directly.
    """
    db = SessionLocal()
    
    async def broadcast(agent_name: str, msg_type: str, message: str):
        """Deliver a broadcast on whichever loop owns the live websockets."""
        if main_loop is not None and main_loop is not asyncio.get_running_loop():
            future = asyncio.run_coroutine_threadsafe(
                manager.broadcast_log(workflow_id, agent_name, msg_type, message),
                main_loop,
            )
            # Wait for delivery without blocking this loop's other tasks.
            await asyncio.to_thread(future.result)
        else:
            await manager.broadcast_log(workflow_id, agent_name, msg_type, message)

    # Define a helper callback to broadcast logs in real-time
    async def log_callback(agent_name: str, msg_type: str, message: str):
        # 1. Broadcast via WebSocket (routed to the main loop if needed)
        await broadcast(agent_name, msg_type, message)
        
        # 2. Append text message to the current database step logs
        # We fetch the active step in a brief isolated block to prevent session conflicts
        try:
            step_db = db.query(WorkflowStep).filter(
                WorkflowStep.workflow_id == workflow_id,
                WorkflowStep.status == "running"
            ).first()
            if step_db:
                timestamp = datetime.datetime.utcnow().strftime("%H:%M:%S")
                log_line = f"[{timestamp}] [{msg_type.upper()}] {message}\n"
                if step_db.logs is None:
                    step_db.logs = ""
                step_db.logs += log_line
                db.commit()
        except Exception as db_err:
            print(f"Error logging to DB: {db_err}")

    try:
        # Load Workflow
        workflow = db.query(Workflow).filter(Workflow.id == workflow_id).first()
        if not workflow:
            print(f"Workflow {workflow_id} not found in database.")
            return

        workflow.status = "running"
        db.commit()
        
        shared_state = {
            "workflow_id": workflow_id,
            "goal": workflow.goal,
            "pipeline_stages": {}
        }
        
        # Instantiate agents
        planner = PlannerAgent()
        prioritizer = PrioritizerAgent()
        strategist = StrategistAgent()
        action = ActionAgent()
        verifier = VerifierAgent()
        janitor = JanitorAgent()
        
        pipeline = [
            ("Planner Agent", planner),
            ("Lead Prioritizer Agent", prioritizer),
            ("Sales Strategist Agent", strategist),
            ("Action Agent", action),
            ("Verification Agent", verifier),
            # CRM Janitor is run at the very end
        ]

        # Execute normal sequence
        step_index = 0
        while step_index < len(pipeline):
            agent_name, agent_instance = pipeline[step_index]
            
            # Create step record
            step_db = WorkflowStep(
                workflow_id=workflow_id,
                agent_name=agent_name,
                status="running",
                input_data=shared_state.copy(),
                started_at=datetime.datetime.utcnow(),
                retry_count=shared_state.get("leads_retry_count", {}).get("global", 0)
            )
            db.add(step_db)
            db.commit()
            
            await broadcast("System", "step_change", agent_name)
            
            start_time = time.time()
            
            try:
                # Execute agent
                shared_state = await agent_instance.execute(db, shared_state, log_callback)
                execution_time = time.time() - start_time
                
                # Update step success
                step_db.status = "completed"
                step_db.completed_at = datetime.datetime.utcnow()
                step_db.execution_time_seconds = float(execution_time)
                step_db.output_data = shared_state.copy()
                
                # Sync workflow shared state
                workflow.shared_state = shared_state
                db.commit()
                
            except Exception as agent_err:
                # Handle agent failure
                execution_time = time.time() - start_time
                step_db.status = "failed"
                step_db.completed_at = datetime.datetime.utcnow()
                step_db.execution_time_seconds = float(execution_time)
                step_db.logs = (step_db.logs or "") + f"\nCRITICAL ERROR EXECUTING AGENT: {agent_err}\n"
                
                workflow.status = "failed"
                db.commit()
                
                await log_callback(agent_name, "error", f"Fatal execution crash: {agent_err}")
                await broadcast("System", "workflow_failed", str(agent_err))
                return

            # Self-Correction / Reflection Retry Loop Hook:
            # If we just completed the Verifier Step and retry is required, we redirect step execution!
            if agent_name == "Verification Agent" and shared_state.get("retry_required"):
                await log_callback("System", "info", "Verifier requested retry loop. Re-scheduling Action Agent step.")
                
                # Increment a safety counter to avoid infinite loops
                global_retries = shared_state.setdefault("leads_retry_count", {}).setdefault("global", 0)
                if global_retries < 3:
                    shared_state["leads_retry_count"]["global"] = global_retries + 1
                    
                    # Instead of moving forward, we insert Action Agent and Verification Agent back into the pipeline!
                    # We inject them right after the current step index
                    pipeline.insert(step_index + 1, ("Action Agent", action))
                    pipeline.insert(step_index + 2, ("Verification Agent", verifier))
                else:
                    await log_callback("System", "error", "Max global pipeline retries reached. Moving to finalization.")

            step_index += 1

        # Final Step: CRM Janitor
        await broadcast("System", "step_change", "CRM Janitor Agent")
        step_db = WorkflowStep(
            workflow_id=workflow_id,
            agent_name="CRM Janitor Agent",
            status="running",
            input_data=shared_state.copy(),
            started_at=datetime.datetime.utcnow(),
            retry_count=0
        )
        db.add(step_db)
        db.commit()
        
        start_time = time.time()
        try:
            shared_state = await janitor.execute(db, shared_state, log_callback)
            execution_time = time.time() - start_time
            
            step_db.status = "completed"
            step_db.completed_at = datetime.datetime.utcnow()
            step_db.execution_time_seconds = float(execution_time)
            step_db.output_data = shared_state.copy()
            
            workflow.shared_state = shared_state
            workflow.status = "completed"
            db.commit()
            
            await broadcast("System", "workflow_completed", "Success")
            
        except Exception as janitor_err:
            execution_time = time.time() - start_time
            step_db.status = "failed"
            step_db.completed_at = datetime.datetime.utcnow()
            step_db.execution_time_seconds = float(execution_time)
            step_db.logs = (step_db.logs or "") + f"\nCRITICAL ERROR: {janitor_err}\n"
            
            workflow.status = "partial_success"
            db.commit()
            
            await log_callback("CRM Janitor Agent", "error", f"Janitor failed: {janitor_err}")
            await broadcast("System", "workflow_partial_success", str(janitor_err))

    except Exception as e:
        print(f"Orchestration fatal pipeline crash: {e}")
    finally:
        db.close()
