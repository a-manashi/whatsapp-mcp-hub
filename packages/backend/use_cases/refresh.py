from datetime import datetime, timezone
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.backend.common.config import Settings
from packages.backend.database.models import AuthSession, RefreshToken, User
from packages.backend.security.exceptions import AuthenticationError, RefreshTokenReuseError
from packages.backend.security.tokens import create_access_token, create_refresh_token


def rotate_refresh_token(
    session: Session,
    settings: Settings,
    raw_refresh: str,
) -> tuple[User, str, str, AuthSession]:
    token_hash = sha256(raw_refresh.encode("ascii")).hexdigest()
    refresh = session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    )
    now = datetime.now(timezone.utc)
    if refresh is None:
        raise AuthenticationError("Refresh session is invalid")
    auth_session = session.get(AuthSession, refresh.session_id)
    if auth_session is None or auth_session.revoked_at is not None:
        raise AuthenticationError("Refresh session is invalid")
    expires_at = refresh.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    session_expires_at = auth_session.expires_at
    if session_expires_at.tzinfo is None:
        session_expires_at = session_expires_at.replace(tzinfo=timezone.utc)
    user = session.get(User, auth_session.user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("Refresh session is invalid")

    if refresh.revoked_at is not None or refresh.consumed_at is not None:
        auth_session.revoked_at = now
        for family_token in session.scalars(
            select(RefreshToken).where(
                RefreshToken.session_id == auth_session.id,
                RefreshToken.revoked_at.is_(None),
            )
        ):
            family_token.revoked_at = now
        session.flush()
        raise RefreshTokenReuseError(
            session_id=auth_session.id,
            user_id=user.id,
            refresh_token_id=refresh.id,
            organization_id=auth_session.active_organization_id,
        )
    if expires_at <= now or session_expires_at <= now:
        refresh.revoked_at = now
        auth_session.revoked_at = now
        session.flush()
        raise AuthenticationError("Refresh session is invalid")

    refresh.consumed_at = now
    raw_next, hash_next = create_refresh_token()
    next_refresh = RefreshToken(
        id=uuid4(),
        session_id=auth_session.id,
        token_hash=hash_next,
        expires_at=auth_session.expires_at,
    )
    session.add(next_refresh)
    access = create_access_token(settings, user.id, auth_session.id)
    session.flush()
    return user, access, raw_next, auth_session
