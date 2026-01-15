import redis
import json
import logging
from typing import Optional, Dict, Any, Union
from datetime import datetime
from urllib.parse import urlparse
import uuid
from app.core.config import settings

logger = logging.getLogger(__name__)

redis_url = settings.redis_url
parsed = urlparse(redis_url)
base_url = f"{parsed.scheme}://{parsed.netloc}"

# Redis client for job state (DB 1), shares with Celery result backend
# Celery broker uses DB 0
redis_state_client = redis.from_url(
    f"{base_url}/1",
    decode_responses=True
)


class JobStateService:
    """Service to manage job state in Redis"""
    
    @staticmethod
    def _get_key(job_id: Union[uuid.UUID, str]) -> str:
        """Create Redis key for job state"""
        job_id_str = str(job_id) if isinstance(job_id, uuid.UUID) else job_id
        return f"job:{job_id_str}:state"
    
    @staticmethod
    def set_job_state(
        job_id: Union[uuid.UUID, str],
        status: str,
        current_round: int = 0,
        total_rounds: int = 3,
        request: Optional[str] = None,
        celery_task_id: Optional[str] = None,
        **kwargs
    ) -> None:
        """Save job state to Redis"""
        key = JobStateService._get_key(job_id)
        job_id_str = str(job_id) if isinstance(job_id, uuid.UUID) else job_id
        state = {
            "job_id": job_id_str,
            "status": status,
            "current_round": current_round,
            "total_rounds": total_rounds,
            "updated_at": datetime.utcnow().isoformat(),
            **kwargs
        }
        
        if request:
            state["request"] = request
        if celery_task_id:
            state["celery_task_id"] = celery_task_id
        
        logger.info(f"Setting job state for {job_id_str}: status={status}, current_round={current_round}, current_step={kwargs.get('current_step', 'None')}")
        
        redis_state_client.hset(key, mapping=state)
        redis_state_client.expire(key, 7 * 24 * 60 * 60)
    
    @staticmethod
    def get_job_state(job_id: Union[uuid.UUID, str]) -> Optional[Dict[str, Any]]:
        """Get job state from Redis"""
        key = JobStateService._get_key(job_id)
        state = redis_state_client.hgetall(key)
        
        if not state:
            logger.debug(f"No state found in Redis for job {job_id}")
            return None
        
        if "current_round" in state:
            state["current_round"] = int(state["current_round"])
        if "total_rounds" in state:
            state["total_rounds"] = int(state["total_rounds"])
        
        for field in ["current_step", "last_action"]:
            if field in state and state[field]:
                try:
                    parsed = json.loads(state[field])
                    if isinstance(parsed, str):
                        state[field] = parsed
                except (json.JSONDecodeError, TypeError):
                    pass
        
        logger.debug(f"Retrieved job state for {job_id}: status={state.get('status')}, current_round={state.get('current_round')}, current_step={state.get('current_step')}")
        
        return state
    
    @staticmethod
    def update_job_status(job_id: Union[uuid.UUID, str], status: str) -> None:
        """Update job status"""
        key = JobStateService._get_key(job_id)
        redis_state_client.hset(key, "status", status)
        redis_state_client.hset(key, "updated_at", datetime.utcnow().isoformat())
    
    @staticmethod
    def update_current_round(job_id: Union[uuid.UUID, str], current_round: int) -> None:
        """Update current round"""
        key = JobStateService._get_key(job_id)
        redis_state_client.hset(key, "current_round", current_round)
        redis_state_client.hset(key, "updated_at", datetime.utcnow().isoformat())
    
    @staticmethod
    def set_completed(job_id: Union[uuid.UUID, str], completed_at: Optional[datetime] = None) -> None:
        """Mark job as completed"""
        key = JobStateService._get_key(job_id)
        redis_state_client.hset(key, "status", "COMPLETED")
        if completed_at:
            redis_state_client.hset(key, "completed_at", completed_at.isoformat())
        redis_state_client.hset(key, "updated_at", datetime.utcnow().isoformat())
    
    @staticmethod
    def delete_job_state(job_id: Union[uuid.UUID, str]) -> None:
        """Delete job state from Redis"""
        key = JobStateService._get_key(job_id)
        redis_state_client.delete(key)
    
    @staticmethod
    def set_progress(job_id: Union[uuid.UUID, str], progress_info: Dict[str, Any]) -> None:
        """Save job progress information"""
        key = JobStateService._get_key(job_id)
        job_id_str = str(job_id) if isinstance(job_id, uuid.UUID) else job_id
        logger.info(f"Setting progress for job {job_id_str}: {progress_info}")
        
        for k, v in progress_info.items():
            if isinstance(v, (dict, list)):
                redis_state_client.hset(key, k, json.dumps(v))
            else:
                redis_state_client.hset(key, k, str(v))
        redis_state_client.hset(key, "updated_at", datetime.utcnow().isoformat())

