from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class PendingMeetingResponse(BaseModel):
    """Shape used by the pending-approvals list and approve/reject responses."""

    id: UUID
    workflow_id: Optional[UUID]
    lead_id: UUID
    lead_name: str
    lead_company: Optional[str]
    title: str
    start_time: datetime
    end_time: datetime
    timezone: str
    status: str
    approval_reason: Optional[str]
    ics_file: Optional[str] = None
    download_name: Optional[str] = None
    calendar_error: Optional[str] = None
    invite_email_sent: Optional[bool] = None
    invite_email_error: Optional[str] = None

    class Config:
        from_attributes = True
