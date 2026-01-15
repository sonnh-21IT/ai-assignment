from celery import Task
from sqlalchemy.orm import Session
from datetime import datetime
from typing import Union
import uuid
import logging
from app.worker.celery_app import celery_app
from app.core.database import SessionLocal
from app.core.redis_client import JobStateService
from app.core.config import settings
from app.engine.planner import PlannerAgent
from app.engine.generator import GeneratorAgent
from app.engine.ranker import RankerAgent
from app.models.job import Job, JobStatus
from app.models.molecule import Molecule

logger = logging.getLogger(__name__)


def get_db_session() -> Session:
    """Create database session"""
    db = SessionLocal()
    try:
        return db
    except Exception:
        db.close()
        raise


@celery_app.task(bind=True, name="app.worker.tasks.run_pipeline_task")
def run_pipeline_task(self: Task, job_id: Union[uuid.UUID, str], request: str, total_rounds: int):
    """Main task to run pipeline"""
    db = get_db_session()
    try:
        # Initialize agents
        planner = PlannerAgent(db)
        generator = GeneratorAgent(db)
        ranker = RankerAgent(db)
        
        # Create plan
        logger.info(f"Task: Starting pipeline for job {job_id}")
        planner.create_plan(
            job_id, 
            request, 
            total_rounds,
            candidates_per_round=settings.candidates_per_round
        )
        
        # Run rounds
        rounds_completed = 0
        while planner.should_continue(job_id):
            current_round = planner.advance_round(job_id)
            rounds_completed += 1
            logger.info(f"Task: Processing round {current_round} for job {job_id} (round {rounds_completed}/{total_rounds})")
            
            # Get top_k candidates from previous round as seed SMILES
            seed_smiles = []
            if current_round > 1:
                top_prev = ranker.get_top_k_candidates(job_id, top_k=5)
                seed_smiles = [m.smiles for m in top_prev]
                logger.info(f"Task: Found {len(seed_smiles)} seed molecules from previous round for round {current_round}")
            
            # Generator: Generate molecules from seed SMILES
            logger.info(f"Task: Generating molecules for round {current_round}")
            generator.generate_molecules(
                job_id=job_id,
                request=request,
                round_number=current_round,
                seed_smiles=seed_smiles if seed_smiles else None,
                candidates_per_round=settings.candidates_per_round
            )
            
            # Ranker: Screening + Ranking
            logger.info(f"Task: Screening and ranking molecules for round {current_round}")
            ranker.rank_molecules(job_id, current_round)
            
            # Check if we've completed all rounds
            redis_state = JobStateService.get_job_state(job_id)
            if redis_state:
                current_round_check = redis_state.get("current_round", 0)
                total_rounds_check = redis_state.get("total_rounds", total_rounds)
                logger.info(f"Task: After round {current_round}, current_round={current_round_check}, total_rounds={total_rounds_check}, should_continue={planner.should_continue(job_id)}")
        
        # Complete job
        logger.info(f"Task: All rounds completed. Completing job {job_id}")
        try:
            planner.complete_job(job_id)
            logger.info(f"Task: Job {job_id} completed successfully")
        except Exception as e:
            logger.error(f"Task: Error completing job {job_id}: {e}", exc_info=True)
            # Re-raise to be caught by outer exception handler
            raise
        
    except Exception as e:
        # Sync final state to DB on failure
        job = db.query(Job).filter(Job.id == job_id).first()
        if job:
            failed_at = datetime.utcnow()
            job.final_status = JobStatus.FAILED
            job.completed_at = failed_at  # Record failure time
            job.error_message = str(e)
            job.error_details = {
                "exception_type": type(e).__name__,
                "exception_message": str(e),
                "traceback": None  # Can add traceback if needed
            }
            db.commit()
        
        # Update Redis with error information (real-time)
        JobStateService.set_progress(
            job_id,
            {
                "status": "FAILED",
                "error_message": str(e),
                "error_details": {
                    "exception_type": type(e).__name__,
                    "exception_message": str(e)
                }
            }
        )
        raise
    finally:
        db.close()

