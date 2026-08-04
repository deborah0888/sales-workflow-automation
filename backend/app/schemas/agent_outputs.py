from pydantic import BaseModel
from typing import Literal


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
