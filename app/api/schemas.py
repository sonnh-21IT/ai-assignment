from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime
import uuid
from app.models.job import JobStatus


class PipelineRequest(BaseModel):
    request: str = Field(..., description="User request (e.g., 'Design molecules for cancer treatment')")
    total_rounds: int = Field(default=3, ge=1, le=10, description="Number of rounds to execute")


class PipelineResponse(BaseModel):
    job_id: str
    status: str
    message: str


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    current_round: int
    total_rounds: int
    created_at: datetime
    started_at: Optional[datetime] = None
    updated_at: datetime
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    celery_task_id: Optional[str] = None
    current_step: Optional[str] = None
    last_action: Optional[str] = None


class MoleculeResponse(BaseModel):
    id: int
    smiles: str
    round_number: int
    molecular_weight: Optional[float] = None
    logp: Optional[float] = None
    hbd: Optional[int] = None
    hba: Optional[int] = None
    tpsa: Optional[float] = None
    rotatable_bonds: Optional[int] = None
    qed: Optional[float] = None
    lipinski_violations: int = 0
    passes_filter: bool = False
    score: Optional[float] = None
    is_valid: bool
    is_unique: bool


class TraceResponse(BaseModel):
    id: int
    agent_name: str
    round_number: int
    action: str
    input_data: Optional[dict] = None
    output_data: Optional[dict] = None
    status: str
    error_message: Optional[str] = None
    created_at: datetime


class PipelineResultsResponse(BaseModel):
    job_id: str
    status: str
    total_molecules: int
    valid_molecules: int
    top_molecules: List[MoleculeResponse]
    traces: List[TraceResponse]

