from sqlalchemy import Column, String, Integer, DateTime, Enum as SQLEnum, Text, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime
import enum
import uuid
from typing import Optional
from app.core.database import Base


class JobStatus(str, enum.Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class Job(Base):
    """
    Job model - stores only persistent data, does not store real-time status.
    Real-time status (status, current_round) is stored in Redis.
    """
    __tablename__ = "jobs"
    
    # Core identity (immutable)
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    request = Column(String, nullable=False, comment="User request in natural language")
    total_rounds = Column(Integer, default=3, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    started_at = Column(DateTime, nullable=True, comment="Timestamp when pipeline execution started")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True, index=True, comment="Timestamp when job completed or failed. Only set when job is finished")
    
    # Final state (only set when job completed/failed)
    final_status = Column(SQLEnum(JobStatus), nullable=True, index=True, comment="Final status: COMPLETED or FAILED. NULL if job is still running")
    error_message = Column(Text, nullable=True, comment="Error message if job failed")
    error_details = Column(JSON, nullable=True, comment="Error details in JSON format (stack trace, etc.)")
    
    # Celery task tracking
    celery_task_id = Column(String, nullable=True, index=True, comment="Celery task ID for tracking")
    
    # Metadata for extensibility
    job_metadata = Column(JSON, nullable=True, comment="Additional configuration or metadata")
    
    # Relationships
    molecules = relationship("Molecule", back_populates="job", cascade="all, delete-orphan")
    traces = relationship("Trace", back_populates="job", cascade="all, delete-orphan")

