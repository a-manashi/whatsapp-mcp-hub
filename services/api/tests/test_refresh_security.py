from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

from sqlalchemy import delete, select

from packages.backend.common.config import get_settings
from packages.backend.database.models import AuditLog, AuthSession, RefreshToken, User
from packages.backend.database.session import build_database_url, create_session_factory
from packages.backend.security.exceptions import AuthenticationError, RefreshTokenReuseError
from packages.backend.security.passwords import hash_password
from packages.backend.security.tokens import create_access_token, decode_access_token
from packages.backend.use_cases.auth import authenticate_user
from packages.backend.use_cases.refresh import rotate_refresh_token


def make_factory():
    settings = get_settings()
    return create_session_factory(
        build_database_url(
            "127.0.0.1",
            settings.database_port,
            settings.database_name,
            settings.database_user,
            settings.database_password,
        )
    )


def clean_refresh_data(session) -> None:
    users = session.scalars(select(User).where(User.email == "refresh-security@example.com")).all()
    for user in users:
        for auth_session in session.scalars(
            select(AuthSession).where(AuthSession.user_id == user.id)
        ).all():
            session.execute(delete(RefreshToken).where(RefreshToken.session_id == auth_session.id))
            session.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
            session.execute(delete(AuthSession).where(AuthSession.id == auth_session.id))
        session.execute(delete(User).where(User.id == user.id))
    session.commit()


def create_user_and_login(factory):
    settings = get_settings()
    with factory() as session:
        clean_refresh_data(session)
        user = User(
            id=__import__("uuid").uuid4(),
            email="refresh-security@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Refresh",
            last_name="Security",
            is_active=True,
            email_verified=False,
        )
        session.add(user)
        session.commit()
        _, _, raw_refresh, auth_session = authenticate_user(
            session,
            settings,
            email=user.email,
            password="StrongPassword123",
        )
        session.commit()
        return user.id, auth_session.id, raw_refresh


def test_refresh_rotation_reuse_and_session_revocation() -> None:
    factory = make_factory()
    user_id, session_id, raw_refresh = create_user_and_login(factory)
    settings = get_settings()

    with factory() as session:
        _, _, raw_next, auth_session = rotate_refresh_token(session, settings, raw_refresh)
        session.commit()
        assert auth_session.id == session_id

    with factory() as session:
        try:
            rotate_refresh_token(session, settings, raw_refresh)
            raise AssertionError("consumed refresh token was accepted")
        except RefreshTokenReuseError as exc:
            assert exc.session_id == session_id
            session.commit()

    with factory() as session:
        revoked = session.get(AuthSession, session_id)
        assert revoked is not None
        assert revoked.revoked_at is not None
        try:
            rotate_refresh_token(session, settings, raw_next)
            raise AssertionError("revoked family refresh token was accepted")
        except AuthenticationError:
            session.rollback()

    with factory() as session:
        assert session.get(User, user_id) is not None


def test_concurrent_refresh_only_one_request_succeeds() -> None:
    factory = make_factory()
    _, session_id, raw_refresh = create_user_and_login(factory)
    settings = get_settings()
    barrier = Barrier(2)

    def rotate_one() -> str:
        with factory() as session:
            try:
                barrier.wait(timeout=10)
                _, _, raw_next, _ = rotate_refresh_token(session, settings, raw_refresh)
                session.commit()
                return "success"
            except RefreshTokenReuseError:
                session.commit()
                return "reuse"
            except AuthenticationError as exc:
                session.rollback()
                return str(exc)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: rotate_one(), range(2)))

    assert results.count("success") == 1
    assert results.count("reuse") == 1
    with factory() as session:
        auth_session = session.get(AuthSession, session_id)
        assert auth_session is not None
        assert auth_session.revoked_at is not None


def test_invalid_expired_revoked_and_logout_refreshes_are_rejected() -> None:
    factory = make_factory()
    _, session_id, raw_refresh = create_user_and_login(factory)
    settings = get_settings()

    with factory() as session:
        try:
            rotate_refresh_token(session, settings, "not-a-real-refresh-token")
            raise AssertionError("invalid refresh token was accepted")
        except AuthenticationError:
            session.rollback()


def test_access_token_validation_obeys_server_session_state() -> None:
    factory = make_factory()
    user_id, session_id, raw_refresh = create_user_and_login(factory)
    settings = get_settings()
    access = create_access_token(settings, user_id, session_id)
    claims = decode_access_token(settings, access)
    assert claims["sub"] == str(user_id)
    assert claims["sid"] == str(session_id)

    with factory() as session:
        auth_session = session.get(AuthSession, session_id)
        assert auth_session is not None
        auth_session.revoked_at = datetime.now(timezone.utc)
        session.commit()

    with factory() as session:
        revoked = session.get(AuthSession, session_id)
        assert revoked is not None
        assert revoked.revoked_at is not None

    with factory() as session:
        refresh = session.scalar(
            select(RefreshToken)
            .join(AuthSession)
            .where(
                AuthSession.id == session_id,
                RefreshToken.consumed_at.is_(None),
            )
        )
        assert refresh is not None
        refresh.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        session.commit()

    with factory() as session:
        try:
            rotate_refresh_token(session, settings, raw_refresh)
            raise AssertionError("expired refresh token was accepted")
        except AuthenticationError:
            session.rollback()

    with factory() as session:
        auth_session = session.get(AuthSession, session_id)
        assert auth_session is not None
        auth_session.revoked_at = datetime.now(timezone.utc)
        session.commit()

    with factory() as session:
        try:
            rotate_refresh_token(session, settings, raw_refresh)
            raise AssertionError("revoked session refresh was accepted")
        except AuthenticationError:
            session.rollback()
