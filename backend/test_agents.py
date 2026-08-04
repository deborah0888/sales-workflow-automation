import asyncio
import sys
import os
import uuid

# Add parent directory to path to allow absolute imports
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.database.connection import SessionLocal
from app.database.models import Lead, Workflow
from app.agents.planner import PlannerAgent
from app.agents.prioritizer import PrioritizerAgent
from app.agents.strategist import StrategistAgent
from app.agents.action import ActionAgent
from app.agents.verifier import VerifierAgent
from app.agents.janitor import JanitorAgent

async def mock_log_callback(agent_name, msg_type, message):
    print(f"[{msg_type.upper()}] {agent_name}: {message}")

async def run_agents_test():
    print("Initializing Agent State Machine test...")
    db = SessionLocal()
    
    try:
        # Check database
        lead_count = db.query(Lead).count()
        if lead_count == 0:
            print("Error: CRM database has no leads. Run seed.py first.")
            sys.exit(1)
            
        # Create a mock workflow record for testing
        workflow = Workflow(
            goal="Increase conversions for inactive leads",
            status="running",
            shared_state={}
        )
        db.add(workflow)
        db.commit()
        
        shared_state = {
            "workflow_id": str(workflow.id),
            "goal": workflow.goal
        }
        
        # 1. Instantiate agents
        planner = PlannerAgent()
        prioritizer = PrioritizerAgent()
        strategist = StrategistAgent()
        action = ActionAgent()
        verifier = VerifierAgent()
        janitor = JanitorAgent()
        
        print("\n=== STEP 1: PLANNER ===")
        shared_state = await planner.execute(db, shared_state, mock_log_callback)
        
        print("\n=== STEP 2: PRIORITIZER ===")
        shared_state = await prioritizer.execute(db, shared_state, mock_log_callback)
        
        print("\n=== STEP 3: STRATEGIST ===")
        shared_state = await strategist.execute(db, shared_state, mock_log_callback)
        
        print("\n=== STEP 4: ACTION (FIRST PASS - FAILURE INJECTION) ===")
        shared_state = await action.execute(db, shared_state, mock_log_callback)
        
        print("\n=== STEP 5: VERIFIER (FIRST PASS) ===")
        shared_state = await verifier.execute(db, shared_state, mock_log_callback)
        
        # Check if retry was triggered
        if shared_state.get("retry_required"):
            print("\n>>> SUCCESS: Verifier successfully detected failure and requested retry!")
            print(f">>> Leads queued for retry: {shared_state['retry_lead_ids']}")
            
            print("\n=== STEP 6: ACTION (SECOND PASS - RETRY EXECUTION) ===")
            # Re-run Action Agent which will process only the retry lead IDs
            shared_state = await action.execute(db, shared_state, mock_log_callback)
            
            print("\n=== STEP 7: VERIFIER (SECOND PASS) ===")
            shared_state = await verifier.execute(db, shared_state, mock_log_callback)
            
        print("\n=== STEP 8: CRM JANITOR ===")
        shared_state = await janitor.execute(db, shared_state, mock_log_callback)
        
        print("\n=== FINAL TEST REPORT ===")
        print(shared_state["janitor_report"]["markdown_report"])
        
        # Update workflow record
        workflow.shared_state = shared_state
        workflow.status = "completed"
        db.commit()
        print("\nMulti-Agent engine state-machine test completed successfully!")
        
    except Exception as e:
        print(f"Error during agent testing: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        db.close()

if __name__ == "__main__":
    asyncio.run(run_agents_test())
