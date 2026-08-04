import json

from sqlalchemy.orm import Session

from app.agents.base import BaseAgent


VALID_LEAD_STATUSES = {
    "active",
    "inactive",
    "contacted",
    "converted",
    "lost",
}


class PlannerAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Planner Agent",
            system_instructions="""
You are a CRM sales planning agent.

Your responsibility is to analyze a user's sales objective and
determine which CRM lead status should be targeted.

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

The JSON must use this exact structure:

{
    "target_lead_status": "active|inactive|contacted|converted|lost",
    "reasoning": "short explanation"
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

Determine the CRM lead status that should be targeted.

Return only the required JSON object.
"""

        fallback_json = {
            "target_lead_status": "inactive",
            "reasoning": (
                "Deterministic fallback selected inactive leads."
            ),
        }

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

        reasoning = str(
            plan.get(
                "reasoning",
                "No reasoning was provided by the planner.",
            )
        ).strip()

        shared_state["pipeline_stages"] = {
            "target_lead_status": target_status,
            "prioritization_completed": False,
            "strategy_completed": False,
            "actions_completed": False,
            "verification_completed": False,
            "crm_janitor_completed": False,
        }

        shared_state["planner_reasoning"] = reasoning
        shared_state["planner_generation_source"] = (
            generation_source
        )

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