from sqlalchemy.orm import Session
from app.agents.base import BaseAgent
from app.database.models import Lead
from app.services.ml_pipeline import score_target_leads

class PrioritizerAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Lead Prioritizer Agent",
            system_instructions=(
                "You are the Lead Prioritizer. Your job is to select target leads, "
                "run them through the XGBoost machine learning model, rank them, "
                "and filter the top opportunities to pass to outreach."
            )
        )

    async def execute(self, db: Session, shared_state: dict, log_callback=None) -> dict:
        target_status = shared_state["pipeline_stages"]["target_lead_status"]
        await self.log(f"Retrieving leads with status '{target_status}' from database...", log_callback)

        # Retrieve target leads
        leads = db.query(Lead).filter(Lead.status == target_status).all()
        lead_ids = [lead.id for lead in leads]
        total_found = len(lead_ids)

        await self.log(f"Found {total_found} leads matching status '{target_status}'.", log_callback)

        if total_found == 0:
            error_msg = (
                f"No leads found with status '{target_status}'. "
                "The workflow cannot continue outreach without target leads."
            )
            await self.log(error_msg, log_callback, "error")
            shared_state["pipeline_stages"]["prioritization_completed"] = False
            # Fail loudly here rather than letting shared_state["leads"] stay
            # unset, which would otherwise surface as an opaque KeyError in
            # the Strategist agent a step later.
            raise ValueError(error_msg)

        # Run machine learning scoring pipeline
        await self.log("Invoking XGBoost ML pipeline for lead conversion scoring...", log_callback)
        scored_results = score_target_leads(db, lead_ids)
        
        # Keep top 5 leads for outreach strategy to stay efficient
        top_n = min(5, len(scored_results))
        selected_leads = scored_results[:top_n]
        selected_ids = [item["lead_id"] for item in selected_leads]

        # Update shared state
        shared_state["leads"] = {
            "total_retrieved": total_found,
            "scored_leads": scored_results,
            "selected_target_ids": selected_ids
        }
        
        shared_state["pipeline_stages"]["prioritization_completed"] = True
        
        await self.log(f"ML Scoring complete. Top {top_n} leads selected for strategic outreach.", log_callback)
        for res in selected_leads:
            await self.log(
                f"Rank {res['rank']}: {res['first_name']} {res['last_name']} ({res['company']}) - "
                f"Prob: {res['conversion_probability']:.4f}", 
                log_callback
            )

        return shared_state
