import uuid

from app.core.database import SessionLocal
from app.workers.celery_app import celery_app
from app.workflows.tailoring import run_tailoring_workflow


@celery_app.task(
    name="resumepilot.generate_tailored_resume",
    bind=True,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=60,
    max_retries=2,
)
def generate_tailored_resume_task(self, task_id: str) -> dict[str, str]:
    db = SessionLocal()
    try:
        task = run_tailoring_workflow(db, uuid.UUID(task_id))
        return {"task_id": str(task.id), "status": task.status}
    finally:
        db.close()
