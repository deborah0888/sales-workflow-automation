import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List
from uuid import UUID

from app.database.connection import get_db
from app.database.models import Meeting
from app.schemas.meeting import PendingMeetingResponse
from app.services.calendar_invite import create_calendar_invite

router = APIRouter(prefix="/api/meetings", tags=["Meetings"])


def _to_response(meeting: Meeting) -> PendingMeetingResponse:
    lead = meeting.lead
    return PendingMeetingResponse(
        id=meeting.id,
        workflow_id=meeting.workflow_id,
        lead_id=meeting.lead_id,
        lead_name=f"{lead.first_name} {lead.last_name}" if lead else "Unknown",
        lead_company=lead.company if lead else None,
        title=meeting.title,
        start_time=meeting.start_time,
        end_time=meeting.end_time,
        timezone=meeting.timezone or "UTC",
        status=meeting.status,
        approval_reason=meeting.approval_reason,
        ics_file=meeting.ics_file,
        download_name=meeting.download_name,
        calendar_error=meeting.calendar_error,
    )


@router.get("/pending-approvals", response_model=List[PendingMeetingResponse])
def list_pending_approvals(db: Session = Depends(get_db)):
    """
    List all meeting proposals currently awaiting human approval.
    """
    meetings = (
        db.query(Meeting)
        .filter(Meeting.status == "pending_approval")
        .order_by(Meeting.created_at.asc())
        .all()
    )
    return [_to_response(m) for m in meetings]


@router.post("/{meeting_id}/approve", response_model=PendingMeetingResponse)
def approve_meeting(meeting_id: UUID, db: Session = Depends(get_db)):
    """
    Approve a pending meeting proposal and generate the .ics calendar invite.

    Idempotent: if the meeting is already scheduled (previously approved),
    this is a no-op that just returns the existing state rather than
    generating a second .ics file / duplicate event.
    """
    meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")

    # Idempotency guard: approving twice must not regenerate the invite.
    if meeting.status == "scheduled":
        return _to_response(meeting)

    if meeting.status != "pending_approval":
        raise HTTPException(
            status_code=409,
            detail=f"Meeting is in status '{meeting.status}' and cannot be approved.",
        )

    lead = meeting.lead
    if lead is None:
        raise HTTPException(status_code=500, detail="Meeting has no associated lead.")

    try:
        calendar_result = create_calendar_invite(
            lead_name=f"{lead.first_name} {lead.last_name}",
            lead_email=lead.email,
            meeting_title=meeting.title,
            meeting_description=meeting.approval_reason or "Sales meeting.",
            start_datetime=meeting.start_time,
            duration_minutes=int((meeting.end_time - meeting.start_time).total_seconds() // 60),
            workflow_id=str(meeting.workflow_id),
            lead_id=str(meeting.lead_id),
        )
    except Exception as exc:
        calendar_result = {"success": False, "error": str(exc)}

    if calendar_result.get("success"):
        meeting.status = "scheduled"
        meeting.approved_at = datetime.datetime.utcnow()
        meeting.ics_file = calendar_result.get("ics_file")
        meeting.download_name = calendar_result.get("download_name")
        meeting.calendar_error = None
    else:
        # Preserve the proposal as still-pending so it can be retried, rather
        # than silently losing it. Record the failure for visibility/retry.
        meeting.calendar_error = calendar_result.get("error", "Unknown .ics generation error")
        meeting.calendar_retry_count = (meeting.calendar_retry_count or 0) + 1
        db.commit()
        raise HTTPException(
            status_code=502,
            detail=f"Approval recorded, but calendar invite generation failed: {meeting.calendar_error}. "
            f"You can retry by approving again.",
        )

    db.commit()
    db.refresh(meeting)
    return _to_response(meeting)


@router.post("/{meeting_id}/reject", response_model=PendingMeetingResponse)
def reject_meeting(meeting_id: UUID, db: Session = Depends(get_db)):
    """
    Reject a pending meeting proposal. No calendar invite is created.
    A future workflow run may propose a new slot for the same lead.
    """
    meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")

    # Idempotent: rejecting an already-rejected meeting is a no-op.
    if meeting.status == "rejected":
        return _to_response(meeting)

    if meeting.status != "pending_approval":
        raise HTTPException(
            status_code=409,
            detail=f"Meeting is in status '{meeting.status}' and cannot be rejected.",
        )

    meeting.status = "rejected"
    meeting.rejected_at = datetime.datetime.utcnow()
    db.commit()
    db.refresh(meeting)
    return _to_response(meeting)
