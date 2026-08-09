import datetime
import uuid
from sqlalchemy import Column, String, Integer, Float, DateTime, ForeignKey, Text, CheckConstraint, JSON
from sqlalchemy.types import TypeDecorator, CHAR
from sqlalchemy.orm import relationship
from app.database.connection import Base

class GUID(TypeDecorator):
    """Platform-independent GUID type.
    Uses CHAR(36), storing UUIDs as strings.
    """
    impl = CHAR(36)
    cache_ok = True

    def __init__(self, as_uuid=False):
        super().__init__()

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return str(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        # Convert string back to UUID object
        try:
            return uuid.UUID(value)
        except ValueError:
            return value

# Map UUID to GUID for SQLite/PostgreSQL compatibility
UUID = GUID

class Lead(Base):
    __tablename__ = "leads"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    phone = Column(String(50))
    company = Column(String(150))
    industry = Column(String(100))
    employee_count = Column(Integer)
    lead_source = Column(String(100))
    status = Column(String(50), default="inactive")
    conversion_probability = Column(Float, default=0.0)
    created_at = Column(DateTime(timezone=True), default=datetime.datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    interactions = relationship("Interaction", back_populates="lead", cascade="all, delete-orphan")
    tasks = relationship("Task", back_populates="lead", cascade="all, delete-orphan")
    emails = relationship("Email", back_populates="lead", cascade="all, delete-orphan")
    meetings = relationship("Meeting", back_populates="lead", cascade="all, delete-orphan")


class Interaction(Base):
    __tablename__ = "interactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lead_id = Column(UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False)
    type = Column(String(50), nullable=False)  # email, call, meeting, web_activity
    direction = Column(String(20))              # inbound, outbound
    interaction_date = Column(DateTime(timezone=True), default=datetime.datetime.utcnow)
    summary = Column(Text)
    notes = Column(Text)
    sentiment = Column(String(50))              # positive, neutral, negative

    # Relationships
    lead = relationship("Lead", back_populates="interactions")


class Workflow(Base):
    __tablename__ = "workflows"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    goal = Column(Text, nullable=False)
    status = Column(String(50), default="pending")  # pending, running, completed, failed, partial_success
    shared_state = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=datetime.datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    steps = relationship("WorkflowStep", back_populates="workflow", cascade="all, delete-orphan")
    tasks = relationship("Task", back_populates="workflow")
    emails = relationship("Email", back_populates="workflow")
    meetings = relationship("Meeting", back_populates="workflow")


class WorkflowStep(Base):
    __tablename__ = "workflow_steps"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workflow_id = Column(UUID(as_uuid=True), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False)
    agent_name = Column(String(100), nullable=False)
    status = Column(String(50), default="pending")  # pending, running, completed, failed
    input_data = Column(JSON, default=dict)
    output_data = Column(JSON, default=dict)
    logs = Column(Text)
    retry_count = Column(Integer, default=0)
    execution_time_seconds = Column(Float)
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))

    # Relationships
    workflow = relationship("Workflow", back_populates="steps")


class Task(Base):
    __tablename__ = "tasks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lead_id = Column(UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False)
    workflow_id = Column(UUID(as_uuid=True), ForeignKey("workflows.id", ondelete="SET NULL"))
    title = Column(String(255), nullable=False)
    description = Column(Text)
    due_date = Column(DateTime(timezone=True))
    priority = Column(String(20), default="medium")  # low, medium, high
    status = Column(String(50), default="pending")  # pending, completed
    created_at = Column(DateTime(timezone=True), default=datetime.datetime.utcnow)

    # Relationships
    lead = relationship("Lead", back_populates="tasks")
    workflow = relationship("Workflow", back_populates="tasks")


class Email(Base):
    __tablename__ = "emails"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lead_id = Column(UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False)
    workflow_id = Column(UUID(as_uuid=True), ForeignKey("workflows.id", ondelete="SET NULL"))
    recipient_email = Column(String(255), nullable=False)
    subject = Column(String(255), nullable=False)
    body = Column(Text, nullable=False)
    sent_at = Column(DateTime(timezone=True))
    status = Column(String(50), default="draft")  # draft, sending, sent, failed
    error_message = Column(Text)
    created_at = Column(DateTime(timezone=True), default=datetime.datetime.utcnow)

    # Relationships
    lead = relationship("Lead", back_populates="emails")
    workflow = relationship("Workflow", back_populates="emails")


class Meeting(Base):
    __tablename__ = "meetings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lead_id = Column(UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False)
    workflow_id = Column(UUID(as_uuid=True), ForeignKey("workflows.id", ondelete="SET NULL"))
    title = Column(String(255), nullable=False)
    start_time = Column(DateTime(timezone=True), nullable=False)
    end_time = Column(DateTime(timezone=True), nullable=False)
    timezone = Column(String(100), default="UTC")  # IANA tz, e.g. "America/Los_Angeles"
    meeting_link = Column(String(255))
    # scheduled, cancelled, completed (legacy/original values) +
    # pending_approval, rejected, failed (Phase 3 human-approval flow).
    # "scheduled" is reused as the terminal "approved + .ics created" state.
    status = Column(String(50), default="scheduled")
    created_at = Column(DateTime(timezone=True), default=datetime.datetime.utcnow)

    # --- Phase 3: Human-in-the-loop approval fields ---
    approval_reason = Column(Text)  # why the Strategist proposed this slot, shown in approval UI
    approved_at = Column(DateTime(timezone=True))
    rejected_at = Column(DateTime(timezone=True))
    ics_file = Column(String(500))       # path to generated .ics, set only after approval
    download_name = Column(String(255))
    calendar_error = Column(Text)        # set if create_calendar_invite() fails after approval
    calendar_retry_count = Column(Integer, default=0)

    # Relationships
    lead = relationship("Lead", back_populates="meetings")
    workflow = relationship("Workflow", back_populates="meetings")
