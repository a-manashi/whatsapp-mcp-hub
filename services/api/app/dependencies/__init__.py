"""FastAPI dependency providers."""

from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from redis import Redis
from redis.exceptions import RedisError

from packages.backend.common.config import get_settings
from packages.backend.database.models import AuthSession, User
from packages.backend.database.session import build_database_url, create_session_factory
from packages.backend.security.tokens import AccessTokenError, decode_access_token

bearer = HTTPBearer(auto_error=False)


def get_db(request: Request):
    factory = getattr(request.app.state, "session_factory", None)
    if factory is None:
        settings = get_settings()
        database_host = "127.0.0.1" if settings.database_host == "mysql" else settings.database_host
        factory = create_session_factory(
            build_database_url(
                database_host,
                settings.database_port,
                settings.database_name,
                settings.database_user,
                settings.database_password,
            ),
            settings.database_pool_size,
            settings.database_max_overflow,
        )
    with factory() as session:
        yield session


def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    session: Annotated[Session, Depends(get_db)],
) -> User:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        claims = decode_access_token(get_settings(), credentials.credentials)
        user_id = UUID(str(claims["sub"]))
        session_id = UUID(str(claims["sid"]))
    except (AccessTokenError, KeyError, ValueError, TypeError):
        raise HTTPException(status_code=401, detail="Authentication required")
    auth_session = session.get(AuthSession, session_id)
    expires_at = (
        auth_session.expires_at.replace(tzinfo=timezone.utc)
        if auth_session is not None and auth_session.expires_at.tzinfo is None
        else (
            auth_session.expires_at
            if auth_session is not None
            else datetime.min.replace(tzinfo=timezone.utc)
        )
    )
    if (
        auth_session is None
        or auth_session.user_id != user_id
        or auth_session.revoked_at is not None
        or expires_at <= datetime.now(timezone.utc)
    ):
        raise HTTPException(status_code=401, detail="Authentication required")
    user = session.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Authentication required")
    request.state.auth_session_id = session_id
    return user


def enforce_auth_rate_limit(request: Request) -> None:
    settings = get_settings()
    client = request.client.host if request.client else "unknown"
    key = f"ratelimit:auth:{request.url.path}:{client}"
    try:
        redis_client = Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            password=settings.redis_password or None,
            socket_connect_timeout=1,
            socket_timeout=1,
        )
        try:
            count = redis_client.incr(key)
            if count == 1:
                redis_client.expire(key, 60)
        finally:
            redis_client.close()
    except RedisError:
        if settings.app_env.lower() == "production":
            raise HTTPException(status_code=503, detail="Rate limit service unavailable")
        return
    if count >= settings.auth_rate_limit_per_minute:
        raise HTTPException(status_code=429, detail="Too many requests")
