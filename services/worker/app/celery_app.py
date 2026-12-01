from celery import Celery
from celery.signals import task_failure
from datetime import datetime, timezone
from packages.backend.common.config import get_settings

settings = get_settings()

celery_app = Celery(
    "whatsapp_mcp_hub",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_time_limit=60,
    task_soft_time_limit=45,
    task_track_started=True,
    worker_concurrency=2,
    result_expires=3600,
    task_default_retry_delay=5,
    task_max_retries=3,
)


@celery_app.task(name="infrastructure.ping", bind=True)
def infrastructure_ping(self) -> dict[str, str]:
    return {
        "status": "ok",
        "task": "infrastructure.ping",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@task_failure.connect
def on_task_failure(task_id=None, exception=None, **kwargs):
    from logging import getLogger

    getLogger("celery.task").error(
        "Infrastructure task failed",
        extra={"task_id": task_id, "exception_type": type(exception).__name__},
    )
