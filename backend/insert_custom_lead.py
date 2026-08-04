import uuid
import datetime
from app.database.connection import SessionLocal
from app.database.models import Lead, Interaction

db = SessionLocal()
try:
    # Delete if already exists to prevent duplicate key constraint
    existing = db.query(Lead).filter(Lead.email == "ushasri.m0526@gmail.com").first()
    if existing:
        db.delete(existing)
        db.commit()

    lead_id = str(uuid.uuid4())
    lead = Lead(
        id=lead_id,
        first_name="Ushasri",
        last_name="M",
        email="ushasri.m0526@gmail.com",
        phone="+91-9876543210",
        company="Gemini Antigravity Lab",
        industry="Technology",
        employee_count=100,
        lead_source="Website",
        status="inactive",
        conversion_probability=0.99,  # High probability to guarantee it ranks #1 in the top 5 prioritizations!
        created_at=datetime.datetime.utcnow(),
        updated_at=datetime.datetime.utcnow()
    )
    db.add(lead)
    
    # Add a positive historical interaction to give the Strategist Agent rich data to read
    interaction = Interaction(
        id=str(uuid.uuid4()),
        lead_id=lead_id,
        type="web_activity",
        direction="inbound",
        interaction_date=datetime.datetime.utcnow() - datetime.timedelta(days=15),
        summary="Downloaded whitepaper on Multi-Agent CRM systems.",
        notes="Lead showed deep interest in scaling sales pipelines using automated LLM strategy planners.",
        sentiment="positive"
    )
    db.add(interaction)
    
    db.commit()
    print("Successfully inserted lead: Ushasri M (ushasri.m0526@gmail.com) into CRM database!")
except Exception as e:
    db.rollback()
    print(f"Error: {e}")
finally:
    db.close()
