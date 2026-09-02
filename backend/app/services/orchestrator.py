import asyncio
import time
import datetime
from typing import Optional, Dict
from sqlalchemy.orm import Session
from app.database.connection import SessionLocal
from app.database.models import Workflow, WorkflowStep
from app.services.notification import manager

# Import agents (instantiation is deferred to build_agent_registry)
from app.agents.planner import PlannerAgent
from app.agents.prioritizer import PrioritizerAgent
from app.agents.strategist import StrategistAgent
from app.agents.action import ActionAgent
from app.agents.verifier import VerifierAgent
from app.agents.janitor import JanitorAgent
from app.agents.reporter import ReporterAgent

# Deterministic default routing (static)
DEFAULT_NEXT = {
    "planner": "prioritizer",
    "prioritizer": "strategist",
    "strategist": "action",
    "action": "verifier",
    "verifier": "crm_janitor",
    "crm_janitor": None,
    "reporter": None,
}


def build_agent_registry() -> Dict[str, object]:
    """Instantiate and return the agent registry.

    Agents are created per-run to avoid shared mutable state across
    concurrent orchestrations.
    """
    return {
        "planner": PlannerAgent(),
        "prioritizer": PrioritizerAgent(),
        "strategist": StrategistAgent(),
        "action": ActionAgent(),
        "verifier": VerifierAgent(),
        "crm_janitor": JanitorAgent(),
        "reporter": ReporterAgent(),
    }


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

        shared_state: dict = {
            "workflow_id": workflow_id,
            "goal": workflow.goal,
            "pipeline_stages": {}
        }

        # Build per-run agent registry
        registry = build_agent_registry()

        # Start execution at the planner
        current_agent_key: Optional[str] = "planner"

        # Run until there is no next agent
        while current_agent_key is not None:
            if current_agent_key not in registry:
                await log_callback("System", "error", f"Unknown agent key in registry: {current_agent_key}. Aborting workflow.")
                workflow.status = "failed"
                db.commit()
                return

            agent_instance = registry[current_agent_key]
            agent_name = agent_instance.name

            # Create step record; keep retry_count at 0 until verifier/action handle per-lead retry bookkeeping
            step_db = WorkflowStep(
                workflow_id=workflow_id,
                agent_name=agent_name,
                status="running",
                input_data=shared_state.copy(),
                started_at=datetime.datetime.utcnow(),
                retry_count=0,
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

            # Determine next agent using deterministic routing rules.
            declared_next = shared_state.get("next_agent")
            next_agent_key = None

            if current_agent_key == "verifier":
                # Verification is the only agent allowed to request an alternate route.
                if declared_next is not None:
                    # Only accept an explicit request to route back to action
                    if declared_next == "action" and declared_next in registry:
                        next_agent_key = "action"
                        await log_callback("System", "info", "Verifier requested explicit routing to Action Agent.")
                    else:
                        # Invalid or unauthorized next_agent requested by verifier
                        await log_callback("System", "warning", f"Verifier attempted to route to invalid or unauthorized agent: '{declared_next}'. Ignoring and using default routing.")
                        next_agent_key = DEFAULT_NEXT.get(current_agent_key)
                elif shared_state.get("retry_required"):
                    # Backwards-compat: verifier may request retry using retry_required flag
                    next_agent_key = "action"
                    await log_callback("System", "info", "Verifier requested retry (retry_required). Routing back to Action Agent.")
                else:
                    next_agent_key = DEFAULT_NEXT.get(current_agent_key)
            elif current_agent_key == "planner" and shared_state.get("intent") == "report":
                # Planner is the only agent allowed to redirect the pipeline
                # to the read-only Reporter Agent, and only via the narrow
                # "intent" flag (not the generic next_agent override), so a
                # read-only classification can never send outreach/schedule
                # meetings/etc. All other planner outputs fall through to
                # the normal deterministic pipeline routing below.
                next_agent_key = "reporter"
                await log_callback("System", "info", "Planner classified this as a read-only report request. Routing directly to Reporter Agent.")
            else:
                # For all other agents, ignore any declared next_agent and follow default routing.
                if declared_next is not None:
                    # Only log a warning if another agent attempted to override routing
                    await log_callback("System", "warning", f"Ignored unauthorized next_agent set by {agent_name}: '{declared_next}'. Using default routing.")
                next_agent_key = DEFAULT_NEXT.get(current_agent_key)

            # Clear any declared next_agent to avoid accidental reuse on subsequent steps
            shared_state.pop("next_agent", None)

            # Advance to next agent
            current_agent_key = next_agent_key

        # End of agent walk. The deterministic routing graph ensures crm_janitor is executed
        # as one of the steps in the loop. Mark the workflow completed and broadcast the event.
        workflow.status = "completed"
        workflow.shared_state = shared_state
        db.commit()

        await broadcast(
            "System",
            "workflow_completed",
            "Workflow completed successfully."
        )

    except Exception as e:
        print(f"Orchestration fatal pipeline crash: {e}")
    finally:
        db.close()
