Autonomous Sales Workflow Automation

An AI-powered multi-agent sales workflow automation system that automates lead prioritization, personalized outreach, follow-up task creation, and meeting scheduling workflows while keeping human approval in the loop for calendar scheduling.


Overview

Sales teams often spend significant time manually:

- Identifying which leads should be contacted first
- Reviewing lead history
- Preparing personalized outreach
- Sending follow-up emails
- Creating CRM follow-up tasks
- Coordinating meetings
- Verifying whether actions were completed successfully

This project automates that workflow using a multi-agent architecture

The system receives a high-level sales objective such as:
Follow up with contacted leads

It then analyzes the objective, identifies the appropriate leads, ranks them using machine learning, generates an outreach strategy, performs controlled actions, and verifies the results.

Meeting scheduling follows a **human-in-the-loop approval process**. The system creates a meeting proposal first, but does not generate a calendar invite until the manager explicitly approves it.

Key Features

- Multi-agent autonomous sales workflow
- LLM-powered planning and sales strategy generation
- Deterministic fallback when the LLM is unavailable
- XGBoost-based lead prioritization
- Retrieval-Augmented Generation (RAG)
- Chroma vector database for company knowledge retrieval
- Ollama for local LLM inference
- FastAPI backend
- SQLite/SQLAlchemy database
- Automated follow-up task creation
- Controlled email delivery
- Human approval for meeting scheduling
- RFC5545-compliant `.ics` calendar invitations
- Google Calendar / Outlook / Apple Calendar compatible ICS files
- Workflow verification and auditing
- CRM status synchronization
- Retry and failure-handling mechanisms
- WebSocket-based workflow logs
- REST APIs for leads, workflows, statistics, and meetings

 System Architecture

The overall workflow is:


                    User Sales Goal
                          |
                          v
                  +---------------+
                  | Planner Agent |
                  +---------------+
                          |
                          v
               +----------------------+
               | Lead Prioritizer     |
               | Agent                |
               +----------------------+
                          |
                     XGBoost ML
                          |
                          v
               Top High-Priority Leads
                          |
                          v
               +----------------------+
               | Sales Strategist     |
               | Agent                |
               +----------------------+
                    /           \
                   /             \
                RAG              LLM
                 |                |
              Chroma           Ollama
                 \                /
                  \              /
                   v            v
                Outreach Strategy
                       |
                       v
                +-------------+
                | Action      |
                | Agent       |
                +-------------+
                  /    |     \
                 /     |      \
             Email    Task    Meeting
                       |        |
                       |        v
                       |   Pending Approval
                       |        |
                       |    Manager Decision
                       |       /    \
                       |   Approve  Reject
                       |      |       |
                       |      v       v
                       |     ICS    Rejected
                       |
                       v
              +------------------+
              | Verification     |
              | Agent            |
              +------------------+
                       |
                       v
              +------------------+
              | CRM Janitor      |
              | Agent            |
              +------------------+
                       |
                       v
               Final Workflow State


 Agent Architecture

The system consists of multiple specialized agents.

1. Planner Agent

The Planner Agent converts the user's natural-language sales goal into a structured plan.

For example:

Goal:
"Follow up with contacted leads"

The Planner determines:


Target lead status = contacted


The planner does not directly perform sales actions.

Its responsibility is to determine **what the workflow should target**.

Example log:


[Planner Agent]
Analyzing sales goal: 'follow up with contacted leads'

Planning complete.
Target lead status set to: 'contacted'.




 2. Lead Prioritizer Agent

The Lead Prioritizer retrieves leads matching the Planner's target criteria.

For example:


Target status = contacted

Suppose the database contains:


77 contacted leads


The system retrieves those leads and passes them through the XGBoost model.

Example:


Rank 1: Patrick Estrada - Probability: 0.3177
Rank 2: Thomas Proctor - Probability: 0.2441
Rank 3: Mark Taylor - Probability: 0.2441
Rank 4: Lauren Robinson - Probability: 0.2435
Rank 5: Joshua Avila - Probability: 0.2435


The top 5 leads are selected for outreach.

This prevents the system from treating every lead equally.



3. XGBoost Lead Scoring

The project uses **XGBoost** to estimate the probability that a lead will convert.

The model produces a probability score for each lead.

For example:


Patrick Estrada       0.3177
Thomas Proctor        0.2441
Mark Taylor           0.2441
Lauren Robinson       0.2435
Joshua Avila          0.2435


The leads are then ranked from highest to lowest probability.

The system selects the highest-ranked leads for strategic outreach.
Why XGBoost?

XGBoost was selected because:

* It performs well on structured/tabular data
* It handles nonlinear relationships
* It works well with relatively small datasets
* It provides probability estimates
* It is fast enough for workflow execution
* It is commonly used for classification and ranking problems


4. Sales Strategist Agent

The Sales Strategist creates a personalized outreach strategy for each selected lead.

It analyzes:

* Lead information
* Company information
* Recent interaction history
* Retrieved company knowledge
* Sales context

The agent uses RAG to retrieve relevant information from the knowledge base.

Example:

Retrieved 904 characters of company knowledge for Foley LLC


The retrieved context is then provided to the LLM to generate a relevant strategy and email.

---

5. RAG Pipeline

The project uses Retrieval-Augmented Generation to provide the LLM with relevant company information.

The general pipeline is:


Company Knowledge
       |
       v
Document Processing
       |
       v
Embeddings
       |
       v
Chroma Vector Database
       |
       v
Similarity Search
       |
       v
Relevant Context
       |
       v
LLM


Instead of asking the LLM to generate an outreach strategy using only its general knowledge, the system retrieves relevant information from the project's knowledge base.

This helps make generated outreach more context-aware.



 6. Ollama

The project uses **Ollama** to run the LLM locally.

The architecture is:


Sales Strategist
       |
       v
     Ollama
       |
       v
 Local LLM Model
       |
       v
Strategy + Email

The local LLM approach provides:

* Local inference
* No dependency on external LLM APIs
* Better control over development
* Lower external API dependency


7. Deterministic Fallback

LLM systems can fail because of:

* Timeouts
* Model availability issues
* Invalid responses
* Parsing errors
* Network problems

The project therefore includes a deterministic fallback.

For example:


Ollama request timed out.

Using deterministic fallback response.


Instead of stopping the entire workflow, the system generates a predefined rule-based outreach strategy.

Example:

FALLBACK_GENERATED:
Deterministic outreach created for Patrick.

Reason:
llm_unavailable_or_request_failure


This makes the workflow more reliable.

The architecture becomes:

                 LLM Request
                     |
              +------+------+
              |             |
           Success        Failure
              |             |
              v             v
         LLM Response   Deterministic
                         Fallback
              \             /
               \           /
                v         v
             Outreach Strategy


8. Action Agent

The Action Agent is responsible for executing the actions generated by the Sales Strategist.

It can perform:

1. Email delivery
2. CRM follow-up task creation
3. Meeting proposal creation

Example:


EMAIL API SUCCESS
TASK SUCCESS
MEETING PROPOSAL CREATED (awaiting approval)

# Email Workflow

Emails are sent through a controlled email delivery mechanism.

The workflow records the provider's email ID.

Example:


EMAIL API SUCCESS:
Provider email ID: 50ae19b9-308a-4ab0-8a46-5f41c5f585ff


This provides traceability for the email action.

---

# CRM Task Creation

The Action Agent creates a follow-up task in the CRM.

Example:


TASK SUCCESS:
CRM follow-up task created:
'Follow up call with Patrick Estrada'


This ensures that follow-up activities are recorded in the system.

---

# Meeting Scheduling

Meeting scheduling uses a **human-in-the-loop approval model**.

The system does NOT immediately schedule a meeting.

Instead, the Action Agent creates a meeting proposal.

Example:


MEETING PROPOSAL CREATED (awaiting approval):

'15-minute reconnect with Foley LLC'


The meeting initially has:


status = pending_approval


No calendar invitation is generated at this point.
Meeting Approval Flow

The workflow is:


Action Agent
     |
     v
Meeting Proposal
     |
     v
pending_approval
     |
     v
Manager Reviews
     |
   +---+---+
   |       |
Approve   Reject
   |       |
   v       v
scheduled rejected
   |
   v
Generate .ics


This prevents the AI system from automatically putting meetings on a manager's calendar without human approval.


# Calendar Invitations

Once a manager approves the meeting, the system generates an `.ics` calendar file.

The `.ics` file follows the **RFC5545 calendar format**.

It can be imported into:

* Microsoft Outlook
* Google Calendar
* Apple Calendar
* Other standards-compliant calendar applications

The calendar file contains:


BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:...
DTSTAMP:...
DTSTART:...
DTEND:...
SUMMARY:...
DESCRIPTION:...
ORGANIZER:...
ATTENDEE:...
END:VEVENT
END:VCALENDAR

---

# UTC Time Handling

The system converts timezone-aware datetimes into UTC.

The timestamp format is:

YYYYMMDDTHHMMSSZ


The `Z` indicates UTC.

For example:

20260814T202921Z


This improves compatibility across different calendar applications and timezones.


RFC5545 Text Escaping

Calendar text fields can contain special characters.

The system escapes:


\  -> \\
,  -> \,
;  -> \;
newline -> \n


This prevents malformed ICS files.



Meeting Approval APIs

The backend exposes APIs for managing meeting approvals.

### View pending meetings


GET /api/meetings/pending-approvals


This returns meetings waiting for manager approval.



Approve a meeting

http
POST /api/meetings/{meeting_id}/approve


When approved:


pending_approval
       |
       v
scheduled
       |
       v
Generate .ics


The `.ics` path and filename are stored with the meeting.


 Reject a meeting
http
POST /api/meetings/{meeting_id}/reject


When rejected:


pending_approval
       |
       v
rejected


No calendar invitation is generated.



Meeting Statuses

Meetings can have different states:


pending_approval
scheduled
rejected
cancelled
completed


The state controls what actions are allowed.

For example:


pending_approval -> approve -> scheduled

pending_approval -> reject -> rejected


Trying to approve an already scheduled meeting is rejected rather than generating another calendar invite.



Verification Agent

The Verification Agent checks whether the actions performed by the Action Agent were successful.

It verifies things such as:

* Email delivery
* CRM task creation
* Meeting proposal creation
* Action execution status

Example:


Verification SUCCESS:
All controlled email deliveries were accepted,
CRM follow-up tasks were created,
and CRM meeting proposals were recorded.


The verifier prevents successful and pending states from being incorrectly treated as failures.



CRM Janitor Agent

The CRM Janitor is responsible for final CRM synchronization and cleanup.

It:

* Commits CRM status updates
* Audits workflow state
* Synchronizes final lead status
* Reports pending meeting approvals

Example:


Janitor checks completed.
CRM status updated to 'contacted' for 5 leads.

Workflow final state synchronized.


Workflow Execution Example

Suppose the user enters:


Follow up with contacted leads


The complete process is:

Step 1 — Planner


Goal:
Follow up with contacted leads

Target:
contacted leads


Step 2 — Lead Prioritizer

The system finds:

77 contacted leads


XGBoost scores them and selects the top 5.

Dtep 3 — Sales Strategist

For each lead:


Lead History
     +
Company Knowledge
     +
RAG Context
     +
LLM
     |
     v
Personalized Outreach

Step 4 — Action Agent

The system:


Send Email
Create CRM Task
Create Meeting Proposal


The meeting remains:


pending_approval


Step 5 — Manager Approval

The manager reviews the meeting.

If approved:


pending_approval
       ↓
scheduled
       ↓
Generate .ics


If rejected:


pending_approval
       ↓
rejected

Step 6 — Verification

The Verification Agent checks that the actions were correctly executed.
Step 7 — CRM Janitor

The Janitor synchronizes the final CRM state.

Technology Stack
Backend

* Python
* FastAPI
* Uvicorn
* SQLAlchemy

Database

* SQLite
* SQLAlchemy ORM

Machine Learning

* XGBoost
* scikit-learn
* pandas
* NumPy

AI / LLM

* Ollama
* Local LLM
* RAG

 Vector Database

* Chroma

## APIs

* REST API
* WebSocket workflow logs

## Calendar

* RFC5545 `.ics`
* Python standard library

---

# Project Structure

```text
sales_workflow_automation/
│
├── backend/
│   │
│   ├── app/
│   │   ├── agents/
│   │   │   ├── planner.py
│   │   │   ├── prioritizer.py
│   │   │   ├── strategist.py
│   │   │   ├── action.py
│   │   │   ├── verifier.py
│   │   │   └── janitor.py
│   │   │
│   │   ├── api/
│   │   │   ├── leads.py
│   │   │   ├── workflows.py
│   │   │   ├── statistics.py
│   │   │   └── meetings.py
│   │   │
│   │   ├── database/
│   │   │   └── models.py
│   │   │
│   │   ├── rag/
│   │   │   └── retriever.py
│   │   │
│   │   ├── services/
│   │   │   └── calendar_invite.py
│   │   │
│   │   ├── schemas/
│   │   │   └── meeting.py
│   │   │
│   │   └── main.py
│   │
│   ├── generated_invites/
│   │
│   ├── scripts/
│   │
│   ├── requirements.txt
│   └── ...
│
└── README.md
```

---

# Installation

Clone the repository:

```bash
git clone https://github.com/deborah0888/sales-workflow-automation.git
```

Move into the project:

```bash
cd sales-workflow-automation
```

Move into the backend:

```bash
cd backend
```

---

# Create Virtual Environment

On Windows:

```bash
python -m venv venv
```

Activate it:

```bash
venv\Scripts\activate
```

You should see:

```text
(venv)
```

at the beginning of the terminal prompt.

---

# Install Dependencies

```bash
pip install -r requirements.txt
```

---

# Environment Configuration

Create a `.env` file inside the backend directory.

Configure the required environment variables according to the project's configuration.

Typical configuration includes:

```env
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:3b
```

Other project-specific settings should be configured according to the existing configuration file.

---

# Running Ollama

Install and start Ollama separately.

Verify that it is available:

```bash
ollama --version
```

Pull the required model:

```bash
ollama pull qwen2.5:3b
```

Then run Ollama.

The backend can communicate with the local Ollama service.

---

# Running the Backend

From the `backend` directory:

```bash
uvicorn app.main:app --reload
```

The backend should start at:

```text
http://127.0.0.1:8000
```

---

# API Documentation

FastAPI automatically provides Swagger documentation.

Open:

```text
http://127.0.0.1:8000/docs
```

You can test APIs directly from the Swagger interface.

---

# Health Check

The application provides a health endpoint.

Example:

```http
GET /health
```

Expected response:

```json
{
  "status": "healthy"
}
```

---

# Workflow API

A workflow can be started by sending a sales objective.

Example:

```http
POST /api/workflows
```

Request:

```json
{
  "goal": "Follow up with contacted leads"
}
```

The backend starts the multi-agent workflow.

---

# Workflow Logs

The application provides real-time workflow logging through WebSockets.

Example:

```text
Planner Agent
      ↓
Lead Prioritizer Agent
      ↓
Sales Strategist Agent
      ↓
Action Agent
      ↓
Verification Agent
      ↓
CRM Janitor Agent
```

This makes the execution process visible to the user.

---

# Example Workflow Output

A successful workflow may produce logs such as:

```text
[Planner Agent]
Planning complete.

[Lead Prioritizer Agent]
Found 77 leads matching status 'contacted'.

[Lead Prioritizer Agent]
ML Scoring complete.
Top 5 leads selected.

[Sales Strategist Agent]
LLM-generated strategies created.

[Action Agent]
EMAIL API SUCCESS

[Action Agent]
TASK SUCCESS

[Action Agent]
MEETING PROPOSAL CREATED (awaiting approval)

[Verification Agent]
Verification SUCCESS

[CRM Janitor Agent]
Workflow final state synchronized.
```

---

# Failure Handling

The system is designed to avoid failing the entire workflow because of a single unreliable component.

For example:

```text
LLM timeout
      |
      v
Deterministic fallback
      |
      v
Workflow continues
```

Similarly, calendar generation errors are handled separately from the main workflow.

---

# Database

SQLAlchemy is used as the ORM.

The database stores information related to:

* Leads
* Lead history
* Workflows
* Meetings
* Tasks
* Actions
* Workflow execution state

The system maintains workflow state so that actions can be tracked and verified.

---

# Human-in-the-Loop Design

The system is intentionally not fully autonomous for high-impact calendar actions.

Instead:

```text
AI recommends
      ↓
Manager reviews
      ↓
Manager approves/rejects
      ↓
System executes
```

This is important because automatically scheduling meetings can create unwanted commitments.

The AI can automate repetitive work while keeping the final scheduling decision with the human.

---

# Why Not Automatically Schedule Meetings?

A meeting invitation is an external action that can affect a person's calendar.

Automatically generating an invitation without approval could result in:

* Incorrect meeting times
* Unwanted calendar events
* Scheduling conflicts
* Meetings being created without managerial review

Therefore, the system separates:

```text
Recommendation
```

from:

```text
Execution
```

The AI proposes the meeting, while the manager controls whether it becomes a scheduled calendar event.

---

# Reliability Design

The system includes several mechanisms to improve reliability:

### LLM fallback

If Ollama fails:

```text
LLM
 ↓
Failure
 ↓
Deterministic fallback
```

### Meeting approval

Calendar generation is gated:

```text
Meeting proposal
 ↓
Manager approval
 ↓
ICS generation
```

### Verification

Actions are independently checked after execution.

### Duplicate protection

The Action Agent checks whether an action has already been processed before creating duplicate actions.

### Idempotent approval

Approving an already scheduled meeting does not generate duplicate calendar invitations.

---

# Important Design Decisions

## Why FastAPI?

FastAPI was selected because it:

* Provides fast REST APIs
* Supports asynchronous Python
* Has automatic OpenAPI/Swagger documentation
* Works well with Python-based ML and AI components
* Supports WebSockets

---

## Why PostgreSQL/SQL Database?

A relational database is suitable for structured CRM information such as:

```text
Lead
Company
Status
Workflow
Task
Meeting
Action
```

Relationships between these entities can be represented clearly using relational models.

---

## Why XGBoost?

XGBoost works particularly well for structured/tabular lead data and provides probability scores that can be used for ranking.

---

## Why Ollama?

Ollama allows the project to run LLM inference locally.

This reduces dependence on external LLM APIs during development and provides more control over the model environment.

---

## Why RAG?

RAG allows the system to retrieve relevant company information before generating outreach.

Instead of:

```text
Lead → LLM → Email
```

the system uses:

```text
Lead
 +
History
 +
Retrieved Company Knowledge
        ↓
       LLM
        ↓
Personalized Email
```

---

# Challenges

Some of the major technical challenges include:

### 1. LLM reliability

LLM requests can timeout or return invalid output.

Solution:

```text
LLM → validation → fallback
```

---

### 2. Structured LLM output

The system expects particular sections from the LLM response.

If required sections are missing, the response is rejected and the deterministic fallback is used.

---

### 3. Calendar compatibility

Calendar files need to follow a standard format.

The project uses RFC5545-compatible `.ics` files with:

* UTC timestamps
* Proper escaping
* Unique event IDs
* VEVENT structure

---

### 4. Human approval

The system needed to distinguish between:

```text
Meeting proposed
```

and:

```text
Meeting actually scheduled
```

This resulted in explicit meeting states such as:

```text
pending_approval
scheduled
rejected
```

---

### 5. Database schema evolution

Adding new meeting fields to an existing database requires schema updates.

A migration script is used so that existing seeded data does not have to be deleted.

---

### 6. Datetime serialization

Datetime objects cannot always be directly stored in JSON workflow state.

The project converts datetime values into serializable ISO format when required.

Example:

```text
datetime object
      ↓
.isoformat()
      ↓
"2026-08-14T20:29:21"
```

---

# Security and Safety Considerations

The current system is designed primarily as a controlled development/demo environment.

Production deployment would require additional protections such as:

* Authentication
* Authorization
* Secure secrets management
* Rate limiting
* Audit logging
* Secure public approval links
* Multi-user access control
* Stronger email provider integration
* Production-grade database migrations
* Data privacy controls

---

# Future Improvements

Possible future improvements include:

* Production PostgreSQL deployment
* Full authentication and role-based authorization
* Improved ML evaluation and model monitoring
* More advanced lead features
* Better LLM evaluation
* Automated test suite
* Richer frontend approval dashboard
* Production email integration
* Calendar API integrations
* Lead accept/decline workflow
* Improved observability and monitoring
* Human feedback loop for improving lead scoring

---

# Project Goal

The ultimate goal of the project is to demonstrate how AI agents, machine learning, retrieval systems, and traditional backend systems can work together to automate a realistic sales workflow.

The system combines:

```text
Natural Language Planning
          +
Machine Learning
          +
RAG
          +
LLM
          +
CRM Automation
          +
Human Approval
          +
Verification
```

into one end-to-end autonomous sales workflow.

---

# Example End-to-End Flow

```text
User:
"Follow up with contacted leads"
          |
          v
Planner
"Target contacted leads"
          |
          v
Lead Prioritizer
"Find 77 contacted leads"
          |
          v
XGBoost
"Rank leads by conversion probability"
          |
          v
Top 5 Leads
          |
          v
Sales Strategist
          |
       +--+--+
       |     |
      RAG   Ollama
       |     |
       +--+--+
          |
          v
Personalized Outreach
          |
          v
Action Agent
     /     |      \
    /      |       \
 Email    Task    Meeting
                  Proposal
                     |
                     v
              Manager Approval
                 /       \
             Approve     Reject
                |           |
                v           v
             .ics file   Rejected
                |
                v
          Verification
                |
                v
           CRM Janitor
                |
                v
       Workflow Completed
```

---

# Conclusion

This project demonstrates an end-to-end AI-driven sales automation pipeline where different specialized agents are responsible for different stages of the workflow.

Rather than using one large AI component to perform everything, responsibilities are separated:

```text
Planner
   ↓
Prioritizer
   ↓
Strategist
   ↓
Action
   ↓
Verification
   ↓
Janitor
```

This architecture improves separation of concerns, reliability, observability, and maintainability while allowing AI to automate repetitive sales operations.

The most important design principle is:

> **Automate the repetitive work, but keep humans in control of consequential actions.**
