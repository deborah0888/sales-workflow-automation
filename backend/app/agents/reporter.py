from sqlalchemy.orm import Session
from sqlalchemy import func

from app.agents.base import BaseAgent
from app.database.models import Lead, Workflow, WorkflowStep


class ReporterAgent(BaseAgent):
    """
    Handles read-only analytics/lookup requests classified by the Planner
    Agent as intent="report" (e.g. "how many inactive leads do we have?").

    This agent never sends emails, creates tasks, proposes meetings, or
    modifies any CRM record — it only queries and summarizes existing data.
    It is a terminal step: the orchestrator does not route anywhere after
    it runs.
    """

    def __init__(self):
        super().__init__(
            name="Reporter Agent",
            system_instructions=(
                "You summarize CRM analytics query results in one or two "
                "plain, concise sentences. Do not invent numbers; only "
                "restate the figures you are given."
            ),
        )

    async def execute(
        self,
        db: Session,
        shared_state: dict,
        log_callback=None,
    ) -> dict:
        report_request = shared_state.get("report_request", {}) or {}
        report_type = report_request.get("report_type", "generic_summary")

        await self.log(
            f"Running read-only report: '{report_type}'...",
            log_callback,
        )

        answer, data = self._run_report(db, report_type, report_request)

        shared_state["report_answer"] = answer
        shared_state["report_data"] = data
        shared_state["pipeline_stages"] = {"report_completed": True}

        await self.log(answer, log_callback)

        return shared_state

    def _run_report(self, db: Session, report_type: str, params: dict) -> tuple[str, dict]:
        if report_type == "count_by_status":
            status = (params.get("status") or "inactive").strip().lower()
            count = db.query(Lead).filter(Lead.status == status).count()
            return f"You have {count} {status} leads.", {"status": status, "count": count}

        if report_type == "top_n_conversion":
            n = params.get("n") or 5
            n = max(1, min(int(n), 100))
            leads = (
                db.query(Lead)
                .order_by(Lead.conversion_probability.desc())
                .limit(n)
                .all()
            )
            lines = [
                f"{i + 1}. {lead.first_name} {lead.last_name} ({lead.company}) — "
                f"{(lead.conversion_probability or 0):.2%}"
                for i, lead in enumerate(leads)
            ]
            answer = f"Top {n} leads by conversion probability:\n" + "\n".join(lines)
            data = {
                "leads": [
                    {
                        "name": f"{lead.first_name} {lead.last_name}",
                        "company": lead.company,
                        "conversion_probability": lead.conversion_probability,
                    }
                    for lead in leads
                ]
            }
            return answer, data

        if report_type == "percent_above_threshold":
            threshold = params.get("threshold")
            threshold = 0.8 if threshold is None else float(threshold)
            total = db.query(Lead).count()
            above = (
                db.query(Lead)
                .filter(Lead.conversion_probability >= threshold)
                .count()
            )
            pct = (above / total * 100) if total else 0.0
            return (
                f"{pct:.1f}% of leads ({above} of {total}) have a conversion "
                f"probability of {threshold:.0%} or higher.",
                {"threshold": threshold, "above": above, "total": total, "percent": pct},
            )

        if report_type == "industry_most_leads":
            row = (
                db.query(Lead.industry, func.count(Lead.id).label("cnt"))
                .filter(Lead.industry.isnot(None))
                .group_by(Lead.industry)
                .order_by(func.count(Lead.id).desc())
                .first()
            )
            if not row:
                return "No industry data is available on any leads yet.", {}
            industry, count = row
            return (
                f"{industry} has the most leads, with {count} leads.",
                {"industry": industry, "count": count},
            )

        if report_type == "avg_conversion_by_industry":
            rows = (
                db.query(Lead.industry, func.avg(Lead.conversion_probability).label("avg"))
                .filter(Lead.industry.isnot(None))
                .group_by(Lead.industry)
                .order_by(func.avg(Lead.conversion_probability).desc())
                .all()
            )
            if not rows:
                return "No industry data is available on any leads yet.", {}
            lines = [f"- {industry}: {avg:.2%}" for industry, avg in rows]
            answer = "Average conversion probability by industry:\n" + "\n".join(lines)
            data = {"by_industry": [{"industry": i, "avg_conversion": a} for i, a in rows]}
            return answer, data

        if report_type == "workflow_success_count":
            total = db.query(Workflow).count()
            completed = db.query(Workflow).filter(Workflow.status == "completed").count()
            return (
                f"{completed} of {total} workflows completed successfully.",
                {"completed": completed, "total": total},
            )

        if report_type == "agent_highest_execution_time":
            row = (
                db.query(
                    WorkflowStep.agent_name,
                    func.avg(WorkflowStep.execution_time_seconds).label("avg_time"),
                )
                .filter(WorkflowStep.execution_time_seconds.isnot(None))
                .group_by(WorkflowStep.agent_name)
                .order_by(func.avg(WorkflowStep.execution_time_seconds).desc())
                .first()
            )
            if not row:
                return "No workflow execution timing data is available yet.", {}
            agent_name, avg_time = row
            return (
                f"{agent_name} has the highest average execution time, at {avg_time:.2f} seconds.",
                {"agent_name": agent_name, "avg_execution_seconds": avg_time},
            )

        # generic_summary fallback — always answerable, never fails the workflow.
        total_leads = db.query(Lead).count()
        by_status = dict(
            db.query(Lead.status, func.count(Lead.id)).group_by(Lead.status).all()
        )
        status_breakdown = ", ".join(f"{s}: {c}" for s, c in by_status.items())
        return (
            f"You have {total_leads} leads total ({status_breakdown}). "
            f"I couldn't map your question to a specific report type, so here's "
            f"an overall summary instead — try rephrasing with a specific "
            f"status, ranking, or metric for a more precise answer.",
            {"total_leads": total_leads, "by_status": by_status},
        )
