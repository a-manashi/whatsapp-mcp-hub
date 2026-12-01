from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from packages.backend.common.config import Settings, get_settings
from packages.backend.database.models import AuthSession, RefreshToken, User
from packages.backend.database.session import build_database_url, create_session_factory
from services.api.app.api.v1 import auth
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


def test_logout_revokes_access_session_and_refresh_family() -> None:
    client = TestClient(create_app())
    email = f"logout-{uuid4().hex}@example.com"

    register = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "first_name": "Logout",
            "last_name": "Test",
        },
    )
    assert register.status_code == 201

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    access = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {access}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200

    csrf = client.cookies.get("whatsapp_csrf")
    assert csrf is not None
    logout = client.post(
        "/api/v1/auth/logout",
        headers={
            "Authorization": f"Bearer {access}",
            "Origin": "http://127.0.0.1:5173",
            "X-CSRF-Token": csrf,
        },
    )
    assert logout.status_code == 200
    set_cookies = logout.headers.get_list("set-cookie")
    refresh_cookie = next(value for value in set_cookies if value.startswith("whatsapp_refresh="))
    csrf_cookie = next(value for value in set_cookies if value.startswith("whatsapp_csrf="))
    assert "path=/api/v1/auth" in refresh_cookie.lower()
    assert "path=/" in csrf_cookie.lower()
    assert "max-age=0" in refresh_cookie.lower() or "expires=" in refresh_cookie.lower()
    assert "max-age=0" in csrf_cookie.lower() or "expires=" in csrf_cookie.lower()
    assert "httponly" in refresh_cookie.lower()
    assert "httponly" not in csrf_cookie.lower()
    assert "samesite=lax" in refresh_cookie.lower()
    assert "samesite=lax" in csrf_cookie.lower()

    old_me = client.get("/api/v1/auth/me", headers=headers)
    assert old_me.status_code == 401

    factory = make_factory()
    with factory() as session:
        user = session.scalar(select(User).where(User.email == email))
        assert user is not None
        auth_sessions = session.scalars(
            select(AuthSession).where(AuthSession.user_id == user.id)
        ).all()
        assert auth_sessions
        assert auth_sessions[-1].revoked_at is not None
        for auth_session in auth_sessions:
            if auth_session.revoked_at is not None:
                tokens = session.scalars(
                    select(RefreshToken).where(RefreshToken.session_id == auth_session.id)
                ).all()
                assert tokens
                assert all(token.revoked_at is not None for token in tokens)


def test_secure_auth_cookie_attributes_when_secure_mode_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(refresh_cookie_secure=True)
    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    client = TestClient(create_app())
    email = f"secure-cookie-{uuid4().hex}@example.com"
    register = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "first_name": "Secure",
            "last_name": "Cookie",
        },
    )
    assert register.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    cookies = login.headers.get_list("set-cookie")
    refresh_cookie = next(value for value in cookies if value.startswith("whatsapp_refresh="))
    csrf_cookie = next(value for value in cookies if value.startswith("whatsapp_csrf="))
    assert "secure" in refresh_cookie.lower()
    assert "httponly" in refresh_cookie.lower()
    assert "path=/api/v1/auth" in refresh_cookie.lower()
    assert "samesite=lax" in refresh_cookie.lower()
    assert "secure" in csrf_cookie.lower()
    assert "httponly" not in csrf_cookie.lower()
    assert "path=/" in csrf_cookie.lower()
    assert "samesite=lax" in csrf_cookie.lower()
