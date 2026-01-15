from app.worker.celery_app import celery_app
from typing import Any, Optional, Dict, List

def submit_task(
    task_name: str,
    args: Optional[List[Any]] = None,
    kwargs: Optional[Dict[str, Any]] = None,
    **options
) -> str:
    """Submit task to queue by name and return task ID"""
    task = celery_app.send_task(
        task_name,
        args=args or [],
        kwargs=kwargs or {},
        **options
    )
    return task.id

