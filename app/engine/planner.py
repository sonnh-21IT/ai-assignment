from typing import Dict, Any, Union, Optional
from sqlalchemy.orm import Session
import uuid
import logging
from app.models.job import Job, JobStatus
from app.models.trace import Trace
from app.core.redis_client import JobStateService
from datetime import datetime

logger = logging.getLogger(__name__)


class PlannerAgent:
    """Planner Agent with deterministic logic to orchestrate workflow"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def create_plan(
        self, 
        job_id: Union[uuid.UUID, str], 
        request: str, 
        total_rounds: int = 3,
        candidates_per_round: int = 10,
        constraints: Optional[Dict[str, Any]] = None,
        diversity_goals: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Create execution plan with rounds, candidates, constraints, diversity goals"""
        try:
            job = self.db.query(Job).filter(Job.id == job_id).first()
            if not job:
                raise ValueError(f"Job {job_id} not found")
            
            # Store plan configuration in job_metadata
            plan_config = {
                "total_rounds": total_rounds,
                "candidates_per_round": candidates_per_round,
                "constraints": constraints or {},
                "diversity_goals": diversity_goals or {}
            }
            job.job_metadata = plan_config
            job.total_rounds = total_rounds
            job.started_at = datetime.utcnow()
            self.db.commit()
            
            # Save to Redis
            JobStateService.set_job_state(
                job_id=job_id,
                status="RUNNING",
                current_round=0,
                total_rounds=total_rounds,
                request=request,
                candidates_per_round=candidates_per_round,
                created_at=job.created_at.isoformat() if job.created_at else None,
                started_at=job.started_at.isoformat() if job.started_at else None,
                current_step="Initializing pipeline"
            )
            logger.info(f"Planner: Created plan for job {job_id}, total_rounds={total_rounds}, candidates_per_round={candidates_per_round}")
            
            # Create trace
            trace = Trace(
                job_id=job_id,
                agent_name="planner",
                round_number=0,
                action="create_plan",
                input_data={
                    "request": request,
                    "total_rounds": total_rounds,
                    "candidates_per_round": candidates_per_round,
                    "constraints": constraints,
                    "diversity_goals": diversity_goals
                },
                output_data={"plan": plan_config},
                status="SUCCESS"
            )
            self.db.add(trace)
            self.db.commit()
            
            return plan_config
        except Exception as e:
            # Log error
            trace = Trace(
                job_id=job_id,
                agent_name="planner",
                round_number=0,
                action="create_plan",
                input_data={"request": request},
                output_data=None,
                status="ERROR",
                error_message=str(e)
            )
            self.db.add(trace)
            self.db.commit()
            raise
    
    def should_continue(self, job_id: Union[uuid.UUID, str]) -> bool:
        """Check if should continue to next round"""
        # Check Redis first (faster)
        redis_state = JobStateService.get_job_state(job_id)
        if redis_state:
            return redis_state.get("current_round", 0) < redis_state.get("total_rounds", 3)
        
        # Fallback to DB - check final_status
        job = self.db.query(Job).filter(Job.id == job_id).first()
        if not job:
            return False
        
        # If job already completed/failed, don't continue
        if job.final_status:
            return False
        
        # If no final_status, might be running (but don't know current_round)
        # Get from Redis or assume at first round
        return True
    
    def advance_round(self, job_id: Union[uuid.UUID, str]) -> int:
        """Advance to next round"""
        # Get current_round from Redis
        redis_state = JobStateService.get_job_state(job_id)
        if redis_state:
            current_round = redis_state.get("current_round", 0)
        else:
            current_round = 0
        
        # Increment round and update Redis (do not update DB)
        new_round = current_round + 1
        JobStateService.update_current_round(job_id, new_round)
        JobStateService.set_progress(
            job_id,
            {"current_step": f"Starting round {new_round}"}
        )
        logger.info(f"Planner: Advanced to round {new_round} for job {job_id}")
        
        return new_round
    
    def complete_job(self, job_id: Union[uuid.UUID, str]):
        """Mark job as completed and sync final state to DB"""
        job = self.db.query(Job).filter(Job.id == job_id).first()
        if not job:
            raise ValueError(f"Job {job_id} not found")
        
        # Get current_round from Redis for logging
        redis_state = JobStateService.get_job_state(job_id)
        current_round = redis_state.get("current_round", job.total_rounds) if redis_state else job.total_rounds
        logger.info(f"Planner: Completing job {job_id}, current_round={current_round}, total_rounds={job.total_rounds}")
        
        # Sync final state to DB (persistent)
        completed_at = datetime.utcnow()
        job.final_status = JobStatus.COMPLETED
        job.completed_at = completed_at
        self.db.commit()
        logger.info(f"Planner: Job {job_id} marked as COMPLETED in DB")
        
        # Update Redis (real-time)
        JobStateService.set_completed(job_id, completed_at)
        JobStateService.set_progress(
            job_id,
            {"current_step": "Pipeline completed successfully"}
        )
        logger.info(f"Planner: Job {job_id} status updated in Redis")
        
        # Create trace
        # Use total_rounds as round_number to indicate this is a post-completion action
        try:
            # Ensure job_id is string for JSON serialization
            job_id_str = str(job_id) if not isinstance(job_id, str) else job_id
            trace = Trace(
                job_id=job_id,
                agent_name="planner",
                round_number=job.total_rounds,  # Use total_rounds to indicate completion after all rounds
                action="complete_job",
                input_data={"job_id": job_id_str, "completed_rounds": current_round},
                output_data={"status": "COMPLETED", "total_rounds": job.total_rounds, "rounds_completed": current_round},
                status="SUCCESS"
            )
            self.db.add(trace)
            self.db.commit()
            logger.info(f"Planner: Created complete_job trace for job {job_id_str}")
        except Exception as e:
            logger.error(f"Planner: Failed to create complete_job trace for job {job_id}: {e}", exc_info=True)
            # Rollback to clear the failed transaction
            self.db.rollback()
            # Don't raise - job is already marked as completed, trace is optional

