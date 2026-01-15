from sqlalchemy import Column, String, Integer, Float, ForeignKey, DateTime, Boolean, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime
from app.core.database import Base


class Molecule(Base):
    __tablename__ = "molecules"
    
    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(UUID(as_uuid=True), ForeignKey("jobs.id"), nullable=False)
    smiles = Column(String, nullable=False, index=True)
    round_number = Column(Integer, nullable=False)
    
    # Core descriptors
    molecular_weight = Column(Float, nullable=True)
    logp = Column(Float, nullable=True)
    hbd = Column(Integer, nullable=True)
    hba = Column(Integer, nullable=True)
    tpsa = Column(Float, nullable=True)
    rotatable_bonds = Column(Integer, nullable=True)
    qed = Column(Float, nullable=True)
    
    # Filtering
    lipinski_violations = Column(Integer, default=0, nullable=False)
    passes_filter = Column(Boolean, default=False, nullable=False)
    
    # Ranking
    score = Column(Float, nullable=True, index=True)
    is_valid = Column(Boolean, default=True, nullable=False)
    is_unique = Column(Boolean, default=True, nullable=False)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    job = relationship("Job", back_populates="molecules")
    
    # Ensure uniqueness: same SMILES in same job should be unique
    __table_args__ = (
        UniqueConstraint('job_id', 'smiles', name='unique_smiles_per_job'),
    )

