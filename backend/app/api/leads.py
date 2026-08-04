from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from uuid import UUID
from app.database.connection import get_db
from app.database.models import Lead
from app.schemas.lead import LeadResponse, LeadDetailResponse

router = APIRouter(prefix="/api/leads", tags=["Leads"])

@router.get("", response_model=List[LeadResponse])
def get_leads(
    status: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db)
):
    """
    Retrieve leads from CRM database with optional status filters and pagination.
    """
    query = db.query(Lead)
    if status:
        query = query.filter(Lead.status == status)
    
    # Order by conversion probability descending, then creation date
    return query.order_by(Lead.conversion_probability.desc(), Lead.created_at.desc()).offset(offset).limit(limit).all()

@router.get("/{id}", response_model=LeadDetailResponse)
def get_lead_details(id: UUID, db: Session = Depends(get_db)):
    """
    Retrieve detailed parameters and full communication history for a specific lead.
    """
    lead = db.query(Lead).filter(Lead.id == id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return lead
