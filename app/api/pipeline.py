from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
import uuid
from app.core.database import get_db
from app.core.redis_client import JobStateService
from app.models.job import Job, JobStatus
from app.models.molecule import Molecule
from app.models.trace import Trace
from app.api.schemas import (
    PipelineRequest,
    PipelineResponse,
    JobStatusResponse,
    PipelineResultsResponse,
    MoleculeResponse,
    TraceResponse
)
from app.core.task_queue import submit_task
from app.core.config import settings
from app.engine.ranker import RankerAgent

router = APIRouter(prefix="/v1/pipeline", tags=["pipeline"])


@router.post("/run", response_model=PipelineResponse)
async def run_pipeline(
    request: PipelineRequest,
    db: Session = Depends(get_db)
):
    """Start pipeline to design and screen molecules"""
    # Create new job (only save persistent data, do not save status)
    job = Job(
        request=request.request,
        total_rounds=request.total_rounds
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    
    # Send task to Celery queue using task name and payload
    task_id = submit_task(
        task_name="app.worker.tasks.run_pipeline_task",
        args=[str(job.id), request.request, request.total_rounds]
    )
    
    # Save Celery task ID to job
    job.celery_task_id = task_id
    db.commit()
    
    # Save initial state to Redis (real-time status)
    JobStateService.set_job_state(
        job_id=job.id,
        status="PENDING",
        current_round=0,
        total_rounds=request.total_rounds,
        request=request.request,
        celery_task_id=task_id,
        created_at=job.created_at.isoformat() if job.created_at else None
    )
    
    return PipelineResponse(
        job_id=str(job.id),
        status="PENDING",  # Read from Redis
        message=f"Pipeline started. Job ID: {job.id}"
    )


@router.get("/status/{job_id}", response_model=JobStatusResponse)
async def get_job_status(
    job_id: str,
    db: Session = Depends(get_db)
):
    """Get job status (prefer Redis, fallback to DB)"""
    # Convert string to UUID
    try:
        job_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid job ID format: {job_id}")
    
    # Prefer reading from Redis (faster)
    redis_state = JobStateService.get_job_state(job_uuid)
    
    if redis_state:
        # Parse datetime from string
        created_at = datetime.fromisoformat(redis_state.get("created_at")) if redis_state.get("created_at") else None
        updated_at = datetime.fromisoformat(redis_state.get("updated_at")) if redis_state.get("updated_at") else None
        completed_at = datetime.fromisoformat(redis_state.get("completed_at")) if redis_state.get("completed_at") else None
        
        current_step = redis_state.get("current_step")
        last_action = redis_state.get("last_action")
        
        # Log for debugging
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"Job {job_id} status check - Redis state: status={redis_state.get('status')}, current_round={redis_state.get('current_round')}, current_step={current_step}, last_action={last_action}")
        
        return JobStatusResponse(
            job_id=job_id,
            status=redis_state.get("status", "UNKNOWN"),
            current_round=redis_state.get("current_round", 0),
            total_rounds=redis_state.get("total_rounds", 3),
            created_at=created_at or datetime.utcnow(),
            started_at=datetime.fromisoformat(redis_state.get("started_at")) if redis_state.get("started_at") else None,
            updated_at=updated_at or datetime.utcnow(),
            completed_at=completed_at,
            error_message=redis_state.get("error_message"),
            celery_task_id=redis_state.get("celery_task_id"),
            current_step=current_step,
            last_action=last_action
        )
    
    # Fallback to DB if not in Redis (job may have completed and Redis expired)
    job = db.query(Job).filter(Job.id == job_uuid).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    
    # If job already completed/failed, get status from DB
    if job.final_status:
        status = job.final_status.value
        current_round = job.total_rounds  # If completed, all rounds have been executed
    else:
        # Job is running but not in Redis (possibly Redis restart)
        # Recreate state in Redis with RUNNING status
        status = "RUNNING"
        current_round = 0  # Don't know exactly, set default
        JobStateService.set_job_state(
            job_id=job.id,
            status=status,
            current_round=current_round,
            total_rounds=job.total_rounds,
            request=job.request,
            celery_task_id=job.celery_task_id,
            created_at=job.created_at.isoformat() if job.created_at else None,
            started_at=job.started_at.isoformat() if job.started_at else None
        )
    
    return JobStatusResponse(
        job_id=str(job.id),
        status=status,
        current_round=current_round,
        total_rounds=job.total_rounds,
        created_at=job.created_at,
        started_at=job.started_at,
        updated_at=job.updated_at,
        completed_at=job.completed_at,
        error_message=job.error_message,
        celery_task_id=job.celery_task_id
    )


@router.get("/results/{job_id}", response_model=PipelineResultsResponse)
async def get_pipeline_results(
    job_id: str,
    db: Session = Depends(get_db)
):
    """Get pipeline results including top molecules and traces"""
    # Convert string to UUID
    try:
        job_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid job ID format: {job_id}")
    
    job = db.query(Job).filter(Job.id == job_uuid).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    
    # Get status from Redis (real-time) or from DB (final status)
    redis_state = JobStateService.get_job_state(job_uuid)
    if redis_state:
        status = redis_state.get("status", "UNKNOWN")
    elif job.final_status:
        status = job.final_status.value
    else:
        status = "UNKNOWN"
    
    # Get all molecules
    all_molecules = db.query(Molecule).filter(Molecule.job_id == job_uuid).all()
    valid_molecules = [m for m in all_molecules if m.is_valid]
    
    # Get top_k candidates using RankerAgent (only molecules that passed filter)
    ranker = RankerAgent(db)
    top_molecules = ranker.get_top_k_candidates(job_uuid, top_k=settings.top_k_export)
    
    # Get all traces
    traces = db.query(Trace).filter(Trace.job_id == job_uuid).order_by(Trace.created_at).all()
    
    return PipelineResultsResponse(
        job_id=str(job.id),
        status=status,
        total_molecules=len(all_molecules),
        valid_molecules=len(valid_molecules),
        top_molecules=[MoleculeResponse(
            id=m.id,
            smiles=m.smiles,
            round_number=m.round_number,
            molecular_weight=m.molecular_weight,
            logp=m.logp,
            hbd=m.hbd,
            hba=m.hba,
            tpsa=m.tpsa,
            rotatable_bonds=m.rotatable_bonds,
            qed=m.qed,
            lipinski_violations=m.lipinski_violations,
            passes_filter=m.passes_filter,
            score=m.score,
            is_valid=m.is_valid,
            is_unique=m.is_unique
        ) for m in top_molecules],
        traces=[TraceResponse(
            id=t.id,
            agent_name=t.agent_name,
            round_number=t.round_number,
            action=t.action,
            input_data=t.input_data,
            output_data=t.output_data,
            status=t.status,
            error_message=t.error_message,
            created_at=t.created_at
        ) for t in traces]
    )


@router.get("/trace/{job_id}", response_model=List[TraceResponse])
async def get_job_trace(
    job_id: str,
    db: Session = Depends(get_db)
):
    """Retrieve structured trace of agent/tool activity"""
    try:
        job_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid job ID format: {job_id}")
    
    job = db.query(Job).filter(Job.id == job_uuid).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    
    # Get all traces ordered by creation time
    traces = db.query(Trace).filter(Trace.job_id == job_uuid).order_by(Trace.created_at).all()
    
    return [
        TraceResponse(
            id=t.id,
            agent_name=t.agent_name,
            round_number=t.round_number,
            action=t.action,
            input_data=t.input_data,
            output_data=t.output_data,
            status=t.status,
            error_message=t.error_message,
            created_at=t.created_at
        )
        for t in traces
    ]

