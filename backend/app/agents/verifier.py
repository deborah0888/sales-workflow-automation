import datetime

from sqlalchemy.orm import Session

from app.agents.base import BaseAgent
from app.database.models import Lead


class VerifierAgent(BaseAgent):
    MAX_RETRIES = 3
    RETRY_TARGET = "action"
    MEETING_SUCCESS_STATUSES = {
        "success",
        "pending",
        "test_proposal",
        "proposal_created",
        "proposal",
        "scheduled",
        "confirmed",
        # Phase 3: a meeting proposal awaiting human review, or one a human
        # has already reviewed, is a normal outcome — not a verifier failure.
        # Only "failed" (e.g. an unrecoverable .ics generation error) should
        # be flagged for retry.
        "pending_approval",
        "rejected",
    }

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
        execution_results = shared_state.get("execution_results", {})

        # Ensure retry_counts is a dict with string keys for lead IDs
        retry_counts = shared_state.get("leads_retry_count", {}) or {}
        # normalize keys to strings (do not mutate incoming object reference unexpectedly)
        retry_counts = {str(k): int(v) for k, v in retry_counts.items()}

        await self.log("Auditing action execution records...", log_callback)

        failed_leads = []
        successful_leads = []
        failure_reports = []

        # Iterate over execution_results (keys are lead ids; treat them as UUID strings)
        for lead_id, result in execution_results.items():
            # lead_id is kept as-is (string UUID)
            lead = (
                db.query(Lead)
                .filter(Lead.id == lead_id)
                .first()
            )

            if lead is None:
                await self.log(
                    f"Verifier: lead '{lead_id}' was not found in the database.",
                    log_callback,
                    message_type="warning",
                )

            email_result = result.get("email_sent", {})
            task_result = result.get("task_created", {})
            meeting_result = result.get("meeting_scheduled", {})

            email_ok = (email_result.get("status") == "success")
            task_ok = (task_result.get("status") == "success")

            meeting_status_val = (meeting_result.get("status") or "").lower()
            meeting_ok = meeting_status_val in self.MEETING_SUCCESS_STATUSES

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
                # keep lead_id as the original string UUID
                successful_leads.append(lead_id)
                continue

            failed_leads.append(
                {
                    "lead_id": lead_id,
                    "lead": lead,
                    "failures": failed_actions,
                }
            )

        # Prepare containers for retry decisions
        retry_lead_ids: list[str] = []

        if failed_leads:
            await self.log(
                (
                    "Verification detected execution failures "
                    f"for {len(failed_leads)} lead outreach records."
                ),
                log_callback,
                message_type="warning",
            )

            for failed_record in failed_leads:
                lead_id = failed_record["lead_id"]
                lead = failed_record["lead"]
                failures = failed_record["failures"]

                lead_key = str(lead_id)
                current_retries = retry_counts.get(lead_key, 0)

                lead_name = (
                    f"{lead.first_name} {lead.last_name}"
                    if lead is not None
                    else f"Lead {lead_id}"
                )

                # Split retryable vs permanent failures
                retryable_failures = [f for f in failures if f.get("retryable")]
                permanent_failures = [f for f in failures if not f.get("retryable")]

                # Log reflections and append to failure_reports (preserve original format)
                for failure in failures:
                    reflection_msg = (
                        f"Failure analysis for {lead_name}: "
                        f"action={failure['action']}, "
                        f"category={failure['category']}, "
                        f"retryable={failure['retryable']}, "
                        f"error='{failure['error']}'."
                    )

                    await self.log(reflection_msg, log_callback, message_type="warning")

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

                # Only queue retry when there are retryable failures and retries remain
                if retryable_failures and current_retries < self.MAX_RETRIES:
                    # increment per-lead retry count (use string key)
                    retry_counts[lead_key] = current_retries + 1
                    retry_lead_ids.append(lead_id)

                    await self.log(
                        (
                            f"Retry decision for {lead_name}: retryable failure detected. "
                            f"Retry attempt {current_retries + 1}/{self.MAX_RETRIES} queued."
                        ),
                        log_callback,
                        message_type="warning",
                    )
                elif retryable_failures:
                    await self.log(
                        (
                            f"Retry limit reached for {lead_name}. No additional automatic "
                            "execution pass will be queued."
                        ),
                        log_callback,
                        message_type="error",
                    )

        # Finalize shared_state retry indicators and verification stage flags
        if retry_lead_ids:
            # Queue retries (IDs as strings)
            shared_state["retry_lead_ids"] = retry_lead_ids
            shared_state["leads_retry_count"] = retry_counts
            shared_state["next_agent"] = self.RETRY_TARGET
            shared_state["retry_required"] = True
            shared_state.setdefault("pipeline_stages", {})["verification_completed"] = False

            await self.log(
                (
                    "Self-correction decision: queued "
                    f"{len(retry_lead_ids)} lead records with retryable failures for re-execution."
                ),
                log_callback,
            )
        else:
            # No retries queued — clean up any stale retry metadata
            shared_state.pop("retry_lead_ids", None)
            shared_state.pop("next_agent", None)
            shared_state["leads_retry_count"] = retry_counts
            shared_state["retry_required"] = False
            shared_state.setdefault("pipeline_stages", {})["verification_completed"] = True

            if failed_leads:
                await self.log(
                    (
                        "Verification completed with unresolved execution failures. "
                        "No eligible automatic retries remain."
                    ),
                    log_callback,
                    message_type="warning",
                )
            else:
                await self.log(
                    (
                        "Verification SUCCESS: All controlled email deliveries were accepted, "
                        "CRM follow-up tasks were created, and CRM meeting proposals were recorded."
                    ),
                    log_callback,
                )

        # Preserve the existing verification_report for backward compatibility
        shared_state["verification_report"] = {
            "verified_at": datetime.datetime.utcnow().isoformat() + "Z",
            "successful_leads": successful_leads,
            "failed_leads": [item["lead_id"] for item in failed_leads],
            "retry_lead_ids_queued": shared_state.get("retry_lead_ids", []),
            "failure_reports": failure_reports,
        }

        # Add the requested verification_summary structure while retaining verification_report
        shared_state["verification_summary"] = {
            "verified": successful_leads,
            "retrying": list(shared_state.get("retry_lead_ids", [])),
            "failed": [item["lead_id"] for item in failed_leads if item["lead_id"] not in shared_state.get("retry_lead_ids", [])],
            "retry_counts": shared_state.get("leads_retry_count", {}),
        }

        return shared_state

    @staticmethod
    def _build_failure(
        action: str,
        result: dict,
    ) -> dict:
        error = str(result.get("error") or "Unknown execution error").strip()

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
