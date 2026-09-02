import asyncio
import json

from sqlalchemy.orm import Session

from app.rag.retriever import aretrieve_context

from app.agents.base import BaseAgent
from app.database.models import Lead, Interaction


class StrategistAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Sales Strategist Agent",
            system_instructions="""
You are a B2B CRM sales strategist and email copywriter.

Your job is to create concise, personalized outreach for one lead.

Use only the lead details, campaign goal, and interaction history
provided by the user.

Important rules:

1. Align the outreach with the campaign goal.
2. Use interaction history only when it is explicitly provided.
3. Never invent products, product launches, discounts, statistics,
   pricing details, or previous customer interests.
4. Do not claim that a lead discussed a topic unless the interaction
   history supports that claim.
5. Keep the email concise and professional.
6. The email body must be under 130 words.
7. Do not use Markdown.
8. Sign the email off as "Best regards,\nSalesFlow Team" — never use
   a placeholder like [Your Name] or invent a person's name.
9. Return only valid JSON.

Use exactly this JSON structure:

{
    "outreach_strategy": "short strategy",
    "email_draft": {
        "subject": "short subject",
        "body": "email body"
    },
    "next_task": {
        "title": "follow-up task title",
        "due_in_days": 3
    },
    "meeting_slot": {
        "title": "meeting title",
        "duration_minutes": 15
    }
}
""",
        )

    async def execute(
        self,
        db: Session,
        shared_state: dict,
        log_callback=None,
    ) -> dict:
        selected_ids = shared_state["leads"]["selected_target_ids"]

        campaign_goal = shared_state.get(
            "goal",
            "Re-engage selected sales leads",
        )

        await self.log(
            (
                "Formulating outreach strategies for "
                f"{len(selected_ids)} leads..."
            ),
            log_callback,
        )

        # ------------------------------------------------------------
        # PHASE 0: Bulk-fetch leads + interactions up front.
        # Replaces what used to be 2 DB round trips PER lead (executed
        # sequentially inside the loop) with 2 queries total.
        # ------------------------------------------------------------
        # NOTE: the custom GUID column type returns uuid.UUID objects from
        # the DB (see database/models.py: process_result_value), but
        # selected_ids (from ml_pipeline.py) are plain strings
        # (str(lead.id)). A dict keyed by the raw ORM object would silently
        # never match a string lookup, so every key here is normalized to
        # str() explicitly.
        leads_by_id = {
            str(lead.id): lead
            for lead in db.query(Lead)
            .filter(Lead.id.in_(selected_ids))
            .all()
        }

        all_interactions = (
            db.query(Interaction)
            .filter(Interaction.lead_id.in_(selected_ids))
            .order_by(Interaction.interaction_date.desc())
            .all()
        )

        interactions_by_lead = {}
        for interaction in all_interactions:
            interactions_by_lead.setdefault(
                str(interaction.lead_id), []
            ).append(interaction)
        # Keep only the 5 most recent per lead (matches original .limit(5))
        for lead_id in interactions_by_lead:
            interactions_by_lead[lead_id] = interactions_by_lead[lead_id][:5]

        # ------------------------------------------------------------
        # PHASE 1: Build prompts/fallbacks for every lead. Pure
        # in-memory work, no I/O, so this stays a fast sequential loop.
        # ------------------------------------------------------------
        lead_jobs = []  # list of dicts carrying everything needed per lead

        for lead_id in selected_ids:
            lead = leads_by_id.get(lead_id)

            if lead is None:
                await self.log(
                    f"Lead {lead_id} was not found. Skipping.",
                    log_callback,
                    message_type="warning",
                )
                continue

            interactions = interactions_by_lead.get(lead_id, [])

            await self.log(
                (
                    "Analyzing recent history for "
                    f"{lead.first_name} {lead.last_name} "
                    f"({lead.company})..."
                ),
                log_callback,
            )

            history_lines = []

            for interaction in reversed(interactions):
                summary = interaction.summary or "No summary available"
                summary = " ".join(summary.split())

                if len(summary) > 220:
                    summary = summary[:217] + "..."

                history_lines.append(
                    (
                        f"[{interaction.interaction_date:%Y-%m-%d}] "
                        f"{interaction.type} / "
                        f"{interaction.direction} / "
                        f"sentiment={interaction.sentiment}: "
                        f"{summary}"
                    )
                )

            history_text = (
                "\n".join(history_lines)
                if history_lines
                else "No previous interactions available."
            )

            retrieval_focus = []
            goal_lower = campaign_goal.lower()

            if "enterprise" in goal_lower:
                retrieval_focus.extend(["enterprise", "pricing", "api"])
            elif "pricing" in goal_lower:
                retrieval_focus.extend(["pricing", "plans"])
            elif "follow" in goal_lower or "re-engage" in goal_lower:
                retrieval_focus.extend(["case study", "customer success"])
            else:
                retrieval_focus.extend(["company profile", "product features"])

            if lead.industry:
                retrieval_focus.append(lead.industry)

            retrieval_focus.append(lead.company)

            rag_query = " ".join(retrieval_focus)

            fallback_strategy = (
                f"Re-engage {lead.first_name} with a concise "
                "message aligned to the campaign goal: "
                f"{campaign_goal}. Avoid unsupported claims and "
                "invite a low-friction follow-up conversation."
            )

            fallback_email_body = (
                f"Hi {lead.first_name},\n\n"
                "I wanted to reconnect with you and the team at "
                f"{lead.company}. I thought it would be useful to "
                "check in and understand whether your priorities "
                "have changed since our previous contact.\n\n"
                "If reconnecting would be useful, I'd be happy to "
                "set up a brief 15-minute conversation.\n\n"
                "Best regards,\n"
                "Senior Sales Team"
            )

            fallback_json = {
                "outreach_strategy": fallback_strategy,
                "email_draft": {
                    "subject": f"Reconnecting with {lead.company}",
                    "body": fallback_email_body,
                },
                "next_task": {
                    "title": (
                        f"Follow up call with "
                        f"{lead.first_name} {lead.last_name}"
                    ),
                    "due_in_days": 3,
                },
                "meeting_slot": {
                    "title": f"15-minute reconnect with {lead.company}",
                    "duration_minutes": 15,
                },
            }

            lead_jobs.append(
                {
                    "lead": lead,
                    "history_text": history_text,
                    "rag_query": rag_query,
                    "fallback_json": fallback_json,
                }
            )

        if not lead_jobs:
            shared_state["outreach_payloads"] = {}
            shared_state["outreach_generation_sources"] = {}
            shared_state["pipeline_stages"]["strategy_completed"] = True
            return shared_state

        # ------------------------------------------------------------
        # PHASE 2: Retrieve RAG context for ALL leads concurrently.
        # aretrieve_context() doesn't touch the DB session, so this is
        # safe to fan out with asyncio.gather instead of awaiting each
        # lead's retrieval one at a time.
        # ------------------------------------------------------------
        rag_results = await asyncio.gather(
            *(aretrieve_context(job["rag_query"]) for job in lead_jobs)
        )

        for job, company_context in zip(lead_jobs, rag_results):
            job["company_context"] = company_context

        for job in lead_jobs:
            await self.log(
                (
                    f"Retrieved {len(job['company_context'])} "
                    f"characters of company knowledge "
                    f"for {job['lead'].company}"
                ),
                log_callback,
            )

        # ------------------------------------------------------------
        # PHASE 3: Build the final prompts, then run every LLM call
        # concurrently. query_llm() also doesn't touch the DB session,
        # so this is the same safe pattern as Phase 2. This is where
        # most of the wall-clock time used to go (N sequential LLM
        # round trips); now it's ~1 round trip's worth of latency
        # regardless of how many leads were selected.
        # ------------------------------------------------------------
        for job in lead_jobs:
            lead = job["lead"]
            job["prompt"] = f"""
            ===============================
            CAMPAIGN GOAL
            ===============================

            {campaign_goal}

            ===============================
            LEAD INFORMATION
            ===============================

            Name: {lead.first_name} {lead.last_name}

            Company: {lead.company}

            Industry: {lead.industry or "Unknown"}

            Employee Count: {lead.employee_count or "Unknown"}

            Lead Source: {lead.lead_source or "Unknown"}

            ===============================
            RECENT INTERACTIONS
            ===============================

            {job['history_text']}

            ===============================
            RETRIEVED COMPANY KNOWLEDGE
            ===============================

            {job['company_context']}

            ===============================
            YOUR TASK
            ===============================

            Generate ONE outreach strategy.

            Generate ONE personalized email.

            The campaign goal is the highest priority.

            Whenever you mention:

            - product features
            - pricing
            - integrations
            - company capabilities
            - customer success stories

            use ONLY the retrieved company knowledge above.

            Use interaction history ONLY when it is explicitly supported.

            Never invent:

            - pricing
            - product features
            - statistics
            - discounts
            - integrations
            - customer interests
            - previous conversations

            Return ONLY the required JSON object.
            """

        llm_results = await asyncio.gather(
            *(
                self.query_llm(job["prompt"], fallback_json=job["fallback_json"])
                for job in lead_jobs
            ),
            return_exceptions=True,
        )

        # ------------------------------------------------------------
        # PHASE 4: Process/validate/log results sequentially. Kept
        # sequential deliberately: log_callback and the shared `db`
        # session are not safe to hit concurrently from multiple
        # coroutines, and this phase is pure CPU + logging (fast)
        # rather than I/O-bound, so there's nothing to gain from
        # parallelizing it anyway.
        # ------------------------------------------------------------
        outreach_payloads = {}
        generation_sources = {}

        for job, llm_result in zip(lead_jobs, llm_results):
            lead = job["lead"]
            fallback_json = job["fallback_json"]

            if isinstance(llm_result, Exception):
                response_text, generation_source = (
                    json.dumps(fallback_json),
                    "fallback",
                )
            else:
                response_text, generation_source = llm_result

            fallback_reason = None

            try:
                parsed_payload = json.loads(response_text.strip())
            except json.JSONDecodeError as error:
                generation_source = "fallback"
                fallback_reason = "invalid_json"
                parsed_payload = fallback_json

                await self.log(
                    (
                        "LLM response contained invalid JSON for "
                        f"{lead.first_name}: {error}. "
                        "Using deterministic fallback."
                    ),
                    log_callback,
                    message_type="warning",
                )
            else:
                try:
                    self._validate_payload(parsed_payload)
                except ValueError as error:
                    generation_source = "fallback"
                    fallback_reason = "validation_failure"
                    parsed_payload = fallback_json

                    await self.log(
                        (
                            "LLM response failed payload validation "
                            f"for {lead.first_name}: {error}. "
                            "Using deterministic fallback."
                        ),
                        log_callback,
                        message_type="warning",
                    )

            outreach_payloads[str(lead.id)] = parsed_payload
            generation_sources[str(lead.id)] = generation_source

            if generation_source == "llm":
                await self.log(
                    (
                        "LLM_GENERATED: Strategy and email created "
                        f"for {lead.first_name} "
                        f"({lead.company})."
                    ),
                    log_callback,
                )
            elif generation_source == "fallback":
                fallback_reason = (
                    fallback_reason or "llm_unavailable_or_request_failure"
                )

                await self.log(
                    (
                        "FALLBACK_GENERATED: Deterministic outreach "
                        f"created for {lead.first_name} "
                        f"({lead.company}). "
                        f"Reason: {fallback_reason}."
                    ),
                    log_callback,
                    message_type="warning",
                )
            else:
                await self.log(
                    (
                        "SIMULATION_GENERATED: Simulated outreach "
                        f"created for {lead.first_name} "
                        f"({lead.company})."
                    ),
                    log_callback,
                    message_type="warning",
                )

        shared_state["outreach_payloads"] = outreach_payloads
        shared_state["outreach_generation_sources"] = generation_sources
        shared_state["pipeline_stages"]["strategy_completed"] = True

        llm_count = sum(s == "llm" for s in generation_sources.values())
        fallback_count = sum(s == "fallback" for s in generation_sources.values())
        simulation_count = sum(
            s == "simulation" for s in generation_sources.values()
        )

        await self.log(
            (
                "Outreach strategy generation completed. "
                f"LLM: {llm_count}, "
                f"Fallback: {fallback_count}, "
                f"Simulation: {simulation_count}."
            ),
            log_callback,
        )

        return shared_state

    @staticmethod
    def _validate_payload(payload: dict) -> None:
        if not isinstance(payload, dict):
            raise ValueError("Strategist response must be a JSON object.")

        required_sections = {
            "outreach_strategy",
            "email_draft",
            "next_task",
            "meeting_slot",
        }

        missing_sections = required_sections - payload.keys()

        if missing_sections:
            raise ValueError(f"Missing sections: {sorted(missing_sections)}")

        outreach_strategy = payload["outreach_strategy"]

        if not isinstance(outreach_strategy, str) or not outreach_strategy.strip():
            raise ValueError("outreach_strategy must be a non-empty string.")

        email_draft = payload["email_draft"]

        if not isinstance(email_draft, dict):
            raise ValueError("email_draft must be an object.")

        if not email_draft.get("subject"):
            raise ValueError("Email subject is missing.")

        if not email_draft.get("body"):
            raise ValueError("Email body is missing.")

        next_task = payload["next_task"]

        if not isinstance(next_task, dict):
            raise ValueError("next_task must be an object.")

        if not next_task.get("title"):
            raise ValueError("Follow-up task title is missing.")

        due_in_days = next_task.get("due_in_days")

        if not isinstance(due_in_days, int) or due_in_days < 1:
            raise ValueError("due_in_days must be a positive integer.")

        meeting_slot = payload["meeting_slot"]

        if not isinstance(meeting_slot, dict):
            raise ValueError("meeting_slot must be an object.")

        if not meeting_slot.get("title"):
            raise ValueError("Meeting title is missing.")

        duration_minutes = meeting_slot.get("duration_minutes")

        if not isinstance(duration_minutes, int) or duration_minutes < 1:
            raise ValueError("duration_minutes must be a positive integer.")