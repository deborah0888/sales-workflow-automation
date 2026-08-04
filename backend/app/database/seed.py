import datetime
import random
from faker import Faker
from sqlalchemy.orm import Session
from app.database.connection import engine, Base, SessionLocal
from app.database.models import Lead, Interaction

fake = Faker()

INDUSTRIES = ["Technology", "Healthcare", "Finance", "Education", "Manufacturing", "Retail", "Energy", "Logistics"]
LEAD_SOURCES = ["Website", "Referral", "Cold Outreach", "Webinar", "LinkedIn", "Partner"]
STATUS_OPTIONS = ["active", "inactive", "contacted", "converted", "lost"]
SENTIMENTS = ["positive", "neutral", "negative"]

def clear_and_recreate_db():
    print("Dropping existing tables...")
    Base.metadata.drop_all(bind=engine)
    print("Creating database tables...")
    Base.metadata.create_all(bind=engine)
    print("Database tables created successfully!")

def seed_database(db: Session, num_leads: int = 150):
    print(f"Seeding database with {num_leads} leads...")
    
    leads = []
    
    # Pre-generate dates
    now = datetime.datetime.utcnow()
    
    for i in range(num_leads):
        # Determine firmographic characteristics
        emp_count = random.choice([5, 12, 25, 80, 150, 300, 750, 1500])
        industry = random.choice(INDUSTRIES)
        source = random.choice(LEAD_SOURCES)
        
        # Decide lead history characteristics to create a clear ML correlation
        # Correlation: Referral sources, larger company sizes, and webinars have higher conversion.
        is_strong_fit = (emp_count >= 150 and source in ["Referral", "Webinar"]) or (emp_count >= 500)
        
        # Determine status
        if is_strong_fit:
            # 60% conversion rate for strong fit leads, otherwise active/contacted
            status = random.choices(["converted", "active", "contacted", "inactive"], weights=[60, 20, 15, 5])[0]
        else:
            # 10% conversion rate for low fit leads, mostly inactive or lost
            status = random.choices(["converted", "inactive", "lost", "contacted", "active"], weights=[10, 50, 20, 10, 10])[0]
        
        first_name = fake.first_name()
        last_name = fake.last_name()
        email = f"{first_name.lower()}.{last_name.lower()}@{fake.domain_name()}"
        
        lead = Lead(
            first_name=first_name,
            last_name=last_name,
            email=email,
            phone=fake.phone_number()[:20],
            company=fake.company(),
            industry=industry,
            employee_count=emp_count,
            lead_source=source,
            status=status,
            conversion_probability=0.0
        )
        
        db.add(lead)
        db.flush() # Populate lead.id
        leads.append((lead, is_strong_fit))
        
    print("Leads generated. Adding historical interactions...")
    
    # Add interactions for each lead
    for lead, is_strong_fit in leads:
        num_interactions = random.randint(3, 8)
        
        # Base dates in the past
        for j in range(num_interactions):
            # Interactions spaced out in the past
            days_ago = (num_interactions - j) * random.randint(15, 45)
            interaction_date = now - datetime.timedelta(days=days_ago)
            
            int_type = random.choice(["email", "call", "meeting", "web_activity"])
            direction = random.choice(["inbound", "outbound"])
            
            # Correlate sentiment with fit
            if is_strong_fit:
                sentiment = random.choices(["positive", "neutral", "negative"], weights=[70, 25, 5])[0]
            else:
                sentiment = random.choices(["positive", "neutral", "negative"], weights=[20, 50, 30])[0]
                
            summaries = {
                "positive": [
                    "Requested a live demo of the software.",
                    "Expressed high interest in pricing details.",
                    "Follow-up call went extremely well; requested proposal.",
                    "Attended the full product webinar and asked questions.",
                    "Downloaded whitepaper and technical documentation."
                ],
                "neutral": [
                    "Sent general inquiry email regarding features.",
                    "Brief phone call; requested email follow-up.",
                    "Discussed industry requirements; regular check-in.",
                    "Left voicemail on follow-up call.",
                    "Visited pricing page on website."
                ],
                "negative": [
                    "Stated they do not have budget this quarter.",
                    "Complained that pricing was too high.",
                    "Indicated they are currently using a competitor.",
                    "Cancelled scheduled meeting.",
                    "Not interested at this time."
                ]
            }
            
            summary = random.choice(summaries[sentiment])
            
            interaction = Interaction(
                lead_id=lead.id,
                type=int_type,
                direction=direction,
                interaction_date=interaction_date,
                summary=summary,
                notes=f"Detailed log for {int_type}: {summary} Notes gathered during follow-up.",
                sentiment=sentiment
            )
            db.add(interaction)
            
    db.commit()
    print("Database seeding completed successfully!")

if __name__ == "__main__":
    clear_and_recreate_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
