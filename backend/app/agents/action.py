import asyncio
import datetime

import resend
from sqlalchemy.orm import Session

from app.agents.base import BaseAgent
from app.config import settings
from app.database.models import Email, Lead, Meeting, Task

RESEND_TEST_RECIPIENT = (
    settings.TEST_RECIPIENT_EMAIL
)
RESEND_FROM_ADDRESS = (
    "Sales Workflow <onboarding@resend.dev>"
)


def configure_resend() -> None:
    """
    Configure the Resend SDK using application settings.
    """

    api_key = settings.RESEND_API_KEY

    if not api_key:
        raise ValueError(
            "RESEND_API_KEY is not configured."
        )

    resend.api_key = api_key


def send_resend_email(
    subject: str,
    body: str,
) -> tuple[bool, str | None, str | None]:
    """
    Submit a controlled test email through Resend.

    Returns:
        success
        provider_email_id
        error_message
    """

    try:
        configure_resend()

        response = resend.Emails.send(
            {
                "from": RESEND_FROM_ADDRESS,
                "to": [
                    RESEND_TEST_RECIPIENT
                ],
                "subject": subject,
                "text": body,
            }
        )

        provider_email_id = response.get("id")

        if not provider_email_id:
            return (
                False,
                None,
                "Resend returned no email ID.",
            )

        return (
            True,
            str(provider_email_id),
            None,
        )

    except Exception as error:
        return (
            False,
            None,
            str(error),
        )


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

    async def execute(
        self,
        db: Session,
        shared_state: dict,
        log_callback=None,
    ) -> dict:
        selected_ids = shared_state[
            "leads"
        ]["selected_target_ids"]

        payloads = shared_state[
            "outreach_payloads"
        ]

        workflow_id = shared_state.get(
            "workflow_id"
        )

        await self.log(
            (
                "Starting controlled Resend action execution "
                f"for {len(selected_ids)} leads..."
            ),
            log_callback,
        )

        await self.log(
            (
                "TEST DELIVERY MODE: Generated outreach will "
                "be submitted through the Resend API using a "
                "provider test recipient. Synthetic CRM email "
                "addresses will not receive messages."
            ),
            log_callback,
            message_type="warning",
        )

        if "leads_retry_count" not in shared_state:
            shared_state["leads_retry_count"] = {
                str(lead_id): 0
                for lead_id in selected_ids
            }

        execution_results = shared_state.get(
            "execution_results",
            {},
        )

        now = datetime.datetime.utcnow()

        for lead_id in selected_ids:
            lead = (
                db.query(Lead)
                .filter(Lead.id == lead_id)
                .first()
            )

            if lead is None:
                await self.log(
                    (
                        f"Lead {lead_id} was not found. "
                        "Skipping."
                    ),
                    log_callback,
                    message_type="warning",
                )
                continue

            payload = payloads.get(
                str(lead_id)
            )

            if payload is None:
                await self.log(
                    (
                        "Outreach payload missing for "
                        f"{lead.first_name}. Skipping."
                    ),
                    log_callback,
                    message_type="warning",
                )
                continue

            existing_result = execution_results.get(
                str(lead_id)
            )

            if existing_result:
                email_result = existing_result.get(
                    "email_sent",
                    {},
                )

                task_result = existing_result.get(
                    "task_created",
                    {},
                )

                meeting_result = existing_result.get(
                    "meeting_scheduled",
                    {},
                )

                if (
                    email_result.get("status") == "success"
                    and task_result.get("status") == "success"
                    and meeting_result.get("status") == "success"
                ):
                    await self.log(
                        (
                            f"Lead {lead.first_name} already "
                            "successfully processed. Skipping."
                        ),
                        log_callback,
                    )
                    continue

            await self.log(
                (
                    "Processing actions for "
                    f"{lead.first_name} "
                    f"{lead.last_name} "
                    f"({lead.company})..."
                ),
                log_callback,
            )

            email_subject = (
                "[CRM TEST] "
                + payload["email_draft"]["subject"]
            )

            email_body = (
                "CONTROLLED CRM TEST DELIVERY\n"
                "============================\n\n"
                f"Synthetic Lead: "
                f"{lead.first_name} {lead.last_name}\n"
                f"Company: {lead.company}\n"
                f"CRM Address: {lead.email}\n"
                f"Workflow ID: {workflow_id}\n\n"
                "Generated outreach content:\n\n"
                f"{payload['email_draft']['body']}"
            )

            (
                email_success,
                provider_email_id,
                email_error,
            ) = await asyncio.to_thread(
                send_resend_email,
                subject=email_subject,
                body=email_body,
            )

            if email_success:
                email_status = "sent"
                email_sent_at = now

                await self.log(
                    (
                        "EMAIL API SUCCESS: Resend accepted "
                        "the controlled test delivery. "
                        "Provider email ID: "
                        f"{provider_email_id}"
                    ),
                    log_callback,
                )

            else:
                email_status = "failed"
                email_sent_at = None

                await self.log(
                    (
                        "EMAIL API FAILURE: Resend rejected "
                        "the controlled test delivery. "
                        f"Error: {email_error}"
                    ),
                    log_callback,
                    message_type="warning",
                )

            new_email = Email(
                lead_id=lead.id,
                workflow_id=workflow_id,
                recipient_email=(
                    RESEND_TEST_RECIPIENT
                ),
                subject=email_subject,
                body=email_body,
                sent_at=email_sent_at,
                status=email_status,
                error_message=email_error,
            )

            db.add(new_email)
            db.flush()

            task_status = "failed"
            task_id = None

            meeting_status = "failed"
            meeting_id = None

            if email_success:
                due_date = (
                    now
                    + datetime.timedelta(
                        days=payload[
                            "next_task"
                        ]["due_in_days"]
                    )
                )

                new_task = Task(
                    lead_id=lead.id,
                    workflow_id=workflow_id,
                    title=(
                        payload["next_task"]["title"]
                    ),
                    description=(
                        "Automated CRM task based on "
                        "generated outreach strategy. "
                        f"Strategy: "
                        f"{payload['outreach_strategy']}"
                    ),
                    due_date=due_date,
                    priority="high",
                    status="pending",
                )

                db.add(new_task)
                db.flush()

                task_status = "success"
                task_id = str(new_task.id)

                await self.log(
                    (
                        "TASK SUCCESS: CRM follow-up task "
                        f"created: '{new_task.title}'."
                    ),
                    log_callback,
                )

                start_time = (
                    now
                    + datetime.timedelta(
                        days=5,
                        hours=3,
                    )
                )

                end_time = (
                    start_time
                    + datetime.timedelta(
                        minutes=payload[
                            "meeting_slot"
                        ]["duration_minutes"]
                    )
                )

                new_meeting = Meeting(
                    lead_id=lead.id,
                    workflow_id=workflow_id,
                    title=(
                        payload["meeting_slot"]["title"]
                    ),
                    start_time=start_time,
                    end_time=end_time,
                    meeting_link=(
                        "test-calendar://"
                        f"{workflow_id}/{lead.id}"
                    ),
                    status="test_proposal",
                )

                db.add(new_meeting)
                db.flush()

                meeting_status = "success"
                meeting_id = str(new_meeting.id)

                await self.log(
                    (
                        "MEETING TEST PROPOSAL: CRM meeting "
                        "proposal created. No external calendar "
                        "event was scheduled."
                    ),
                    log_callback,
                )

            else:
                await self.log(
                    (
                        "DOWNSTREAM ACTIONS SKIPPED: Email API "
                        "submission failed, so task and meeting "
                        "actions were not created."
                    ),
                    log_callback,
                    message_type="warning",
                )

            execution_results[str(lead_id)] = {
                "email_sent": {
                    "status": (
                        "success"
                        if email_success
                        else "failed"
                    ),
                    "id": str(new_email.id),
                    "provider_email_id": (
                        provider_email_id
                    ),
                    "error": email_error,
                    "crm_recipient": lead.email,
                    "delivery_recipient": (
                        RESEND_TEST_RECIPIENT
                    ),
                    "provider": "resend",
                    "execution_mode": (
                        "controlled_test"
                    ),
                },
                "task_created": {
                    "status": task_status,
                    "id": task_id,
                    "execution_mode": "database",
                },
                "meeting_scheduled": {
                    "status": meeting_status,
                    "id": meeting_id,
                    "execution_mode": (
                        "test_proposal"
                    ),
                },
            }

        db.commit()

        shared_state["execution_results"] = (
            execution_results
        )

        shared_state["pipeline_stages"][
            "actions_completed"
        ] = True

        await self.log(
            (
                "Controlled Resend action execution "
                "completed."
            ),
            log_callback,
        )

        return shared_state