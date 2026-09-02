from pydantic import BaseModel
from typing import Literal, Optional


class PlannerFlags(BaseModel):
    """Validated execution flags returned by the Planner Agent.

    Centralized schema for agent outputs. Additional agent output schemas
    (StrategistOutput, ActionOutput, VerificationOutput) will be added here
    in subsequent refactors so all agent contracts are maintained in one
    place.
    """

    include_strategist: bool = True
    send_email: bool = True
    manual_review: bool = False
    schedule_meeting: bool = False
    execution_mode: Literal["initial", "follow_up", "reengagement"] = "follow_up"


class ReportRequest(BaseModel):
    """Validated read-only report request returned by the Planner Agent
    when a goal is a pure informational/analytics question rather than an
    action to carry out (see PlannerAgent's intent classification).

    report_type selects which deterministic query the Reporter Agent runs;
    the optional params narrow that query (e.g. which status to count,
    how many top leads to list). Unrecognized/omitted report_type falls
    back to "generic_summary", which returns overall lead counts rather
    than failing the workflow.
    """

    report_type: Literal[
        "count_by_status",
        "top_n_conversion",
        "percent_above_threshold",
        "industry_most_leads",
        "avg_conversion_by_industry",
        "workflow_success_count",
        "agent_highest_execution_time",
        "generic_summary",
    ] = "generic_summary"
    status: Optional[str] = None
    n: Optional[int] = None
    threshold: Optional[float] = None
