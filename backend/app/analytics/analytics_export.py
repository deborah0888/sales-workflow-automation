"""
Analytics Export Pipeline
=========================

Extracts operational data from the sales workflow automation database,
transforms it using pandas, and exports to Excel and Power BI-ready CSV files.

This is a READ-ONLY operation that does not modify the database or workflow behavior.

Usage:
    python -m backend.app.analytics.analytics_export

The script will:
1. Connect to the existing SQLite/PostgreSQL database
2. Extract all relevant tables (leads, interactions, workflows, etc.)
3. Transform data into analytical datasets
4. Validate data quality
5. Generate Excel workbook (analytics/output/sales_workflow_analytics.xlsx)
6. Generate Power BI CSV datasets (analytics/output/powerbi/*.csv)
"""

import os
import sys
import datetime
import pandas as pd
from pathlib import Path
from typing import Tuple, Dict, List, Optional

# Add backend to path for imports
backend_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(backend_dir.parent))

from app.database.connection import SessionLocal
from app.database.models import (
    Lead, Interaction, Workflow, WorkflowStep,
    Task, Email, Meeting
)

# ============================================================================
# CONFIGURATION
# ============================================================================

SCRIPT_DIR = Path(__file__).parent
OUTPUT_DIR = SCRIPT_DIR.parent.parent.parent / "analytics" / "output"
POWERBI_DIR = OUTPUT_DIR / "powerbi"
EXCEL_OUTPUT = OUTPUT_DIR / "sales_workflow_analytics.xlsx"

# Create output directories
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
POWERBI_DIR.mkdir(parents=True, exist_ok=True)

# ============================================================================
# DATA EXTRACTION FUNCTIONS
# ============================================================================

def extract_leads(db_session) -> pd.DataFrame:
    """Extract leads data with derived analytics fields."""
    leads = db_session.query(Lead).all()
    
    data = []
    for lead in leads:
        # Calculate derived fields
        days_created = (
            (datetime.datetime.utcnow() - lead.created_at.replace(tzinfo=None)).days
            if lead.created_at else 0
        )
        
        # Score bucket thresholds
        prob = lead.conversion_probability or 0.0
        if prob >= 0.8:
            score_bucket = "Very High"
        elif prob >= 0.6:
            score_bucket = "High"
        elif prob >= 0.4:
            score_bucket = "Medium"
        else:
            score_bucket = "Low"
        
        # Conversion flag based on status (only "converted" status means converted)
        is_converted = 1 if lead.status == "converted" else 0
        
        data.append({
            "lead_id": str(lead.id),
            "first_name": lead.first_name,
            "last_name": lead.last_name,
            "lead_name": f"{lead.first_name} {lead.last_name}",
            "email": lead.email,
            "company": lead.company,
            "industry": lead.industry or "Unknown",
            "employee_count": lead.employee_count,
            "lead_source": lead.lead_source or "Unknown",
            "status": lead.status,
            "conversion_probability": round(prob, 4),
            "score_bucket": score_bucket,
            "is_converted": is_converted,
            "created_at": lead.created_at,
            "updated_at": lead.updated_at,
            "days_since_created": days_created,
        })
    
    return pd.DataFrame(data)


def extract_interactions(db_session) -> pd.DataFrame:
    """Extract interactions data."""
    interactions = db_session.query(Interaction).all()
    
    data = []
    for interaction in interactions:
        data.append({
            "interaction_id": str(interaction.id),
            "lead_id": str(interaction.lead_id),
            "type": interaction.type,
            "direction": interaction.direction,
            "interaction_date": interaction.interaction_date,
            "summary": interaction.summary,
            "sentiment": interaction.sentiment,
            "notes": interaction.notes,
        })
    
    return pd.DataFrame(data)


def extract_workflows(db_session) -> pd.DataFrame:
    """Extract workflow execution data."""
    workflows = db_session.query(Workflow).all()
    
    data = []
    for workflow in workflows:
        duration = None
        if workflow.completed_at and workflow.created_at:
            duration = (
                workflow.completed_at.replace(tzinfo=None) - 
                workflow.created_at.replace(tzinfo=None)
            ).total_seconds()
        
        success_flag = 1 if workflow.status == "completed" else 0
        
        data.append({
            "workflow_id": str(workflow.id),
            "goal": workflow.goal[:100] if workflow.goal else "Unknown",
            "status": workflow.status,
            "success_flag": success_flag,
            "created_at": workflow.created_at,
            "updated_at": workflow.updated_at,
            "workflow_duration_seconds": duration,
        })
    
    return pd.DataFrame(data)


def extract_workflow_steps(db_session) -> pd.DataFrame:
    """Extract workflow step execution data."""
    steps = db_session.query(WorkflowStep).all()
    
    data = []
    for step in steps:
        data.append({
            "step_id": str(step.id),
            "workflow_id": str(step.workflow_id),
            "agent_name": step.agent_name,
            "status": step.status,
            "retry_count": step.retry_count or 0,
            "execution_time_seconds": step.execution_time_seconds,
            "started_at": step.started_at,
            "completed_at": step.completed_at,
        })
    
    return pd.DataFrame(data)


def extract_emails(db_session) -> pd.DataFrame:
    """Extract email records."""
    emails = db_session.query(Email).all()
    
    data = []
    for email in emails:
        data.append({
            "email_id": str(email.id),
            "lead_id": str(email.lead_id),
            "workflow_id": str(email.workflow_id) if email.workflow_id else None,
            "recipient_email": email.recipient_email,
            "subject": email.subject[:100] if email.subject else None,
            "sent_at": email.sent_at,
            "status": email.status,
            "error_message": email.error_message,
            "created_at": email.created_at,
        })
    
    return pd.DataFrame(data)


def extract_tasks(db_session) -> pd.DataFrame:
    """Extract task records."""
    tasks = db_session.query(Task).all()
    
    data = []
    for task in tasks:
        data.append({
            "task_id": str(task.id),
            "lead_id": str(task.lead_id),
            "workflow_id": str(task.workflow_id) if task.workflow_id else None,
            "title": task.title,
            "priority": task.priority,
            "status": task.status,
            "due_date": task.due_date,
            "created_at": task.created_at,
        })
    
    return pd.DataFrame(data)


def extract_meetings(db_session) -> pd.DataFrame:
    """Extract meeting records."""
    meetings = db_session.query(Meeting).all()
    
    data = []
    for meeting in meetings:
        data.append({
            "meeting_id": str(meeting.id),
            "lead_id": str(meeting.lead_id),
            "workflow_id": str(meeting.workflow_id) if meeting.workflow_id else None,
            "title": meeting.title,
            "start_time": meeting.start_time,
            "end_time": meeting.end_time,
            "timezone": meeting.timezone,
            "status": meeting.status,
            "approval_reason": meeting.approval_reason,
            "approved_at": meeting.approved_at,
            "rejected_at": meeting.rejected_at,
            "created_at": meeting.created_at,
        })
    
    return pd.DataFrame(data)


# ============================================================================
# DATA TRANSFORMATION & AGGREGATION
# ============================================================================

def create_outreach_summary(
    leads: pd.DataFrame,
    interactions: pd.DataFrame,
    emails: pd.DataFrame,
    tasks: pd.DataFrame,
    meetings: pd.DataFrame,
) -> pd.DataFrame:
    """Create a lead-centric outreach summary."""
    
    # Count interactions per lead
    interaction_counts = interactions.groupby("lead_id").agg({
        "interaction_id": "count",
        "type": lambda x: x.value_counts().to_dict(),
        "sentiment": lambda x: x.value_counts().to_dict(),
    }).reset_index()
    interaction_counts.columns = ["lead_id", "total_interactions", "interaction_types", "sentiment_dist"]
    
    # Count emails per lead
    email_counts = emails.groupby("lead_id").agg({
        "email_id": "count",
        "status": lambda x: (x == "sent").sum(),
    }).reset_index()
    email_counts.columns = ["lead_id", "total_emails", "emails_sent"]
    
    # Count tasks per lead
    task_counts = tasks.groupby("lead_id").agg({
        "task_id": "count",
        "status": lambda x: (x == "completed").sum(),
    }).reset_index()
    task_counts.columns = ["lead_id", "total_tasks", "tasks_completed"]
    
    # Count meetings per lead
    meeting_counts = meetings.groupby("lead_id").agg({
        "meeting_id": "count",
        "status": lambda x: (x == "scheduled").sum(),
    }).reset_index()
    meeting_counts.columns = ["lead_id", "total_meetings", "meetings_scheduled"]
    
    # Merge all counts into leads
    summary = leads.copy()
    summary = summary.merge(interaction_counts, on="lead_id", how="left")
    summary = summary.merge(email_counts, on="lead_id", how="left")
    summary = summary.merge(task_counts, on="lead_id", how="left")
    summary = summary.merge(meeting_counts, on="lead_id", how="left")
    
    # Fill NaN with 0
    for col in ["total_interactions", "total_emails", "emails_sent", "total_tasks", 
                "tasks_completed", "total_meetings", "meetings_scheduled"]:
        summary[col] = summary[col].fillna(0).astype(int)
    
    return summary


def create_agent_performance(
    workflow_steps: pd.DataFrame,
) -> pd.DataFrame:
    """Create agent-level performance metrics."""
    
    if workflow_steps.empty:
        return pd.DataFrame({
            "agent_name": [],
            "total_executions": [],
            "successful_executions": [],
            "failed_executions": [],
            "success_rate": [],
            "avg_execution_time": [],
            "total_retries": [],
        })
    
    # Group by agent
    agent_stats = workflow_steps.groupby("agent_name").agg({
        "step_id": "count",
        "status": lambda x: (x == "completed").sum(),
        "execution_time_seconds": "mean",
        "retry_count": "sum",
    }).reset_index()
    
    agent_stats.columns = [
        "agent_name", "total_executions", "successful_executions",
        "avg_execution_time", "total_retries"
    ]
    
    agent_stats["failed_executions"] = (
        agent_stats["total_executions"] - agent_stats["successful_executions"]
    )
    
    agent_stats["success_rate"] = (
        agent_stats["successful_executions"] / agent_stats["total_executions"]
    ).round(4)
    
    agent_stats["avg_execution_time"] = agent_stats["avg_execution_time"].round(2)
    agent_stats["total_retries"] = agent_stats["total_retries"].astype(int)
    
    return agent_stats[
        ["agent_name", "total_executions", "successful_executions", 
         "failed_executions", "success_rate", "avg_execution_time", "total_retries"]
    ].sort_values("total_executions", ascending=False)


# ============================================================================
# DATA QUALITY VALIDATION
# ============================================================================

def validate_data_quality(
    leads: pd.DataFrame,
    interactions: pd.DataFrame,
    workflows: pd.DataFrame,
    workflow_steps: pd.DataFrame,
    emails: pd.DataFrame,
    tasks: pd.DataFrame,
    meetings: pd.DataFrame,
) -> Dict[str, any]:
    """Validate data quality and return a report."""
    
    report = {
        "timestamp": datetime.datetime.utcnow().isoformat(),
        "datasets": {},
    }
    
    datasets = {
        "leads": leads,
        "interactions": interactions,
        "workflows": workflows,
        "workflow_steps": workflow_steps,
        "emails": emails,
        "tasks": tasks,
        "meetings": meetings,
    }
    
    for name, df in datasets.items():
        if df.empty:
            report["datasets"][name] = {
                "row_count": 0,
                "column_count": 0,
                "issues": ["Dataset is empty"]
            }
            continue
        
        issues = []
        
        # Check for duplicate IDs
        id_cols = [col for col in df.columns if col.endswith("_id")]
        for id_col in id_cols:
            duplicates = df[id_col].duplicated().sum()
            if duplicates > 0:
                issues.append(f"{id_col}: {duplicates} duplicates found")
        
        # Check for missing critical values
        critical_cols = id_cols
        for col in critical_cols:
            if col in df.columns:
                missing = df[col].isna().sum()
                if missing > 0:
                    issues.append(f"{col}: {missing} missing values")
        
        # Check conversion probabilities in range
        if "conversion_probability" in df.columns:
            out_of_range = ((df["conversion_probability"] < 0) | 
                           (df["conversion_probability"] > 1)).sum()
            if out_of_range > 0:
                issues.append(f"conversion_probability: {out_of_range} values outside [0, 1]")
        
        # Check workflow durations
        if "workflow_duration_seconds" in df.columns:
            negative_duration = (df["workflow_duration_seconds"] < 0).sum()
            if negative_duration > 0:
                issues.append(f"workflow_duration_seconds: {negative_duration} negative values")
        
        # Check execution times
        if "execution_time_seconds" in df.columns:
            invalid_exec = (df["execution_time_seconds"] < 0).sum()
            if invalid_exec > 0:
                issues.append(f"execution_time_seconds: {invalid_exec} negative values")
        
        report["datasets"][name] = {
            "row_count": len(df),
            "column_count": len(df.columns),
            "null_percent": round(df.isna().sum().sum() / (len(df) * len(df.columns)) * 100, 2),
            "issues": issues if issues else ["No issues found"]
        }
    
    return report


def print_validation_report(report: Dict):
    """Print a formatted validation report."""
    print("\n" + "=" * 80)
    print("DATA QUALITY VALIDATION REPORT")
    print("=" * 80)
    print(f"Timestamp: {report['timestamp']}\n")
    
    for dataset_name, stats in report["datasets"].items():
        print(f"{dataset_name}:")
        print(f"  Rows: {stats['row_count']}")
        print(f"  Columns: {stats['column_count']}")
        print(f"  Null %: {stats['null_percent']}")
        print(f"  Issues: {', '.join(stats['issues'])}")
        print()


# ============================================================================
# EXCEL WORKBOOK GENERATION
# ============================================================================

def create_excel_workbook(
    excel_path: Path,
    leads: pd.DataFrame,
    interactions: pd.DataFrame,
    workflows: pd.DataFrame,
    workflow_steps: pd.DataFrame,
    emails: pd.DataFrame,
    tasks: pd.DataFrame,
    meetings: pd.DataFrame,
    outreach_summary: pd.DataFrame,
    agent_performance: pd.DataFrame,
) -> None:
    """Generate a professional Excel analytics workbook."""
    
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils.dataframe import dataframe_to_rows
    
    wb = Workbook()
    wb.remove(wb.active)  # Remove default sheet
    
    # Color scheme
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    kpi_fill = PatternFill(start_color="E7E6E6", end_color="E7E6E6", fill_type="solid")
    border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )
    
    # ========== SHEET 1: EXECUTIVE SUMMARY ==========
    ws_summary = wb.create_sheet("Executive Summary", 0)
    
    # KPIs
    kpis = [
        ("Total Leads", len(leads)),
        ("Average Conversion Probability", f"{leads['conversion_probability'].mean():.4f}"),
        ("High-Probability Leads (>0.6)", len(leads[leads['conversion_probability'] > 0.6])),
        ("Converted Leads", leads['is_converted'].sum()),
        ("Total Workflows", len(workflows)),
        ("Completed Workflows", workflows['success_flag'].sum()),
        ("Workflow Success Rate", f"{(workflows['success_flag'].sum() / len(workflows) if len(workflows) > 0 else 0):.2%}"),
        ("Total Emails", len(emails)),
        ("Emails Sent Successfully", (emails['status'] == 'sent').sum()),
        ("Email Delivery Rate", f"{((emails['status'] == 'sent').sum() / len(emails) if len(emails) > 0 else 0):.2%}"),
        ("Total Tasks", len(tasks)),
        ("Tasks Completed", (tasks['status'] == 'completed').sum()),
        ("Task Completion Rate", f"{((tasks['status'] == 'completed').sum() / len(tasks) if len(tasks) > 0 else 0):.2%}"),
        ("Total Interactions", len(interactions)),
        ("Meetings Proposed", len(meetings)),
        ("Meetings Scheduled", (meetings['status'] == 'scheduled').sum()),
        ("Meetings Pending Approval", (meetings['status'] == 'pending_approval').sum()),
        ("Meetings Rejected", (meetings['status'] == 'rejected').sum()),
    ]
    
    ws_summary['A1'] = "Sales Workflow Analytics - Executive Summary"
    ws_summary['A1'].font = Font(bold=True, size=14)
    ws_summary.merge_cells('A1:C1')
    
    row = 3
    for label, value in kpis:
        ws_summary[f'A{row}'] = label
        ws_summary[f'A{row}'].fill = kpi_fill
        ws_summary[f'A{row}'].font = header_font
        ws_summary[f'B{row}'] = value
        ws_summary[f'B{row}'].fill = kpi_fill
        ws_summary[f'B{row}'].font = header_font
        row += 1
    
    ws_summary.column_dimensions['A'].width = 35
    ws_summary.column_dimensions['B'].width = 20
    
    # ========== SHEET 2: LEAD ANALYSIS ==========
    ws_leads = wb.create_sheet("Lead Analysis", 1)
    
    leads_display = leads[[
        "lead_name", "company", "industry", "employee_count",
        "lead_source", "status", "conversion_probability", "score_bucket", 
        "created_at", "days_since_created"
    ]].copy()
    
    for r_idx, row in enumerate(dataframe_to_rows(leads_display, index=False, header=True), 1):
        for c_idx, value in enumerate(row, 1):
            cell = ws_leads.cell(row=r_idx, column=c_idx, value=value)
            if r_idx == 1:
                cell.fill = header_fill
                cell.font = header_font
            cell.border = border
    
    ws_leads.auto_filter.ref = f"A1:J{len(leads_display) + 1}"
    ws_leads.freeze_panes = "A2"
    ws_leads.column_dimensions['A'].width = 20
    ws_leads.column_dimensions['B'].width = 18
    ws_leads.column_dimensions['C'].width = 15
    ws_leads.column_dimensions['D'].width = 12
    ws_leads.column_dimensions['E'].width = 15
    ws_leads.column_dimensions['F'].width = 12
    ws_leads.column_dimensions['G'].width = 12
    ws_leads.column_dimensions['H'].width = 15
    ws_leads.column_dimensions['I'].width = 15
    ws_leads.column_dimensions['J'].width = 12
    
    # ========== SHEET 3: LEAD SCORES ==========
    ws_scores = wb.create_sheet("Lead Scores", 2)
    
    score_summary = leads.groupby('score_bucket').agg({
        'lead_id': 'count',
        'conversion_probability': ['min', 'max', 'mean']
    }).reset_index()
    score_summary.columns = ['Score Bucket', 'Lead Count', 'Min Prob', 'Max Prob', 'Avg Prob']
    score_summary = score_summary.sort_values('Score Bucket', 
        key=lambda x: x.map({'Very High': 0, 'High': 1, 'Medium': 2, 'Low': 3}))
    
    for r_idx, row in enumerate(dataframe_to_rows(score_summary, index=False, header=True), 1):
        for c_idx, value in enumerate(row, 1):
            cell = ws_scores.cell(row=r_idx, column=c_idx, value=value)
            if r_idx == 1:
                cell.fill = header_fill
                cell.font = header_font
            cell.border = border
    
    for col in ['B', 'C', 'D', 'E']:
        for row in range(2, len(score_summary) + 2):
            ws_scores[f'{col}{row}'].number_format = '0.0000'
    
    ws_scores.column_dimensions['A'].width = 15
    for col in ['B', 'C', 'D', 'E']:
        ws_scores.column_dimensions[col].width = 12
    
    # ========== SHEET 4: OUTREACH ANALYSIS ==========
    ws_outreach = wb.create_sheet("Outreach Analysis", 3)
    
    outreach_display = outreach_summary[[
        'lead_name', 'company', 'total_interactions', 'total_emails', 
        'emails_sent', 'total_tasks', 'tasks_completed', 'total_meetings', 
        'meetings_scheduled'
    ]].copy()
    
    for r_idx, row in enumerate(dataframe_to_rows(outreach_display, index=False, header=True), 1):
        for c_idx, value in enumerate(row, 1):
            cell = ws_outreach.cell(row=r_idx, column=c_idx, value=value)
            if r_idx == 1:
                cell.fill = header_fill
                cell.font = header_font
            cell.border = border
    
    ws_outreach.auto_filter.ref = f"A1:I{len(outreach_display) + 1}"
    ws_outreach.freeze_panes = "A2"
    for col in ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I']:
        ws_outreach.column_dimensions[col].width = 16
    
    # ========== SHEET 5: EMAIL PERFORMANCE ==========
    ws_emails = wb.create_sheet("Email Performance", 4)
    
    email_display = emails[[
        'email_id', 'lead_id', 'recipient_email', 'subject', 
        'status', 'sent_at', 'created_at'
    ]].copy()
    
    for r_idx, row in enumerate(dataframe_to_rows(email_display, index=False, header=True), 1):
        for c_idx, value in enumerate(row, 1):
            cell = ws_emails.cell(row=r_idx, column=c_idx, value=value)
            if r_idx == 1:
                cell.fill = header_fill
                cell.font = header_font
            cell.border = border
    
    ws_emails.auto_filter.ref = f"A1:G{len(email_display) + 1}"
    ws_emails.freeze_panes = "A2"
    ws_emails.column_dimensions['A'].width = 36
    ws_emails.column_dimensions['B'].width = 36
    ws_emails.column_dimensions['C'].width = 25
    ws_emails.column_dimensions['D'].width = 30
    ws_emails.column_dimensions['E'].width = 12
    ws_emails.column_dimensions['F'].width = 18
    ws_emails.column_dimensions['G'].width = 18
    
    # ========== SHEET 6: TASK PERFORMANCE ==========
    ws_tasks = wb.create_sheet("Task Performance", 5)
    
    task_display = tasks[[
        'task_id', 'lead_id', 'title', 'priority', 'status', 'due_date', 'created_at'
    ]].copy()
    
    for r_idx, row in enumerate(dataframe_to_rows(task_display, index=False, header=True), 1):
        for c_idx, value in enumerate(row, 1):
            cell = ws_tasks.cell(row=r_idx, column=c_idx, value=value)
            if r_idx == 1:
                cell.fill = header_fill
                cell.font = header_font
            cell.border = border
    
    ws_tasks.auto_filter.ref = f"A1:G{len(task_display) + 1}"
    ws_tasks.freeze_panes = "A2"
    ws_tasks.column_dimensions['A'].width = 36
    ws_tasks.column_dimensions['B'].width = 36
    ws_tasks.column_dimensions['C'].width = 30
    ws_tasks.column_dimensions['D'].width = 12
    ws_tasks.column_dimensions['E'].width = 12
    ws_tasks.column_dimensions['F'].width = 18
    ws_tasks.column_dimensions['G'].width = 18
    
    # ========== SHEET 7: MEETING ANALYTICS ==========
    ws_meetings = wb.create_sheet("Meeting Analytics", 6)
    
    meeting_display = meetings[[
        'meeting_id', 'lead_id', 'title', 'status', 'start_time', 
        'end_time', 'approved_at', 'rejected_at', 'created_at'
    ]].copy()
    
    for r_idx, row in enumerate(dataframe_to_rows(meeting_display, index=False, header=True), 1):
        for c_idx, value in enumerate(row, 1):
            cell = ws_meetings.cell(row=r_idx, column=c_idx, value=value)
            if r_idx == 1:
                cell.fill = header_fill
                cell.font = header_font
            cell.border = border
    
    ws_meetings.auto_filter.ref = f"A1:I{len(meeting_display) + 1}"
    ws_meetings.freeze_panes = "A2"
    ws_meetings.column_dimensions['A'].width = 36
    ws_meetings.column_dimensions['B'].width = 36
    ws_meetings.column_dimensions['C'].width = 30
    ws_meetings.column_dimensions['D'].width = 16
    ws_meetings.column_dimensions['E'].width = 18
    ws_meetings.column_dimensions['F'].width = 18
    ws_meetings.column_dimensions['G'].width = 18
    ws_meetings.column_dimensions['H'].width = 18
    ws_meetings.column_dimensions['I'].width = 18
    
    # ========== SHEET 8: WORKFLOW PERFORMANCE ==========
    ws_workflows = wb.create_sheet("Workflow Performance", 7)
    
    workflow_display = workflows[[
        'workflow_id', 'goal', 'status', 'success_flag',
        'workflow_duration_seconds', 'created_at', 'updated_at'
    ]].copy()
    workflow_display.columns = [
        'workflow_id', 'goal', 'status', 'success_flag',
        'duration_seconds', 'created_at', 'updated_at'
    ]
    
    for r_idx, row in enumerate(dataframe_to_rows(workflow_display, index=False, header=True), 1):
        for c_idx, value in enumerate(row, 1):
            cell = ws_workflows.cell(row=r_idx, column=c_idx, value=value)
            if r_idx == 1:
                cell.fill = header_fill
                cell.font = header_font
            cell.border = border
    
    ws_workflows.auto_filter.ref = f"A1:G{len(workflow_display) + 1}"
    ws_workflows.freeze_panes = "A2"
    ws_workflows.column_dimensions['A'].width = 36
    ws_workflows.column_dimensions['B'].width = 50
    ws_workflows.column_dimensions['C'].width = 15
    ws_workflows.column_dimensions['D'].width = 12
    ws_workflows.column_dimensions['E'].width = 16
    ws_workflows.column_dimensions['F'].width = 18
    ws_workflows.column_dimensions['G'].width = 18
    
    # ========== SHEET 9: AGENT PERFORMANCE ==========
    ws_agents = wb.create_sheet("Agent Performance", 8)
    
    agent_display = agent_performance.copy()
    
    for r_idx, row in enumerate(dataframe_to_rows(agent_display, index=False, header=True), 1):
        for c_idx, value in enumerate(row, 1):
            cell = ws_agents.cell(row=r_idx, column=c_idx, value=value)
            if r_idx == 1:
                cell.fill = header_fill
                cell.font = header_font
            cell.border = border
    
    for row in range(2, len(agent_display) + 2):
        ws_agents[f'E{row}'].number_format = '0.0000'
        ws_agents[f'F{row}'].number_format = '0.00'
    
    ws_agents.column_dimensions['A'].width = 25
    ws_agents.column_dimensions['B'].width = 15
    ws_agents.column_dimensions['C'].width = 18
    ws_agents.column_dimensions['D'].width = 15
    ws_agents.column_dimensions['E'].width = 12
    ws_agents.column_dimensions['F'].width = 16
    ws_agents.column_dimensions['G'].width = 12
    
    # ========== SHEET 10: INTERACTION ANALYSIS ==========
    ws_interactions = wb.create_sheet("Interaction Analysis", 9)
    
    interaction_display = interactions[[
        'interaction_id', 'lead_id', 'type', 'direction', 
        'interaction_date', 'sentiment', 'summary'
    ]].copy()
    
    for r_idx, row in enumerate(dataframe_to_rows(interaction_display, index=False, header=True), 1):
        for c_idx, value in enumerate(row, 1):
            cell = ws_interactions.cell(row=r_idx, column=c_idx, value=value)
            if r_idx == 1:
                cell.fill = header_fill
                cell.font = header_font
            cell.border = border
    
    ws_interactions.auto_filter.ref = f"A1:G{len(interaction_display) + 1}"
    ws_interactions.freeze_panes = "A2"
    ws_interactions.column_dimensions['A'].width = 36
    ws_interactions.column_dimensions['B'].width = 36
    ws_interactions.column_dimensions['C'].width = 12
    ws_interactions.column_dimensions['D'].width = 12
    ws_interactions.column_dimensions['E'].width = 18
    ws_interactions.column_dimensions['F'].width = 12
    ws_interactions.column_dimensions['G'].width = 40
    
    wb.save(excel_path)
    print(f"✓ Excel workbook created: {excel_path}")


# ============================================================================
# POWER BI CSV EXPORT
# ============================================================================

def export_powerbi_csvs(
    output_dir: Path,
    leads: pd.DataFrame,
    interactions: pd.DataFrame,
    workflows: pd.DataFrame,
    workflow_steps: pd.DataFrame,
    emails: pd.DataFrame,
    tasks: pd.DataFrame,
    meetings: pd.DataFrame,
    outreach_summary: pd.DataFrame,
    agent_performance: pd.DataFrame,
) -> None:
    """Export clean CSV files for Power BI."""
    
    datasets = {
        "leads.csv": leads,
        "interactions.csv": interactions,
        "workflows.csv": workflows,
        "workflow_steps.csv": workflow_steps,
        "emails.csv": emails,
        "tasks.csv": tasks,
        "meetings.csv": meetings,
        "outreach_summary.csv": outreach_summary,
        "agent_performance.csv": agent_performance,
    }
    
    for filename, df in datasets.items():
        filepath = output_dir / filename
        df.to_csv(filepath, index=False)
        print(f"✓ {filename}: {len(df)} rows")


# ============================================================================
# MAIN EXECUTION
# ============================================================================

def main():
    """Execute the analytics export pipeline."""
    
    print("\n" + "=" * 80)
    print("SALES WORKFLOW ANALYTICS EXPORT")
    print("=" * 80 + "\n")
    
    try:
        # Connect to database
        print("Connecting to database...")
        db = SessionLocal()
        
        print("Extracting data from database...\n")
        
        # Extract operational datasets
        leads = extract_leads(db)
        interactions = extract_interactions(db)
        workflows = extract_workflows(db)
        workflow_steps = extract_workflow_steps(db)
        emails = extract_emails(db)
        tasks = extract_tasks(db)
        meetings = extract_meetings(db)
        
        print(f"  Leads: {len(leads)}")
        print(f"  Interactions: {len(interactions)}")
        print(f"  Workflows: {len(workflows)}")
        print(f"  Workflow Steps: {len(workflow_steps)}")
        print(f"  Emails: {len(emails)}")
        print(f"  Tasks: {len(tasks)}")
        print(f"  Meetings: {len(meetings)}\n")
        
        # Transform into analytical datasets
        print("Transforming data...")
        outreach_summary = create_outreach_summary(leads, interactions, emails, tasks, meetings)
        agent_performance = create_agent_performance(workflow_steps)
        print(f"  Outreach Summary: {len(outreach_summary)} leads")
        print(f"  Agent Performance: {len(agent_performance)} agents\n")
        
        # Validate data quality
        print("Validating data quality...")
        validation_report = validate_data_quality(
            leads, interactions, workflows, workflow_steps, emails, tasks, meetings
        )
        print_validation_report(validation_report)
        
        # Generate Excel workbook
        print("Generating Excel workbook...")
        create_excel_workbook(
            EXCEL_OUTPUT,
            leads, interactions, workflows, workflow_steps,
            emails, tasks, meetings, outreach_summary, agent_performance
        )
        
        # Export Power BI CSVs
        print("\nExporting Power BI datasets:")
        export_powerbi_csvs(
            POWERBI_DIR,
            leads, interactions, workflows, workflow_steps,
            emails, tasks, meetings, outreach_summary, agent_performance
        )
        
        # Print summary
        print("\n" + "=" * 80)
        print("ANALYTICS EXPORT COMPLETE")
        print("=" * 80)
        print(f"\nExcel Workbook: {EXCEL_OUTPUT}")
        print(f"Power BI CSVs: {POWERBI_DIR}/\n")
        
        db.close()
        
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
