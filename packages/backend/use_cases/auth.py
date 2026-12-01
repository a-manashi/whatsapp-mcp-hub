from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.backend.common.config import Settings
from packages.backend.database.models import (
    AuthSession,
    RefreshToken,
    User,
)
from packages.backend.security.exceptions import AuthenticationError
from packages.backend.security.passwords import hash_password, normalize_email, verify_password
from packages.backend.security.tokens import create_access_token, create_refresh_token


def register_user(
    session: Session,
    settings: Settings,
    *,
    email: str,
    password: str,
    first_name: str,
    last_name: str,
    source_ip: str | None = None,
) -> User:
    normalized = normalize_email(email)
    if (
        len(password) < 12
        or not any(character.isupper() for character in password)
        or not any(character.islower() for character in password)
        or not any(character.isdigit() for character in password)
    ):
        raise AuthenticationError(
            "Password must be at least 12 characters and include uppercase, lowercase, and digits"
        )
    existing = session.scalar(select(User).where(User.email == normalized))
    if existing is not None:
        raise AuthenticationError("An account with this email already exists")
    user = User(
        id=uuid4(),
        email=normalized,
        password_hash=hash_password(password),
        first_name=first_name.strip(),
        last_name=last_name.strip(),
        is_active=True,
        email_verified=False,
        email_verified_at=None,
    )
    session.add(user)
    session.flush()
    return user


def authenticate_user(
    session: Session,
    settings: Settings,
    *,
    email: str,
    password: str,
) -> tuple[User, str, str, AuthSession]:
    normalized = normalize_email(email)
    user = session.scalar(select(User).where(User.email == normalized))
    if user is None or not user.is_active or not verify_password(user.password_hash, password):
        raise AuthenticationError("Invalid email or password")

    user.last_login_at = datetime.now(timezone.utc)
    auth_session = AuthSession(
        id=uuid4(),
        user_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_days),
        is_trusted_device=False,
    )
    session.add(auth_session)
    session.flush()

    raw_refresh, refresh_hash = create_refresh_token()
    refresh = RefreshToken(
        id=uuid4(),
        session_id=auth_session.id,
        token_hash=refresh_hash,
        expires_at=auth_session.expires_at,
    )
    session.add(refresh)
    session.flush()
    access = create_access_token(settings, user.id, auth_session.id)
    return user, access, raw_refresh, auth_session
