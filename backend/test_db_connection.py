import sys
import os

# Add parent directory to path to allow absolute imports
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.database.connection import SessionLocal, engine
from app.database.models import Lead

def test_connection():
    print("Testing PostgreSQL database connection...")
    try:
        db = SessionLocal()
        # Query lead count
        count = db.query(Lead).count()
        print(f"Connection successful! Found {count} leads in the database.")
        db.close()
    except Exception as e:
        print(f"Error connecting to database: {e}")
        print("\nPlease check that:")
        print("1. Your PostgreSQL server is running.")
        print("2. A database named 'sales_automation' has been created.")
        print("3. Your environment variables (.env file) match your DB credentials.")
        sys.exit(1)

if __name__ == "__main__":
    test_connection()
