import sys
import os

# Add parent directory to path to allow absolute imports
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.database.connection import SessionLocal
from app.database.models import Lead
from app.services.ml_pipeline import train_lead_scorer, score_target_leads

def test_ml_pipeline():
    print("Initializing test for Machine Learning pipeline...")
    db = SessionLocal()
    
    try:
        # Check if database has data
        lead_count = db.query(Lead).count()
        if lead_count == 0:
            print("Error: The database has no lead data. Please run 'app/database/seed.py' first.")
            sys.exit(1)
            
        print(f"Database verified. Found {lead_count} total leads.")
        
        # 1. Train the model
        print("\n--- Training Model ---")
        metrics = train_lead_scorer(db)
        print("Training Result:")
        print(metrics)
        
        if metrics["status"] == "error":
            print(f"Training failed: {metrics['message']}")
            sys.exit(1)
            
        # 2. Extract inactive leads
        print("\n--- Retrieving Target Leads to Score ---")
        inactive_leads = db.query(Lead).filter(Lead.status == "inactive").limit(5).all()
        if not inactive_leads:
            print("No inactive leads found in DB. Selecting first 5 leads instead.")
            inactive_leads = db.query(Lead).limit(5).all()
            
        target_ids = [lead.id for lead in inactive_leads]
        print(f"Selected {len(target_ids)} target leads for scoring.")
        
        # 3. Predict conversion probabilities
        print("\n--- Running Model Inference & Ranking ---")
        scored_results = score_target_leads(db, target_ids)
        
        print("\nScoring and Ranking Results:")
        for res in scored_results:
            print(f"Rank {res['rank']}: {res['first_name']} {res['last_name']} ({res['company']})")
            print(f"  Probability: {res['conversion_probability']:.4f}")
            print(f"  Features: {res['features']}")
            print("-" * 50)
            
        print("\nML Pipeline successfully verified!")
        
    except Exception as e:
        print(f"Error during ML pipeline verification: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        db.close()

if __name__ == "__main__":
    test_ml_pipeline()
