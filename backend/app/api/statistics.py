from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database.connection import get_db
from app.database.models import Lead, Email, Task, Meeting

router = APIRouter(prefix="/api/statistics", tags=["Statistics"])

@router.get("")
def get_dashboard_statistics(db: Session = Depends(get_db)):
    """
    Retrieve analytical dashboard metrics mapping CRM states and Outreach metrics.
    """
    # 1. Lead status breakdown
    status_counts = db.query(Lead.status, func.count(Lead.id)).group_by(Lead.status).all()
    status_map = {status: count for status, count in status_counts}
    
    # 2. Key Action counts
    total_emails = db.query(func.count(Email.id)).scalar() or 0
    sent_emails = db.query(func.count(Email.id)).filter(Email.status == "sent").scalar() or 0
    failed_emails = db.query(func.count(Email.id)).filter(Email.status == "failed").scalar() or 0
    
    total_tasks = db.query(func.count(Task.id)).scalar() or 0
    pending_tasks = db.query(func.count(Task.id)).filter(Task.status == "pending").scalar() or 0
    
    total_meetings = db.query(func.count(Meeting.id)).scalar() or 0
    
    # 3. Model Scoring stats
    avg_score = db.query(func.avg(Lead.conversion_probability)).scalar() or 0.0
    
    # 4. Industry breakdown
    industry_breakdown = db.query(Lead.industry, func.count(Lead.id)).group_by(Lead.industry).order_by(func.count(Lead.id).desc()).limit(5).all()
    industry_map = [{"name": ind, "count": cnt} for ind, cnt in industry_breakdown]

    return {
        "leads": {
            "total": db.query(func.count(Lead.id)).scalar() or 0,
            "status_breakdown": {
                "active": status_map.get("active", 0),
                "inactive": status_map.get("inactive", 0),
                "contacted": status_map.get("contacted", 0),
                "converted": status_map.get("converted", 0),
                "lost": status_map.get("lost", 0)
            },
            "average_conversion_probability": float(avg_score)
        },
        "actions": {
            "emails": {
                "total": total_emails,
                "sent": sent_emails,
                "failed": failed_emails
            },
            "tasks": {
                "total": total_tasks,
                "pending": pending_tasks
            },
            "meetings": {
                "total": total_meetings
            }
        },
        "industry_distribution": industry_map
    }

