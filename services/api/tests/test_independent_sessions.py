from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from packages.backend.common.config import get_settings
from packages.backend.database.models import AuthSession, RefreshToken, User
from packages.backend.database.session import build_database_url, create_session_factory
from services.api.app.main import create_app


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


def test_independent_sessions_logout_a_and_keep_b_valid() -> None:
    client = TestClient(create_app())
    email = f"sessions-{uuid4().hex}@example.com"

    register = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "first_name": "Session",
            "last_name": "Test",
        },
    )
    assert register.status_code == 201

    login_a = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    login_b = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert login_a.status_code == 200
    assert login_b.status_code == 200

    access_a = login_a.json()["access_token"]
    access_b = login_b.json()["access_token"]

    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_a}"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_b}"},
        ).status_code
        == 200
    )

    csrf_a = client.cookies.get("whatsapp_csrf")
    logout_a = client.post(
        "/api/v1/auth/logout",
        headers={
            "Authorization": f"Bearer {access_a}",
            "Origin": "http://127.0.0.1:5173",
            "X-CSRF-Token": csrf_a or "",
        },
    )
    assert logout_a.status_code == 200

    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_a}"},
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_b}"},
        ).status_code
        == 200
    )

    factory = make_factory()
    with factory() as session:
        user = session.scalar(select(User).where(User.email == email))
        assert user is not None
        sessions = session.scalars(select(AuthSession).where(AuthSession.user_id == user.id)).all()
        assert len(sessions) >= 2
        revoked = [item for item in sessions if item.revoked_at is not None]
        active = [item for item in sessions if item.revoked_at is None]
        assert len(revoked) == 1
        assert len(active) >= 1

        for revoked_session in revoked:
            tokens = session.scalars(
                select(RefreshToken).where(RefreshToken.session_id == revoked_session.id)
            ).all()
            assert tokens
            assert all(token.revoked_at is not None for token in tokens)


def test_session_b_refresh_rotation_and_replay_after_session_a_logout() -> None:
    client_a = TestClient(create_app())
    client_b = TestClient(create_app())
    email = f"two-session-refresh-{uuid4().hex}@example.com"

    register = client_a.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "first_name": "Two",
            "last_name": "Sessions",
        },
    )
    assert register.status_code == 201

    login_a = client_a.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    login_b = client_b.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert login_a.status_code == 200
    assert login_b.status_code == 200

    access_a = login_a.json()["access_token"]
    access_b = login_b.json()["access_token"]
    csrf_a = client_a.cookies.get("whatsapp_csrf")
    csrf_b = client_b.cookies.get("whatsapp_csrf")
    original_refresh_b = client_b.cookies.get("whatsapp_refresh")
    assert csrf_a is not None
    assert csrf_b is not None
    assert original_refresh_b is not None

    logout_a = client_a.post(
        "/api/v1/auth/logout",
        headers={
            "Authorization": f"Bearer {access_a}",
            "Origin": "http://127.0.0.1:5173",
            "X-CSRF-Token": csrf_a,
        },
    )
    assert logout_a.status_code == 200

    me_b = client_b.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_b}"},
    )
    assert me_b.status_code == 200

    refresh_b = client_b.post(
        "/api/v1/auth/refresh",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "X-CSRF-Token": csrf_b,
        },
    )
    assert refresh_b.status_code == 200
    rotated_access_b = refresh_b.json()["access_token"]
    rotated_csrf_b = client_b.cookies.get("whatsapp_csrf")
    assert rotated_csrf_b is not None

    me_b_after_refresh = client_b.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {rotated_access_b}"},
    )
    assert me_b_after_refresh.status_code == 200

    replay_b = client_b.post(
        "/api/v1/auth/refresh",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "X-CSRF-Token": rotated_csrf_b,
        },
        cookies={"whatsapp_refresh": original_refresh_b},
    )
    assert replay_b.status_code == 401
