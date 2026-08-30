# Sales Workflow Analytics Layer

## Overview

This analytics module provides a **read-only** data extraction, transformation, and reporting pipeline for the Autonomous Sales Workflow Automation system. It extracts operational data from the database, transforms it using Python and pandas, and produces professional analytical outputs suitable for business intelligence and data analysis interviews.

**Key Principle**: The analytics layer does NOT modify the application database, workflow behavior, or any agent logic. It is purely observational.

---

## Architecture

```
Database (SQLite/PostgreSQL)
    ↓
Python Data Extraction (SQLAlchemy)
    ↓
Pandas Transformation & Aggregation
    ↓
Data Quality Validation
    ↓
┌─────────────────────────┬──────────────────────┐
│                         │                      │
↓                         ↓                      ↓
Excel Workbook      Power BI CSVs         Console Report
(10 sheets)         (9 datasets)          (Metrics & Issues)
```

---

## Running the Analytics Export

### Prerequisites

Ensure the following Python packages are installed:

```bash
pip install pandas openpyxl sqlalchemy
```

These are already included in `backend/requirements.txt`.

### Execution

From the project root:

```bash
python -m backend.app.analytics.analytics_export
```

Or from the backend directory:

```bash
cd backend
python -m app.analytics.analytics_export
```

The script will:
1. Connect to the configured database (SQLite or PostgreSQL)
2. Extract all relevant operational tables
3. Transform data into analytical datasets
4. Validate data quality
5. Generate Excel workbook
6. Export Power BI-ready CSV files
7. Print a validation report to the console

### Output Locations

- **Excel Workbook**: `analytics/output/sales_workflow_analytics.xlsx`
- **Power BI CSVs**: `analytics/output/powerbi/*.csv`

---

## Data Extraction Process

The analytics export extracts data from these operational tables:

### 1. Leads (`leads` table)
- **Fields**: ID, name, email, company, industry, employee count, lead source, status, conversion probability, timestamps
- **Derived Fields**:
  - `lead_name`: Concatenated first + last name
  - `score_bucket`: Conversion probability categorized as Very High (≥0.8), High (0.6-0.79), Medium (0.4-0.59), Low (<0.4)
  - `is_converted`: Binary flag (1 if status = "converted", else 0)
  - `days_since_created`: Age of lead in days

### 2. Interactions (`interactions` table)
- **Fields**: ID, lead ID, type (email/call/meeting/web_activity), direction (inbound/outbound), date, summary, sentiment
- **Used For**: Understanding engagement patterns and lead sentiment over time

### 3. Workflows (`workflows` table)
- **Fields**: ID, goal, status, timestamps
- **Derived Fields**:
  - `workflow_duration_seconds`: Calculated from created_at and updated_at
  - `success_flag`: Binary indicator (1 if status = "completed", else 0)

### 4. Workflow Steps (`workflow_steps` table)
- **Fields**: ID, workflow ID, agent name, status, retry count, execution time, timestamps
- **Used For**: Agent performance analysis and workflow reliability tracking

### 5. Emails (`emails` table)
- **Fields**: ID, lead ID, workflow ID, recipient, subject, status (draft/sending/sent/failed), error message, timestamps
- **Note**: No email open/click tracking is captured by the current system

### 6. Tasks (`tasks` table)
- **Fields**: ID, lead ID, workflow ID, title, priority, status (pending/completed), due date, created_at

### 7. Meetings (`meetings` table)
- **Fields**: ID, lead ID, workflow ID, title, start/end times, timezone, status (scheduled/pending_approval/rejected/completed/cancelled/failed), approval/rejection timestamps

---

## Data Transformation & Analytics

### Lead Analytics

**Metrics Calculated**:
- Total leads in database
- Leads by status (active, inactive, contacted, converted, lost)
- Leads by source (Website, Referral, Cold Outreach, Webinar, LinkedIn, Partner)
- Leads by industry
- Average conversion probability
- Count of high-probability leads (probability > 0.6)
- Distribution of leads across score buckets

### Outreach Analytics

**Aggregated by Lead**:
- Total interactions per lead
- Total emails sent per lead
- Emails successfully delivered per lead
- Total tasks created per lead
- Tasks completed per lead
- Total meetings proposed per lead
- Meetings scheduled per lead

**Global Metrics**:
- Total emails sent across all leads
- Email delivery success rate
- Total tasks created
- Task completion rate
- Total interactions
- Interactions by type and sentiment

### Workflow Analytics

**Metrics**:
- Total workflows executed
- Completed workflows
- Failed workflows
- Workflow success rate
- Average workflow duration
- Workflow duration distribution

### Agent Performance

**Metrics by Agent**:
- Total executions
- Successful executions
- Failed executions
- Success rate
- Average execution time
- Total retries
- Retry frequency

Agents analyzed:
- Planner
- Lead Prioritizer
- Sales Strategist
- Action Agent
- Verification Agent
- Janitor Agent

### Meeting Analytics

**Statuses Tracked**:
- `pending_approval`: Awaiting human review
- `scheduled`: Approved and calendar invite created
- `rejected`: Human rejected the proposal
- `completed`: Meeting occurred (if tracked)
- `cancelled`: Lead cancelled
- `failed`: Calendar creation failed

**Metrics**:
- Total meeting proposals
- Pending approval count
- Scheduled meetings
- Rejected meetings
- Approval rate = Scheduled / (Scheduled + Rejected)

### Interaction Analysis

**Breakdown by**:
- Interaction type (email, call, meeting, web_activity)
- Direction (inbound, outbound)
- Sentiment (positive, neutral, negative)
- Date/time patterns

---

## Excel Workbook Structure

The generated `sales_workflow_analytics.xlsx` contains 10 professional worksheets:

### Sheet 1: Executive Summary
KPI dashboard with key business metrics:
- Lead counts and conversion statistics
- Workflow success metrics
- Email delivery rates
- Task completion metrics
- Meeting approval pipeline status

### Sheet 2: Lead Analysis
Detailed lead listing with:
- Name, company, industry
- Employee count, source, status
- Conversion probability and score bucket
- Age in days

Includes filtering and sorting capabilities.

### Sheet 3: Lead Scores
Pivot summary of leads by score bucket:
- Count of leads in each bucket
- Min/max/average probability per bucket
- Useful for targeting and segmentation

### Sheet 4: Outreach Analysis
Lead-centric outreach summary:
- Interaction counts
- Email metrics
- Task metrics
- Meeting metrics

All metrics aggregated per lead for easy analysis.

### Sheet 5: Email Performance
Detailed email log:
- Email ID, lead, recipient
- Subject, status (sent/failed/draft)
- Sent timestamp and error messages
- Useful for troubleshooting delivery issues

### Sheet 6: Task Performance
Task tracking log:
- Task ID, lead, title
- Priority (low/medium/high)
- Status (pending/completed)
- Due date and creation date

### Sheet 7: Meeting Analytics
Meeting proposal and approval pipeline:
- Meeting ID, lead, title
- Status, start/end times
- Approval/rejection timestamps
- Tracks the approval workflow

### Sheet 8: Workflow Performance
Workflow execution log:
- Workflow ID and goal
- Status and success flag
- Duration in seconds
- Creation and update timestamps

### Sheet 9: Agent Performance
Agent-level performance metrics:
- Agent name
- Total executions, successful/failed
- Success rate (%)
- Average execution time (seconds)
- Total retries

Sorted by execution count (most active first).

### Sheet 10: Interaction Analysis
Detailed interaction log:
- Interaction ID, lead, type
- Direction (inbound/outbound)
- Date, sentiment
- Summary text

---

## Power BI Datasets (CSV Format)

Nine CSV files are generated in `analytics/output/powerbi/`:

1. **leads.csv** — Lead master data with scores and derived fields
2. **interactions.csv** — Interaction history with sentiment and type
3. **workflows.csv** — Workflow execution records
4. **workflow_steps.csv** — Agent execution steps within workflows
5. **emails.csv** — Email send/delivery records
6. **tasks.csv** — Task creation and completion records
7. **meetings.csv** — Meeting proposals and approval status
8. **outreach_summary.csv** — Lead-centric outreach activity
9. **agent_performance.csv** — Agent-level KPIs

All CSVs use clean column names, consistent date formatting, and are optimized for Power BI import and relationship setup.

---

## KPIs Available for Reporting

### Lead-Level KPIs
- Conversion probability (model score)
- Score bucket classification
- Interaction count and sentiment
- Email engagement (sent, failed)
- Task engagement (created, completed)
- Meeting engagement (proposed, scheduled, rejected)
- Lead age
- Lead source attribution

### Workflow-Level KPIs
- Success/failure rate
- Average duration
- Agent performance by workflow type
- Retry rate

### Agent-Level KPIs
- Execution count
- Success rate
- Average execution time
- Retry frequency

### Email-Level KPIs
- Delivery rate (sent vs. failed)
- Volume over time

### Task-Level KPIs
- Completion rate
- Average age at completion

### Meeting-Level KPIs
- Proposal rate
- Approval rate (scheduled / proposed)
- Rejection rate
- Average approval time

### Outreach-Level KPIs
- Interaction rate
- Email engagement
- Task completion
- Meeting conversion

---

## Data Quality Validation

The analytics export validates data integrity before generating outputs.

### Validation Checks

1. **Duplicate IDs**: Ensures each ID is unique within its table
2. **Missing Critical Values**: Flags null IDs or key fields
3. **Conversion Probability Range**: Verifies all probabilities are in [0, 1]
4. **Workflow Duration**: Ensures durations are non-negative
5. **Execution Time**: Ensures execution times are non-negative
6. **Data Completeness**: Calculates % of null values per dataset
7. **Status Value Validation**: Checks for unexpected status values

### Validation Report

A detailed report is printed to console including:
- Row and column counts per dataset
- Percentage of null values
- List of issues found (or "No issues found")

If validation issues are found, they are logged but do NOT stop the export. This allows analytics to be generated even with minor data quality issues.

---

## Known Limitations

### 1. Email Metrics
**Not Available**: Email open rate, click-through rate, unsubscribe rate

**Reason**: The Resend email integration does not currently capture email engagement events. Emails are sent through Resend but open/click events are not tracked in the database.

**Workaround**: If email engagement tracking is needed in future, Resend API webhooks can be implemented to capture these events.

### 2. Meeting Attendance
**Not Available**: Actual meeting attendance or completion confirmation

**Reason**: The system tracks meeting proposals, approvals, and scheduling, but does not record whether the meeting actually occurred or the lead attended.

**Workaround**: Meeting completion status could be added as a future field in the meetings table.

### 3. Conversion Attribution
**Limitation**: Conversion flag only checks if status = "converted", but does not attribute the conversion to a specific email, task, or meeting.

**Reason**: The current data model does not track which action (email, task, meeting) led to a conversion.

**Workaround**: Conversion funnel analysis can be done by joining outreach records with final lead status.

### 4. Agent Generation Source Tracking
**Current Status**: Strategist agent logs "LLM_GENERATED", "FALLBACK_GENERATED", "SIMULATION" in logs, but these are stored as text in `workflow_steps.logs` (JSON text), not as structured fields.

**Limitation**: Cannot reliably extract agent generation type into a quantified metric without parsing unstructured log text.

**Workaround**: If detailed agent generation metrics are needed, a structured `generation_source` field should be added to the WorkflowStep model.

### 5. Historical Data
**Scope**: Analytics reflect the current state of the database. Historical snapshots must be archived separately if trend analysis over time is needed.

---

## Using Analytics in an Interview

### Key Talking Points

1. **Architecture**
   - "I built a separate analytics layer that extracts operational data without modifying the core workflow."
   - "The pipeline is read-only and safe to run repeatedly without impacting production."

2. **Data Pipeline**
   - "I use SQLAlchemy to connect to the existing database, pandas to transform the data, and openpyxl to generate Excel."
   - "The pipeline handles data quality validation, missing values, and type conversions automatically."

3. **Analytical Thinking**
   - "I identified available metrics from the existing schema rather than inventing unsupported ones."
   - "I created derived fields (score buckets, success flags, age calculations) to enhance analytical value."
   - "I documented limitations clearly (email open rates not tracked) to demonstrate analytical rigor."

4. **Stakeholder Value**
   - "The Excel workbook provides business users with self-service analytics."
   - "The Power BI CSV exports enable advanced visualization and dashboarding without requiring technical skills."
   - "KPI tracking allows leadership to monitor workflow efficiency and agent performance."

5. **Code Quality**
   - "The code is modular, with separate functions for extraction, transformation, and validation."
   - "Error handling and logging ensure the pipeline is debuggable and maintainable."
   - "The output is deterministic and reproducible."

---

## Next Steps

### To Use Power BI
See `POWERBI_GUIDE.md` for detailed instructions on importing the CSV files and building a professional dashboard.

### To Extend Analytics
- Add more derived fields (e.g., lead quality score, engagement index)
- Implement time-series analysis for trend detection
- Add cohort analysis (leads by source, industry, employee count)
- Track workflow performance by goal type
- Correlate agent performance with workflow success

### To Improve Data Tracking
- Add structured `generation_source` field to WorkflowStep for agent type tracking
- Implement Resend webhook handlers to capture email engagement
- Add meeting attendance/completion tracking
- Add conversion attribution fields

---

## Support & Questions

For issues running the analytics export:
1. Verify database connection: `python -m backend.app.analytics.analytics_export`
2. Check output directories exist: `analytics/output/` and `analytics/output/powerbi/`
3. Ensure all dependencies are installed: `pip install pandas openpyxl sqlalchemy`
4. Check database contains data: Query the database directly to confirm tables are populated

For analytics interpretation:
- Review the Executive Summary sheet in the Excel workbook for high-level KPIs
- Use filters in Excel sheets to drill down into specific segments
- Cross-reference Power BI CSVs for exact values

---

**Last Updated**: 2026-08-30  
**Version**: 1.0  
**Status**: Production Ready
