import asyncio

from fastapi import APIRouter, Depends, BackgroundTasks, WebSocket, WebSocketDisconnect, HTTPException, status
from sqlalchemy.orm import Session
from typing import List
from uuid import UUID
from app.database.connection import get_db
from app.database.models import Workflow
from app.schemas.workflow import WorkflowCreate, WorkflowResponse
from app.services.orchestrator import run_workflow_orchestration
from app.services.notification import manager

router = APIRouter(prefix="/api/workflows", tags=["Workflows"])


def _run_orchestration_sync(workflow_id: str, main_loop: asyncio.AbstractEventLoop) -> None:
    """
    Synchronous entry point for FastAPI's BackgroundTasks.

    Because this is a plain (non-async) function, Starlette runs it in its
    background-task thread pool rather than awaiting it on the main event
    loop. `asyncio.run` gives the orchestration its own event loop on that
    worker thread, so all the orchestrator's blocking SQLAlchemy calls stay
    off the main loop that serves other requests and existing websocket
    connections. `main_loop` lets the orchestrator safely deliver log
    broadcasts back onto the loop where the actual WebSocket objects live.
    """
    asyncio.run(run_workflow_orchestration(workflow_id, main_loop=main_loop))


@router.post("", response_model=WorkflowResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_workflow(payload: WorkflowCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """
    Create a new autonomous sales workflow run and trigger it in the background.
    """
    new_wf = Workflow(
        goal=payload.goal,
        status="pending",
        shared_state={}
    )
    db.add(new_wf)
    db.commit()
    db.refresh(new_wf)
    
    # Queue orchestrator to run in FastAPI's background-task thread pool,
    # off the main event loop (see _run_orchestration_sync above).
    main_loop = asyncio.get_running_loop()
    background_tasks.add_task(_run_orchestration_sync, str(new_wf.id), main_loop)
    
    return new_wf

@router.get("", response_model=List[WorkflowResponse])
def list_workflows(db: Session = Depends(get_db)):
    """
    List all previous workflow runs.
    """
    return db.query(Workflow).order_by(Workflow.created_at.desc()).all()

@router.get("/{id}", response_model=WorkflowResponse)
def get_workflow(id: UUID, db: Session = Depends(get_db)):
    """
    Get current execution status, steps, and logs of a workflow run.
    """
    wf = db.query(Workflow).filter(Workflow.id == id).first()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return wf

@router.websocket("/{id}/logs")
async def websocket_endpoint(websocket: WebSocket, id: UUID):
    """
    WebSocket channel to subscribe to real-time agent execution thoughts and logs.
    """
    workflow_str_id = str(id)
    await manager.connect(workflow_str_id, websocket)
    try:
        # Keep connection open. We only expect to send data to client, but listen for disconnects
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(workflow_str_id, websocket)
    except Exception:
        manager.disconnect(workflow_str_id, websocket)
