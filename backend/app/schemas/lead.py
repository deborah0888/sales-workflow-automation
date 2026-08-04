from pydantic import BaseModel, field_validator
import re
from typing import Optional, List
from datetime import datetime
from uuid import UUID

class InteractionResponse(BaseModel):
    id: UUID
    lead_id: UUID
    type: str
    direction: Optional[str]
    interaction_date: datetime
    summary: Optional[str]
    notes: Optional[str]
    sentiment: Optional[str]

    class Config:
        from_attributes = True

class LeadBase(BaseModel):
    first_name: str
    last_name: str
    email: str

    phone: Optional[str] = None
    company: Optional[str] = None
    industry: Optional[str] = None
    employee_count: Optional[int] = None
    lead_source: Optional[str] = None
    status: str = "inactive"

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        if not re.match(r"[^@]+@[^@]+\.[^@]+", v):
            raise ValueError("Invalid email format")
        return v


class LeadResponse(LeadBase):
    id: UUID
    conversion_probability: float
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class LeadDetailResponse(LeadResponse):
    interactions: List[InteractionResponse] = []

    class Config:
        from_attributes = True
