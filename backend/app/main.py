import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.api import leads, workflows, statistics, meetings
from app.database.connection import engine, Base

# Create tables automatically at start if they do not exist
# In a real environment, we'd use Alembic migrations.
try:
    print("Ensuring tables are initialized...")
    Base.metadata.create_all(bind=engine)
except Exception as e:
    print(f"Database table initialization warning: {e}")

app = FastAPI(
    title="Multi-Agent Large Action Model for Autonomous Sales",
    description="Backend API and Agentic orchestrator for the Autonomous Sales Workflow application.",
    version="1.0.0"
)

# Configure CORS for React client
# Note: allow_origins=["*"] combined with allow_credentials=True is invalid per the
# CORS spec (browsers reject credentialed requests against a wildcard origin), so we
# list explicit dev origins here. Add your deployed frontend origin(s) for production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API Routers
app.include_router(leads.router)
app.include_router(workflows.router)
app.include_router(statistics.router)
app.include_router(meetings.router)

@app.get("/")
def read_root():
    return {
        "status": "healthy",
        "app": "Multi-Agent Autonomous Sales Workflow Automation",
        "version": "1.0.0"
    }

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)