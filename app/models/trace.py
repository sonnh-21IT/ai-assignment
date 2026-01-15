from sqlalchemy import Column, String, Integer, ForeignKey, DateTime, Text, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime
from app.core.database import Base


class Trace(Base):
    __tablename__ = "traces"
    
    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(UUID(as_uuid=True), ForeignKey("jobs.id"), nullable=False)
    agent_name = Column(String, nullable=False, comment="Name of the agent: planner, generator, or ranker")
    round_number = Column(Integer, nullable=False)
    action = Column(String, nullable=False, comment="Action performed by the agent")
    input_data = Column(JSON, nullable=True, comment="Input data for the action")
    output_data = Column(JSON, nullable=True, comment="Output data from the action")
    status = Column(String, nullable=False, default="SUCCESS", comment="SUCCESS, ERROR, etc.")
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    job = relationship("Job", back_populates="traces")

