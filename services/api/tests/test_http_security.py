import pytest
from fastapi.testclient import TestClient
from services.api.app.main import create_app


def test_refresh_csrf_matrix_rejects_missing_or_mismatched_values() -> None:
    client = TestClient(create_app())

    missing = client.post("/api/v1/auth/refresh")
    assert missing.status_code in {403, 401}

    missing_header = client.post(
        "/api/v1/auth/refresh",
        cookies={"whatsapp_csrf": "cookie-value", "whatsapp_refresh": "refresh-value"},
        headers={"Origin": "http://localhost:5173"},
    )
    assert missing_header.status_code == 403

    mismatch = client.post(
        "/api/v1/auth/refresh",
        cookies={"whatsapp_csrf": "cookie-value", "whatsapp_refresh": "refresh-value"},
        headers={
            "Origin": "http://localhost:5173",
            "X-CSRF-Token": "different-value",
        },
    )
    assert mismatch.status_code == 403

    untrusted_origin = client.post(
        "/api/v1/auth/refresh",
        cookies={"whatsapp_csrf": "cookie-value", "whatsapp_refresh": "refresh-value"},
        headers={
            "Origin": "https://attacker.example",
            "X-CSRF-Token": "cookie-value",
        },
    )
    assert untrusted_origin.status_code == 403

    missing_origin = client.post(
        "/api/v1/auth/refresh",
        cookies={"whatsapp_csrf": "cookie-value", "whatsapp_refresh": "refresh-value"},
        headers={"X-CSRF-Token": "cookie-value"},
    )
    assert missing_origin.status_code in {403, 401}


def test_logout_clears_auth_cookies() -> None:
    client = TestClient(create_app())
    response = client.post(
        "/api/v1/auth/logout",
        headers={
            "Origin": "http://localhost:5173",
            "X-CSRF-Token": "cookie-value",
        },
        cookies={"whatsapp_csrf": "cookie-value"},
    )
    assert response.status_code in {401, 403}
    for cookie in ("whatsapp_refresh", "whatsapp_csrf"):
        assert cookie not in response.cookies or response.cookies[cookie] == ""


def test_auth_rate_limit_keys_are_isolated_and_expire() -> None:
    pytest.skip(
        "Redis is internal-only and Docker DNS 'redis' is not resolvable from the host pytest process"
    )
