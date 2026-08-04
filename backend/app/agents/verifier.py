import datetime

from sqlalchemy.orm import Session

from app.agents.base import BaseAgent
from app.database.models import Lead


class VerifierAgent(BaseAgent):
    MAX_RETRIES = 2

    def __init__(self):
        super().__init__(
            name="Verification Agent",
            system_instructions=(
                "You are the Verification Agent. "
                "Your role is to audit execution actions, "
                "classify failures, record reflection details, "
                "and determine whether failed actions should "
                "be retried."
            ),
        )

    async def execute(
        self,
        db: Session,
        shared_state: dict,
        log_callback=None,
    ) -> dict:
        execution_results = shared_state.get(
            "execution_results",
            {},
        )

        retry_counts = shared_state.get(
            "leads_retry_count",
            {},
        )

        await self.log(
            "Auditing action execution records...",
            log_callback,
        )

        failed_leads = []
        successful_leads = []
        failure_reports = []

        for lead_id, result in execution_results.items():
            lead = (
                db.query(Lead)
                .filter(Lead.id == lead_id)
                .first()
            )

            email_result = result.get(
                "email_sent",
                {},
            )

            task_result = result.get(
                "task_created",
                {},
            )

            meeting_result = result.get(
                "meeting_scheduled",
                {},
            )

            email_ok = (
                email_result.get("status") == "success"
            )

            task_ok = (
                task_result.get("status") == "success"
            )

            meeting_ok = (
                meeting_result.get("status") == "success"
            )

            failed_actions = []

            if not email_ok:
                failed_actions.append(
                    self._build_failure(
                        action="email_delivery",
                        result=email_result,
                    )
                )

            if not task_ok:
                failed_actions.append(
                    self._build_failure(
                        action="crm_task_creation",
                        result=task_result,
                    )
                )

            if not meeting_ok:
                failed_actions.append(
                    self._build_failure(
                        action="crm_meeting_proposal",
                        result=meeting_result,
                    )
                )

            if not failed_actions:
                successful_leads.append(lead_id)
                continue

            failed_leads.append(
                {
                    "lead_id": lead_id,
                    "lead": lead,
                    "failures": failed_actions,
                }
            )

        if failed_leads:
            await self.log(
                (
                    "Verification detected execution failures "
                    f"for {len(failed_leads)} lead outreach "
                    "records."
                ),
                log_callback,
                message_type="warning",
            )

            retry_lead_ids = []

            for failed_record in failed_leads:
                lead_id = failed_record["lead_id"]
                lead = failed_record["lead"]
                failures = failed_record["failures"]

                current_retries = retry_counts.get(
                    lead_id,
                    0,
                )

                lead_name = (
                    f"{lead.first_name} {lead.last_name}"
                    if lead is not None
                    else f"Lead {lead_id}"
                )

                retryable_failures = [
                    failure
                    for failure in failures
                    if failure["retryable"]
                ]

                permanent_failures = [
                    failure
                    for failure in failures
                    if not failure["retryable"]
                ]

                for failure in failures:
                    reflection_msg = (
                        f"Failure analysis for {lead_name}: "
                        f"action={failure['action']}, "
                        f"category={failure['category']}, "
                        f"retryable={failure['retryable']}, "
                        f"error='{failure['error']}'."
                    )

                    await self.log(
                        reflection_msg,
                        log_callback,
                        message_type="warning",
                    )

                    failure_reports.append(
                        {
                            "lead_id": lead_id,
                            "action": failure["action"],
                            "category": failure["category"],
                            "retryable": failure["retryable"],
                            "error": failure["error"],
                        }
                    )

                if permanent_failures:
                    await self.log(
                        (
                            f"{lead_name} has "
                            f"{len(permanent_failures)} "
                            "non-retryable execution failure(s). "
                            "Automatic retry will not be requested "
                            "for those actions."
                        ),
                        log_callback,
                        message_type="error",
                    )

                if (
                    retryable_failures
                    and current_retries < self.MAX_RETRIES
                ):
                    retry_counts[lead_id] = (
                        current_retries + 1
                    )

                    retry_lead_ids.append(lead_id)

                    await self.log(
                        (
                            f"Retry decision for {lead_name}: "
                            "retryable failure detected. "
                            f"Retry attempt "
                            f"{current_retries + 1}/"
                            f"{self.MAX_RETRIES} queued."
                        ),
                        log_callback,
                        message_type="warning",
                    )

                elif retryable_failures:
                    await self.log(
                        (
                            f"Retry limit reached for "
                            f"{lead_name}. No additional automatic "
                            "execution pass will be queued."
                        ),
                        log_callback,
                        message_type="error",
                    )

            if retry_lead_ids:
                shared_state["retry_required"] = True

                shared_state["retry_lead_ids"] = (
                    retry_lead_ids
                )

                shared_state["leads_retry_count"] = (
                    retry_counts
                )

                shared_state["pipeline_stages"][
                    "verification_completed"
                ] = False

                await self.log(
                    (
                        "Self-correction decision: queued "
                        f"{len(retry_lead_ids)} lead records "
                        "with retryable failures for "
                        "re-execution."
                    ),
                    log_callback,
                )

            else:
                shared_state["retry_required"] = False

                shared_state["retry_lead_ids"] = []

                shared_state["pipeline_stages"][
                    "verification_completed"
                ] = True

                await self.log(
                    (
                        "Verification completed with unresolved "
                        "execution failures. No eligible automatic "
                        "retries remain."
                    ),
                    log_callback,
                    message_type="warning",
                )

        else:
            shared_state["retry_required"] = False
            shared_state["retry_lead_ids"] = []

            shared_state["pipeline_stages"][
                "verification_completed"
            ] = True

            await self.log(
                (
                    "Verification SUCCESS: All controlled email "
                    "deliveries were accepted, CRM follow-up "
                    "tasks were created, and CRM meeting "
                    "proposals were recorded."
                ),
                log_callback,
            )

        shared_state["verification_report"] = {
            "verified_at": (
                datetime.datetime.utcnow().isoformat()
                + "Z"
            ),
            "successful_leads": successful_leads,
            "failed_leads": [
                item["lead_id"]
                for item in failed_leads
            ],
            "retry_lead_ids_queued": shared_state.get(
                "retry_lead_ids",
                [],
            ),
            "failure_reports": failure_reports,
        }

        return shared_state

    @staticmethod
    def _build_failure(
        action: str,
        result: dict,
    ) -> dict:
        error = str(
            result.get("error")
            or "Unknown execution error"
        ).strip()

        category, retryable = (
            VerifierAgent._classify_failure(
                action=action,
                error=error,
            )
        )

        return {
            "action": action,
            "category": category,
            "retryable": retryable,
            "error": error,
        }

    @staticmethod
    def _classify_failure(
        action: str,
        error: str,
    ) -> tuple[str, bool]:
        normalized_error = error.lower()

        if action == "email_delivery":
            if any(
                token in normalized_error
                for token in (
                    "timeout",
                    "timed out",
                    "connection",
                    "temporarily unavailable",
                    "rate limit",
                    "429",
                    "503",
                )
            ):
                return (
                    "transient_provider_error",
                    True,
                )

            if any(
                token in normalized_error
                for token in (
                    "invalid email",
                    "invalid recipient",
                    "recipient",
                    "validation",
                    "must be a string",
                    "domain",
                )
            ):
                return (
                    "recipient_or_payload_error",
                    False,
                )

            if any(
                token in normalized_error
                for token in (
                    "api key",
                    "unauthorized",
                    "authentication",
                    "401",
                    "403",
                )
            ):
                return (
                    "provider_configuration_error",
                    False,
                )

            return (
                "email_provider_error",
                False,
            )

        if action == "crm_task_creation":
            if any(
                token in normalized_error
                for token in (
                    "locked",
                    "timeout",
                    "temporarily unavailable",
                )
            ):
                return (
                    "transient_database_error",
                    True,
                )

            return (
                "crm_task_persistence_error",
                False,
            )

        if action == "crm_meeting_proposal":
            if any(
                token in normalized_error
                for token in (
                    "locked",
                    "timeout",
                    "temporarily unavailable",
                )
            ):
                return (
                    "transient_database_error",
                    True,
                )

            return (
                "crm_meeting_persistence_error",
                False,
            )

        return (
            "unknown_execution_error",
            False,
        )