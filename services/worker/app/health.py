from redis import Redis
from packages.backend.common.config import get_settings


def check_redis() -> bool:
    settings = get_settings()
    try:
        Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            password=settings.redis_password or None,
            socket_connect_timeout=2,
            socket_timeout=2,
        ).ping()
        return True
    except Exception:
        return False


def check_worker() -> bool:
    from services.worker.app.celery_app import celery_app

    return bool(celery_app.control.ping(timeout=2))
