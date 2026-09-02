from __future__ import annotations

import asyncio
import datetime
from typing import Any

import resend
from sqlalchemy.orm import Session

from app.agents.base import BaseAgent
from app.config import settings
from app.database.models import Email, Lead, Meeting, Task
from app.services.scheduling import compute_next_meeting_slot

RESEND_TEST_RECIPIENT = settings.TEST_RECIPIENT_EMAIL
RESEND_FROM_ADDRESS = "Sales Workflow <onboarding@resend.dev>"


def configure_resend() -> None:
    """
    Configure the Resend SDK using application settings.
    """
    api_key = settings.RESEND_API_KEY
    if not api_key:
        raise ValueError("RESEND_API_KEY is not configured.")
    resend.api_key = api_key


def send_resend_email(subject: str, body: str) -> tuple[bool, str | None, str | None]:
    """
    Submit a controlled test email through Resend.

    Returns:
        (success, provider_email_id, error_message)
    """
    try:
        configure_resend()

        response = resend.Emails.send({
            "from": RESEND_FROM_ADDRESS,
            "to": [RESEND_TEST_RECIPIENT],
            "subject": subject,
            "text": body,
        })

        provider_email_id = response.get("id")
        if not provider_email_id:
            return False, None, "Resend returned no email ID."

        return True, str(provider_email_id), None
    except Exception as error:
        return False, None, str(error)


def _deep_merge_dicts(existing: dict, update: dict) -> dict:
    """
    Recursively merge `update` into `existing`, updating only provided keys.
    Returns the merged dict (modifies existing in place).
    """
    for k, v in update.items():
        if isinstance(v, dict) and isinstance(existing.get(k), dict):
            existing[k] = _deep_merge_dicts(existing.get(k, {}), v)
        else:
            existing[k] = v
    return existing


class ActionAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Action Agent",
            system_instructions=(
                "You are the Action Execution Agent. "
                "You execute approved CRM outreach actions "
                "through configured external services and "
                "persist action records."
            ),
        )

    async def execute(self, db: Session, shared_state: dict, log_callback=None) -> dict:
        """
        Execute outreach actions for leads with retry-aware behavior and duplicate protection.

        Retry lifecycle (comments):
          Verifier
            ↓
          shared_state['retry_lead_ids']  # verifier queues per-lead retry IDs
            ↓
          Action Agent                      # this agent processes either retry_lead_ids or the full batch
            ↓
          execution_results merge           # Action merges only changed fields into execution_results
            ↓
          Verification                      # Verifier re-inspects execution_results and may request further retries

        Key behaviors:
        - Retry selection: if shared_state['retry_lead_ids'] exists and non-empty,
          only those lead IDs are processed (retry flow). Otherwise process the full
          selected_target_ids batch as before.
        - Duplicate protection: before creating Email/Task/Meeting rows, check the DB
          for an existing successful record for the same workflow_id + lead_id AND
          the stable action identifier (email subject / task title / meeting title).
          If found, skip creation to avoid duplicates.
        - execution_results merging: nested fields are merged deeply so existing
          nested metadata is preserved while updated fields are applied.
        - Per-lead rollback: if any DB operation fails while processing a lead,
          rollback the transaction for that lead, log the error, and continue with
          remaining leads.
        - Provider-based success: prefer provider_email_id (from provider API response)
          as primary indicator of successful delivery when deciding duplication/success,
          but do not expect a provider_email_id column in the Email model.
        - Keep blocking calls (Resend) inside asyncio.to_thread(...) to preserve
          asyncio compatibility for future timeouts.
        """

        # Parse retry_lead_ids defensively: convert each item individually and log invalid ones
        retry_ids_raw = shared_state.get("retry_lead_ids") or []
        retry_lead_ids: list[int] = []
        if retry_ids_raw:
            for rid in retry_ids_raw:
                try:
                    retry_lead_ids.append(int(rid))
                except Exception:
                    await self.log(f"Invalid retry_lead_id encountered and ignored: {rid}", log_callback, message_type="warning")

        selected_ids = shared_state.get("leads", {}).get("selected_target_ids", []) or []

        if retry_lead_ids:
            process_ids = retry_lead_ids
            await self.log(f"Retry mode: processing retry lead IDs: {process_ids}", log_callback)
        else:
            process_ids = selected_ids
            await self.log(f"Normal mode: processing selected target IDs: {process_ids}", log_callback)

        payloads = shared_state.get("outreach_payloads", {}) or {}
        workflow_id = shared_state.get("workflow_id")
        execution_results = shared_state.get("execution_results", {}) or {}

        # Use module-level UTC now
        now = datetime.datetime.utcnow()

        for lead_id in process_ids:
            # Per-lead transaction/rollback protection
            try:
                lead = db.query(Lead).filter(Lead.id == lead_id).first()
                if lead is None:
                    await self.log(f"Lead {lead_id} was not found. Skipping.", log_callback, message_type="warning")
                    continue

                # Get payload (assumed to be validated upstream by Strategist)
                raw_payload = payloads.get(str(lead_id)) or payloads.get(lead_id)
                if raw_payload is None:
                    await self.log(f"Outreach payload missing for {lead.first_name}. Skipping.", log_callback, message_type="warning")
                    continue

                # Safely extract fields with deterministic fallbacks (ActionAgent assumes validated payloads)
                email_draft = raw_payload.get("email_draft", {}) or {}
                email_subject_raw = email_draft.get("subject", "") or ""
                email_body_raw = email_draft.get("body", "") or ""

                next_task_payload = raw_payload.get("next_task", {}) or {}
                # Safe numeric parsing with defaults
                try:
                    next_task_due_days = int(next_task_payload.get("due_in_days", 3))
                except Exception:
                    next_task_due_days = 3
                next_task_title = next_task_payload.get("title", "Follow up")

                meeting_slot_payload = raw_payload.get("meeting_slot", {}) or {}
                try:
                    meeting_duration = int(meeting_slot_payload.get("duration_minutes", 30))
                except Exception:
                    meeting_duration = 30
                meeting_title = meeting_slot_payload.get("title", "Proposed meeting")

                outreach_strategy = raw_payload.get("outreach_strategy", "standard_outreach")

                # Existing execution result for this lead (may be empty)
                existing_result = execution_results.get(str(lead_id), {})
                existing_email = existing_result.get("email_sent", {})
                existing_task = existing_result.get("task_created", {})
                existing_meeting = existing_result.get("meeting_scheduled", {})

                # If everything previously succeeded, skip processing this lead
                # A meeting proposal counts as "already handled" once it's created and
                # awaiting/has received a human decision. Only "rejected" is excluded, so a
                # rejected proposal can be re-proposed on a future run (see Requirement: allow
                # another slot to be proposed later).
                MEETING_HANDLED_STATUSES = {"success", "pending_approval", "approved", "scheduled"}
                if (
                    existing_email.get("provider_email_id")
                    or existing_email.get("status") == "success"
                ) and existing_task.get("status") == "success" and existing_meeting.get("status") in MEETING_HANDLED_STATUSES:
                    await self.log(f"Lead {lead.first_name} already successfully processed. Skipping.", log_callback)
                    continue

                await self.log(f"Processing actions for {lead.first_name} {lead.last_name} ({lead.company})...", log_callback)

                # ---------------- Email duplicate detection ----------------
                need_send_email = True
                provider_email_id = existing_email.get("provider_email_id")
                email_status = existing_email.get("status", "skipped")
                email_sent_at = None
                found_existing_email_row = None

                # If provider_email_id present in execution_results, consider it success (no send)
                if provider_email_id:
                    need_send_email = False
                    email_status = "success"
                else:
                    # Optimized DB-level check: find a sent email with matching subject
                    expected_subject = "[CRM TEST] " + email_subject_raw
                    found_existing_email_row = db.query(Email).filter(
                        Email.lead_id == lead.id,
                        Email.workflow_id == workflow_id,
                        Email.status == "sent",
                        Email.subject == expected_subject,
                    ).first()

                    if found_existing_email_row:
                        # Populate email metadata from row (no provider_email_id column assumed)
                        email_status = "success"
                        need_send_email = False
                        email_sent_at = getattr(found_existing_email_row, "sent_at", None)

                new_email_row = None
                email_error = None

                if need_send_email:
                    # Build controlled test email content
                    email_subject = "[CRM TEST] " + email_subject_raw
                    email_body = (
                        "CONTROLLED CRM TEST DELIVERY\n"
                        "============================\n\n"
                        f"Synthetic Lead: {lead.first_name} {lead.last_name}\n"
                        f"Company: {lead.company}\n"
                        f"CRM Address: {lead.email}\n"
                        f"Workflow ID: {workflow_id}\n\n"
                        "Generated outreach content:\n\n"
                        f"{email_body_raw}"
                    )

                    # Execute email send in a thread (preserve asyncio compatibility)
                    email_success, provider_email_id, email_error = await asyncio.to_thread(
                        send_resend_email, email_subject, email_body
                    )

                    if email_success:
                        email_status = "success"
                        email_sent_at = now
                        await self.log(f"EMAIL API SUCCESS: Provider email ID: {provider_email_id}", log_callback)
                    else:
                        email_status = "failed"
                        email_sent_at = None
                        await self.log(f"EMAIL API FAILURE: Error: {email_error}", log_callback, message_type="warning")

                    # Persist email attempt row (Email model does not include provider_email_id column)
                    new_email_row = Email(
                        lead_id=lead.id,
                        workflow_id=workflow_id,
                        recipient_email=RESEND_TEST_RECIPIENT,
                        subject=email_subject,
                        body=email_body,
                        sent_at=email_sent_at,
                        status=("sent" if email_success else "failed"),
                        error_message=(email_error if email_error else None),
                    )
                    db.add(new_email_row)
                    db.flush()

                # ---------------- Task duplicate detection ----------------
                task_status = existing_task.get("status", "failed")
                task_id = existing_task.get("id")
                if email_status == "success":
                    # DB-level check: existing task with same workflow/lead/title
                    existing_task_row = db.query(Task).filter(
                        Task.lead_id == lead.id,
                        Task.workflow_id == workflow_id,
                        Task.title == next_task_title,
                    ).first()
                    if existing_task_row and existing_task_row.status in ("pending", "success"):
                        await self.log(f"Existing Task found for lead {lead.id} (task id={existing_task_row.id}). Skipping task creation.", log_callback)
                        task_status = "success"
                        task_id = str(existing_task_row.id)
                    else:
                        due_date = now + datetime.timedelta(days=next_task_due_days)
                        new_task = Task(
                            lead_id=lead.id,
                            workflow_id=workflow_id,
                            title=next_task_title,
                            description=f"Automated CRM task based on generated outreach strategy. Strategy: {outreach_strategy}",
                            due_date=due_date,
                            priority="high",
                            status="pending",
                        )
                        db.add(new_task)
                        db.flush()
                        task_status = "success"
                        task_id = str(new_task.id)
                        await self.log(f"TASK SUCCESS: CRM follow-up task created: '{new_task.title}'.", log_callback)
                else:
                    await self.log("DOWNSTREAM ACTIONS SKIPPED: Email not successful; skipping task and meeting.", log_callback, message_type="warning")

                # ---------------- Meeting proposal (Phase 3: approval-gated) ----------------
                # Action Agent creates a PENDING_APPROVAL proposal only. It must NOT call
                # create_calendar_invite() here — that happens later, from the approval API,
                # only after a human approves (see api/meetings.py).
                meeting_status = existing_meeting.get("status", "failed")
                meeting_id = existing_meeting.get("id")
                ics_file = existing_meeting.get("ics_file")
                download_name = existing_meeting.get("download_name")
                meeting_start_time = None
                meeting_end_time = None
                if email_status == "success":
                    existing_meeting_row = db.query(Meeting).filter(
                        Meeting.lead_id == lead.id,
                        Meeting.workflow_id == workflow_id,
                        Meeting.title == meeting_title,
                    ).first()
                    # A proposal already exists and hasn't been rejected/failed: don't create
                    # a duplicate. (Rejected/failed proposals fall through so a fresh slot can
                    # be proposed.)
                    if existing_meeting_row and existing_meeting_row.status in ("pending_approval", "scheduled", "confirmed"):
                        await self.log(f"Existing Meeting proposal found for lead {lead.id} (meeting id={existing_meeting_row.id}, status={existing_meeting_row.status}). Skipping.", log_callback)
                        meeting_status = existing_meeting_row.status
                        meeting_id = str(existing_meeting_row.id)
                        ics_file = existing_meeting_row.ics_file
                        download_name = existing_meeting_row.download_name
                        # Store as ISO strings, not raw datetime objects: shared_state gets
                        # persisted to a JSON column and raw datetimes aren't JSON-serializable.
                        meeting_start_time = existing_meeting_row.start_time.isoformat() if existing_meeting_row.start_time else None
                        meeting_end_time = existing_meeting_row.end_time.isoformat() if existing_meeting_row.end_time else None
                    else:
                        start_time = compute_next_meeting_slot(now=now)
                        end_time = start_time + datetime.timedelta(minutes=meeting_duration)
                        new_meeting = Meeting(
                            lead_id=lead.id,
                            workflow_id=workflow_id,
                            title=meeting_title,
                            start_time=start_time,
                            end_time=end_time,
                            timezone=settings.DEFAULT_MEETING_TIMEZONE if hasattr(settings, "DEFAULT_MEETING_TIMEZONE") else "UTC",
                            meeting_link=None,
                            status="pending_approval",
                            approval_reason=f"Recommended based on the lead's outreach strategy: {outreach_strategy}",
                        )
                        db.add(new_meeting)
                        db.flush()
                        meeting_status = "pending_approval"
                        meeting_id = str(new_meeting.id)
                        # ISO strings for the same JSON-serializability reason as above.
                        meeting_start_time = start_time.isoformat()
                        meeting_end_time = end_time.isoformat()

                        await self.log(
                            f"MEETING PROPOSAL CREATED (awaiting approval): '{meeting_title}' at {start_time.isoformat()}.",
                            log_callback,
                        )

                # ---------------- Meeting proposal (Phase 3: approval-gated) [END] ----------------

                # Build the per-lead update dict (only fields that are meaningful)
                lead_result_update = {
                    "email_sent": {
                        "status": email_status,
                        "id": str(new_email_row.id) if new_email_row and getattr(new_email_row, "id", None) else existing_email.get("id"),
                        "provider_email_id": provider_email_id or existing_email.get("provider_email_id"),
                        "error": None if email_status == "success" else (existing_email.get("error") if existing_email.get("error") else email_error),
                        "crm_recipient": lead.email,
                        "delivery_recipient": RESEND_TEST_RECIPIENT,
                        "provider": "resend",
                        "execution_mode": "controlled_test",
                    },
                    "task_created": {
                        "status": task_status,
                        "id": task_id,
                        "execution_mode": "database",
                    },
                    "meeting_scheduled": {
                        "status": meeting_status,
                        "id": meeting_id,
                        "ics_file": ics_file,
                        "download_name": download_name,
                        "start_time": meeting_start_time or (existing_meeting.get("start_time") if existing_meeting else None),
                        "end_time": meeting_end_time or (existing_meeting.get("end_time") if existing_meeting else None),
                        "execution_mode": "pending_approval",
                    },
                }

                # Deep-merge only updated fields into existing_result so nested metadata is preserved
                merged_lead_result = _deep_merge_dicts(existing_result.copy(), lead_result_update)
                execution_results[str(lead_id)] = merged_lead_result

                # Commit per-lead progress to persist partial results and enable safe retries
                db.commit()

            except Exception as lead_exc:
                # Per-lead rollback to avoid partial DB state leaking across leads
                try:
                    db.rollback()
                except Exception:
                    pass
                await self.log(f"Error processing lead {lead_id}: {lead_exc}", log_callback, message_type="error")
                # Continue with next lead despite the error
                continue

        # Persist merged results and mark actions stage complete
        shared_state["execution_results"] = execution_results
        shared_state.setdefault("pipeline_stages", {})["actions_completed"] = True

        await self.log("Controlled Resend action execution completed.", log_callback)

        # Remove stale retry metadata so it doesn't influence future runs
        shared_state.pop("retry_lead_ids", None)

        return shared_state
