from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from datetime import datetime
from uuid import UUID

class WorkflowStepResponse(BaseModel):
    id: UUID
    agent_name: str
    status: str
    input_data: Dict[str, Any]
    output_data: Dict[str, Any]
    retry_count: int
    execution_time_seconds: Optional[float]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]

    class Config:
        from_attributes = True

class WorkflowCreate(BaseModel):
    goal: str

class WorkflowResponse(BaseModel):
    id: UUID
    goal: str
    status: str
    shared_state: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    steps: List[WorkflowStepResponse] = []

    class Config:
        from_attributes = True
