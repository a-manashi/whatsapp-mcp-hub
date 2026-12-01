import logging

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from packages.backend.common.config import Settings, get_settings
from packages.backend.database.session import build_database_url, create_database_engine

logger = logging.getLogger(__name__)


def check_dependencies(settings: Settings | None = None) -> dict[str, str]:
    configured = settings or get_settings()
    status: dict[str, str] = {}
    engine = None
    try:
        database_url = build_database_url(
            configured.database_host,
            configured.database_port,
            configured.database_name,
            configured.database_user,
            configured.database_password,
        )
        engine = create_database_engine(
            database_url,
            configured.database_pool_size,
            configured.database_max_overflow,
            connect_timeout=2,
            pool_timeout=2,
        )
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        status["mysql"] = "healthy"
    except (SQLAlchemyError, OSError, TimeoutError) as error:
        logger.warning(
            "MySQL readiness check failed",
            extra={"exception_type": type(error).__name__},
        )
        status["mysql"] = "unhealthy"
    finally:
        if engine is not None:
            engine.dispose()

    client = Redis(
        host=configured.redis_host,
        port=configured.redis_port,
        password=configured.redis_password or None,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
    try:
        client.ping()
        status["redis"] = "healthy"
    except (RedisError, OSError, TimeoutError) as error:
        logger.warning(
            "Redis readiness check failed",
            extra={"exception_type": type(error).__name__},
        )
        status["redis"] = "unhealthy"
    finally:
        client.close()
    return status
