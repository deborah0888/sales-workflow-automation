import json

from sqlalchemy.orm import Session

from app.agents.base import BaseAgent
from app.schemas.agent_outputs import PlannerFlags, ReportRequest
from pydantic import ValidationError

VALID_LEAD_STATUSES = {
    "active",
    "inactive",
    "contacted",
    "converted",
    "lost",
}

VALID_REPORT_TYPES = {
    "count_by_status",
    "top_n_conversion",
    "percent_above_threshold",
    "industry_most_leads",
    "avg_conversion_by_industry",
    "workflow_success_count",
    "agent_highest_execution_time",
    "generic_summary",
}

# Verbs that indicate the goal wants an action taken, not just a lookup.
_ACTION_KEYWORDS = (
    "send", "email", "follow up", "follow-up", "schedule", "propose",
    "create", "update", "mark", "reach out", "contact", "assign",
    "generate outreach", "call", "remind",
)

# Phrases that indicate a read-only lookup/question.
_REPORT_KEYWORDS = (
    "how many", "how much", "what percentage", "percent", "show me",
    "show the", "which industry", "which agent", "average", "list all",
    "give me", "count of", "top ", "rank the", "report of", "how does",
    "what is", "highest execution", "longest execution",
)


def _deterministic_plan(goal: str) -> dict:
    """
    Best-effort, keyword-based classification used only as a fallback when
    the LLM is unavailable/simulated. The real LLM classification (when
    reachable) takes priority; this just keeps SIMULATE_LLM=True and
    LLM-failure paths from always defaulting to the (side-effectful)
    pipeline.
    """
    text = goal.lower()

    has_action = any(kw in text for kw in _ACTION_KEYWORDS)
    has_report = any(kw in text for kw in _REPORT_KEYWORDS)

    if has_report and not has_action:
        report_type = "generic_summary"
        params: dict = {}

        if "how many" in text or "count" in text:
            for status in VALID_LEAD_STATUSES:
                if status in text:
                    report_type = "count_by_status"
                    params["status"] = status
                    break
            else:
                if "workflow" in text:
                    report_type = "workflow_success_count"

        if report_type == "generic_summary" and "top" in text:
            report_type = "top_n_conversion"
            import re
            match = re.search(r"top\s+(\d+)", text)
            params["n"] = int(match.group(1)) if match else 5

        if report_type == "generic_summary" and ("percent" in text or "percentage" in text):
            report_type = "percent_above_threshold"
            import re
            match = re.search(r"0\.\d+|\d+(?=\s*%)", text)
            if match:
                value = float(match.group(0))
                params["threshold"] = value / 100 if value > 1 else value
            else:
                params["threshold"] = 0.8

        if report_type == "generic_summary" and "industry" in text and "most" in text:
            report_type = "industry_most_leads"

        if report_type == "generic_summary" and "average" in text and "industry" in text:
            report_type = "avg_conversion_by_industry"

        if report_type == "generic_summary" and "agent" in text and ("execution" in text or "longest" in text or "time" in text):
            report_type = "agent_highest_execution_time"

        return {
            "intent": "report",
            "reasoning": "Deterministic fallback classified this as a read-only report request.",
            "report_type": report_type,
            **params,
        }

    return {
        "intent": "pipeline",
        "target_lead_status": "inactive",
        "reasoning": "Deterministic fallback selected inactive leads.",
    }


class PlannerAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Planner Agent",
            system_instructions="""
 You are a CRM sales planning agent.

 Your FIRST job is to classify the user's goal into one of two intents:

 "report":
   The goal is a read-only question that asks to look up, count,
   rank, or summarize existing CRM data. It does NOT ask to contact,
   email, schedule, update, or take any action on leads.
   Examples: "How many inactive leads do we have?",
   "Show the top 10 leads by conversion probability.",
   "Which industry has the most leads?",
   "How many workflows completed successfully?".

 "pipeline":
   The goal asks to actually DO something to leads: send outreach,
   create tasks, schedule/propose meetings, update CRM status, or
   run an outreach campaign. Anything action-oriented is "pipeline".

 If intent is "report", ALSO select a report_type from this exact set:

 - count_by_status: count leads with a given status (needs "status")
 - top_n_conversion: top N leads ranked by conversion probability
   (needs "n")
 - percent_above_threshold: % of leads with conversion probability
   above a threshold (needs "threshold", 0.0-1.0)
 - industry_most_leads: which industry has the most leads
 - avg_conversion_by_industry: average conversion probability per
   industry
 - workflow_success_count: how many workflows completed successfully
 - agent_highest_execution_time: which agent step takes the longest
   on average
 - generic_summary: use this if none of the above cleanly fit

 If intent is "pipeline", determine which CRM lead status should be
 targeted, using these rules:

 The CRM has exactly five lead statuses:

 active:
 Leads currently engaged in the sales pipeline.

 inactive:
 Leads with no recent engagement but that have NOT been explicitly
 marked as lost.

 contacted:
 Leads that have already received sales outreach.

 converted:
 Leads that successfully became customers.

 lost:
 Leads or opportunities explicitly marked as lost.

 Important rules:

 1. Select the CRM status that represents the leads the user wants
    to target.

 2. If the goal explicitly mentions lost customers, lost leads,
    lost opportunities, win-back, or recovering lost customers,
    target "lost".

 3. If the goal explicitly mentions inactive, dormant, cold,
    disengaged, or re-engaging leads with no recent activity,
    target "inactive".

 4. If the goal is about existing active pipeline leads,
    target "active".

 5. If the goal is about following up with leads that were already
    contacted, target "contacted".

 6. If the goal explicitly targets existing converted customers,
    target "converted".

 Return ONLY valid JSON.

 The JSON must use this exact structure (the core fields are required;
 optional execution flags MAY be included and will be validated downstream):

 {
     "intent": "report|pipeline",
     "target_lead_status": "active|inactive|contacted|converted|lost",  # required only when intent is "pipeline"
     "reasoning": "short explanation",
     "report_type": "count_by_status|top_n_conversion|percent_above_threshold|industry_most_leads|avg_conversion_by_industry|workflow_success_count|agent_highest_execution_time|generic_summary",  # required only when intent is "report"
     "status": "active|inactive|contacted|converted|lost",  # only for report_type=count_by_status
     "n": 5,               # only for report_type=top_n_conversion
     "threshold": 0.8,     # only for report_type=percent_above_threshold
     "include_strategist": true,            # optional, pipeline only
     "send_email": true,                    # optional, pipeline only
     "manual_review": false,                # optional, pipeline only
     "schedule_meeting": false,             # optional, pipeline only
     "execution_mode": "initial|follow_up|reengagement"  # optional, pipeline only
 }

 Do not return Markdown.
 Do not return code fences.
 Do not include text before or after the JSON.
 """,
        )

    async def execute(
        self,
        db: Session,
        shared_state: dict,
        log_callback=None,
    ) -> dict:
        goal = shared_state.get("goal", "").strip()

        await self.log(
            f"Analyzing sales goal: '{goal}'",
            log_callback,
        )

        prompt = f"""
 Analyze the following sales goal:

 {goal}

 First decide if this is a "report" (read-only lookup/question) or a
 "pipeline" (an action to actually carry out) request, then return the
 required JSON object for that intent.
 """

        fallback_json = _deterministic_plan(goal)

        response, generation_source = await self.query_llm(
            prompt,
            fallback_json=fallback_json,
        )

        try:
            plan = json.loads(response)

        except json.JSONDecodeError as error:
            await self.log(
                f"Planner returned invalid JSON: {error}",
                log_callback,
                message_type="error",
            )

            raise ValueError(
                "Planner Agent returned invalid JSON."
            ) from error

        intent = str(plan.get("intent", "pipeline")).strip().lower()
        if intent not in ("report", "pipeline"):
            intent = "pipeline"

        reasoning = str(
            plan.get(
                "reasoning",
                "No reasoning was provided by the planner.",
            )
        ).strip()

        if intent == "report":
            report_type = str(plan.get("report_type", "generic_summary")).strip().lower()
            if report_type not in VALID_REPORT_TYPES:
                report_type = "generic_summary"

            try:
                report_request = ReportRequest(
                    report_type=report_type,
                    status=plan.get("status"),
                    n=plan.get("n"),
                    threshold=plan.get("threshold"),
                )
            except ValidationError as ve:
                await self.log(
                    f"Planner report_request validation error: {ve}",
                    log_callback,
                    message_type="warning",
                )
                report_request = ReportRequest()

            shared_state["intent"] = "report"
            shared_state["report_request"] = (
                report_request.model_dump()
                if hasattr(report_request, "model_dump")
                else report_request.dict()
            )
            shared_state["planner_reasoning"] = reasoning
            shared_state["planner_generation_source"] = generation_source
            shared_state["pipeline_stages"] = {
                "report_completed": False,
            }

            await self.log(
                (
                    "Planning complete. This is a read-only report request "
                    f"(report_type='{report_type}'). Routing directly to the "
                    "Reporter Agent — no leads will be contacted or modified."
                ),
                log_callback,
            )
            await self.log(f"Reasoning: {reasoning}", log_callback)
            await self.log(
                f"Plan generation source: {generation_source.upper()}",
                log_callback,
            )

            return shared_state

        # --- intent == "pipeline": existing full-pipeline behavior ---

        target_status = plan.get("target_lead_status")

        if target_status is None:
            raise ValueError(
                "Planner response is missing target_lead_status."
            )

        target_status = str(
            target_status
        ).strip().lower()

        if target_status not in VALID_LEAD_STATUSES:
            await self.log(
                (
                    "Planner returned unsupported lead status: "
                    f"'{target_status}'"
                ),
                log_callback,
                message_type="error",
            )

            raise ValueError(
                f"Unsupported lead status: {target_status}"
            )

        # Validate planner execution flags using centralized PlannerFlags schema.
        # Only include keys that are present in the planner response so Pydantic
        # applies defaults for missing fields naturally.
        flags_input = {}
        for field in (
            "include_strategist",
            "send_email",
            "manual_review",
            "schedule_meeting",
            "execution_mode",
        ):
            if field in plan:
                flags_input[field] = plan[field]

        try:
            # Use model_validate if available (pydantic v2); otherwise fallback to parse_obj
            if hasattr(PlannerFlags, "model_validate"):
                flags = PlannerFlags.model_validate(flags_input)
            else:
                flags = PlannerFlags.parse_obj(flags_input)
        except ValidationError as ve:
            # Log detailed validation issues and fall back to defaults
            await self.log(
                f"Planner flags validation error: {ve}",
                log_callback,
                message_type="warning",
            )
            flags = PlannerFlags()

        shared_state["intent"] = "pipeline"
        shared_state["pipeline_stages"] = {
            "target_lead_status": target_status,
            "prioritization_completed": False,
            "strategy_completed": False,
            "actions_completed": False,
            "verification_completed": False,
            "crm_janitor_completed": False,
        }

        # Store reasoning and generation source unchanged
        shared_state["planner_reasoning"] = reasoning
        shared_state["planner_generation_source"] = (
            generation_source
        )

        # Serialize planner flags in a way compatible with Pydantic v1 and v2
        if hasattr(flags, "model_dump"):
            shared_state["planner_flags"] = flags.model_dump()
        else:
            shared_state["planner_flags"] = flags.dict()

        await self.log(
            (
                "Planning complete. "
                "Target lead status set to: "
                f"'{target_status}'."
            ),
            log_callback,
        )

        await self.log(
            f"Reasoning: {reasoning}",
            log_callback,
        )

        await self.log(
            (
                "Plan generation source: "
                f"{generation_source.upper()}"
            ),
            log_callback,
        )

        return shared_state
