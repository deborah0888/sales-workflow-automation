import datetime
from sqlalchemy.orm import Session
from app.agents.base import BaseAgent
from app.database.models import Lead, Interaction, Email, Task, Meeting

class JanitorAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="CRM Janitor Agent",
            system_instructions=(
                "You are the CRM Janitor. Your role is to finalize the workflow, update lead statuses, "
                "record final interactions, ensure data consistency, and write a complete Markdown Summary Report."
            )
        )

    async def execute(self, db: Session, shared_state: dict, log_callback=None) -> dict:
        await self.log("Committing CRM status updates and auditing workflows...", log_callback)
        
        execution_results = shared_state.get("execution_results", {})
        verified_ok_ids = shared_state.get("verification_report", {}).get("successful_leads", [])
        
        now = datetime.datetime.utcnow()

        updated_count = 0
        report_lines = []

        report_lines.append("# Autonomous Sales Outreach Summary Report")
        report_lines.append(f"**Date:** {now.strftime('%Y-%m-%d %H:%M:%S UTC')}")
        report_lines.append(f"**Original Goal:** {shared_state.get('goal')}")
        report_lines.append(f"**Verification Results:** {len(verified_ok_ids)} succeeded, {len(execution_results) - len(verified_ok_ids)} failed.")
        report_lines.append("\n## Outreach Details")
        report_lines.append("| Rank | Name | Company | Probability | Action Status | Details |")
        report_lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")

        scored_leads_map = {item["lead_id"]: item for item in shared_state.get("leads", {}).get("scored_leads", [])}

        for idx, (lead_id, result) in enumerate(execution_results.items()):
            lead = db.query(Lead).filter(Lead.id == lead_id).first()

            if lead is None:
                await self.log(
                    f"Lead {lead_id} no longer exists. Skipping CRM finalization for this record.",
                    log_callback,
                    message_type="warning",
                )
                report_lines.append(f"| {idx + 1} | *(lead deleted)* | - | - | [SKIPPED] | Lead {lead_id} no longer exists. |")
                continue

            scored_info = scored_leads_map.get(lead_id, {})
            prob = scored_info.get("conversion_probability", 0.0)
            
            email_ok = result.get("email_sent", {}).get("status") == "success"
            
            if email_ok:
                # 1. Update CRM status
                lead.status = "contacted"
                lead.updated_at = now
                
                # 2. Insert interaction log
                email_db = db.query(Email).filter(Email.id == result["email_sent"]["id"]).first()
                subject = email_db.subject if email_db else "Sales Outreach Email"
                
                new_interaction = Interaction(
                    lead_id=lead.id,
                    type="email",
                    direction="outbound",
                    interaction_date=now,
                    summary=f"Outbound email contact: {subject}",
                    notes=f"Automated sales outreach email draft successfully dispatched. Subject: {subject}",
                    sentiment="neutral"
                )
                db.add(new_interaction)
                updated_count += 1
                
                action_status = "[OK] Dispatched"
                details = f"Email: '{subject}', meeting proposal awaiting approval." if result.get("meeting_scheduled", {}).get("status") == "pending_approval" else f"Email: '{subject}'."
            else:
                action_status = "[FAIL] Failed"
                details = f"Outreach aborted: {result['email_sent'].get('error', 'unknown error')}"

            report_lines.append(f"| {idx + 1} | {lead.first_name} {lead.last_name} | {lead.company} | {prob:.2%} | {action_status} | {details} |")

        # Create follow-up action summaries
        report_lines.append("\n## Post-Outreach Follow-up Reminders")
        active_tasks = db.query(Task).filter(Task.workflow_id == shared_state.get("workflow_id")).all()
        if active_tasks:
            for task in active_tasks:
                lead = db.query(Lead).filter(Lead.id == task.lead_id).first()
                company_name = lead.company if lead is not None else "(lead deleted)"
                report_lines.append(f"- **Task for {company_name}:** '{task.title}' due by {task.due_date.strftime('%Y-%m-%d')}")
        else:
            report_lines.append("No follow-up tasks were created.")

        # Phase 3: surface meetings still awaiting human approval, so a run's
        # summary makes clear that scheduling isn't finished automatically.
        report_lines.append("\n## Meetings Awaiting Approval")
        pending_meetings = (
            db.query(Meeting)
            .filter(Meeting.workflow_id == shared_state.get("workflow_id"), Meeting.status == "pending_approval")
            .all()
        )
        if pending_meetings:
            for meeting in pending_meetings:
                lead = db.query(Lead).filter(Lead.id == meeting.lead_id).first()
                company_name = lead.company if lead is not None else "(lead deleted)"
                report_lines.append(
                    f"- **{company_name}:** '{meeting.title}' proposed for "
                    f"{meeting.start_time.strftime('%Y-%m-%d %H:%M')} {meeting.timezone} — pending approval."
                )
        else:
            report_lines.append("No meetings are currently pending approval.")

        db.commit()

        final_report = "\n".join(report_lines)
        
        shared_state["janitor_report"] = {
            "updated_leads_count": updated_count,
            "history_logged": True,
            "markdown_report": final_report
        }
        
        shared_state["pipeline_stages"]["crm_janitor_completed"] = True
        
        await self.log(f"Janitor checks completed. CRM status updated to 'contacted' for {updated_count} leads.", log_callback)
        await self.log("Workflow final state synchronized.", log_callback)
        
        return shared_state