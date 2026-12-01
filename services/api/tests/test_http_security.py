import os
import socket
import subprocess
import sys
import time
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from redis import Redis
from packages.backend.common.config import Settings
from services.api.app import dependencies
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


def test_credentialed_cors_allows_csrf_header_for_trusted_origin() -> None:
    client = TestClient(create_app())
    allowed = client.options(
        "/api/v1/auth/refresh",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-csrf-token",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert allowed.headers["access-control-allow-credentials"] == "true"
    assert "x-csrf-token" in allowed.headers["access-control-allow-headers"].lower()

    blocked = client.options(
        "/api/v1/auth/refresh",
        headers={
            "Origin": "https://attacker.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-csrf-token",
        },
    )
    assert blocked.status_code == 400
    assert "access-control-allow-origin" not in blocked.headers


def test_auth_rate_limit_keys_are_isolated_and_expire(monkeypatch: pytest.MonkeyPatch) -> None:
    redis = Redis(host="redis", port=6379)
    registration_key = "ratelimit:auth:/api/v1/auth/register:testclient"
    login_key = "ratelimit:auth:/api/v1/auth/login:testclient"
    redis.delete(registration_key, login_key)
    settings = Settings(redis_host="redis", auth_rate_limit_per_minute=3)
    monkeypatch.setattr(dependencies, "get_settings", lambda: settings)
    client = TestClient(create_app())
    email = f"rate-limit-{uuid4().hex}@example.com"
    register_data = {
        "email": email,
        "password": "StrongPassword123",
        "first_name": "Rate",
        "last_name": "Limit",
    }
    try:
        assert client.post("/api/v1/auth/register", json=register_data).status_code == 201
        assert client.post("/api/v1/auth/register", json=register_data).status_code == 409
        assert client.post("/api/v1/auth/register", json=register_data).status_code == 429
        assert redis.get(registration_key) == b"3"
        assert 0 < redis.ttl(registration_key) <= 60

        login_data = {"email": email, "password": "wrong-password"}
        assert client.post("/api/v1/auth/login", json=login_data).status_code == 401
        assert client.post("/api/v1/auth/login", json=login_data).status_code == 401
        assert client.post("/api/v1/auth/login", json=login_data).status_code == 429
        assert redis.get(login_key) == b"3"
        assert redis.ttl(login_key) > 0

        redis.expire(registration_key, 1)
        time.sleep(1.1)
        assert client.post("/api/v1/auth/register", json=register_data).status_code == 409
        assert redis.get(registration_key) == b"1"
    finally:
        client.close()
        redis.delete(registration_key, login_key)
        redis.close()


def test_rate_limit_is_shared_by_two_api_processes() -> None:
    try:
        with socket.create_connection(("redis", 6379), timeout=0.5):
            pass
    except OSError:
        pytest.skip("requires the internal Docker Redis service")

    redis = Redis(host="redis", port=6379)
    key = "ratelimit:auth:/api/v1/auth/login:127.0.0.1"
    redis.delete(key)
    ports: list[int] = []
    processes: list[subprocess.Popen[bytes]] = []
    for _ in range(2):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            ports.append(probe.getsockname()[1])

    env = {
        **os.environ,
        "APP_ENV": "development",
        "AUTH_RATE_LIMIT_PER_MINUTE": "2",
        "DATABASE_NAME": "phase11_acceptance",
        "PYTHONPATH": "/app",
    }
    try:
        for port in ports:
            processes.append(
                subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        "services.api.app.main:app",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        str(port),
                    ],
                    cwd="/app",
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )

        for port in ports:
            for _ in range(60):
                try:
                    if httpx.get(f"http://127.0.0.1:{port}/health", timeout=0.5).status_code == 200:
                        break
                except httpx.HTTPError:
                    time.sleep(0.1)
            else:
                pytest.fail(f"API process on port {port} did not become healthy")

        credentials = {"email": "absent-user@example.com", "password": "wrong"}
        first = httpx.post(f"http://127.0.0.1:{ports[0]}/api/v1/auth/login", json=credentials)
        second = httpx.post(f"http://127.0.0.1:{ports[1]}/api/v1/auth/login", json=credentials)
        assert first.status_code == 401
        assert second.status_code == 429
        assert redis.get(key) == b"2"
    finally:
        for process in processes:
            process.terminate()
        for process in processes:
            process.wait(timeout=10)
        redis.delete(key)
        redis.close()


@pytest.mark.parametrize(
    ("app_env", "expected_status"),
    [("development", 401), ("production", 503)],
)
def test_rate_limit_backend_outage_fails_open_or_closed(
    monkeypatch: pytest.MonkeyPatch, app_env: str, expected_status: int
) -> None:
    unavailable = Settings(
        app_env=app_env,
        app_debug=False,
        app_secret_key="acceptance-test-secret-key-with-sufficient-length",
        redis_host="redis-unavailable.invalid",
        auth_rate_limit_per_minute=2,
    )
    monkeypatch.setattr(dependencies, "get_settings", lambda: unavailable)
    response = TestClient(create_app()).post(
        "/api/v1/auth/login",
        json={"email": "absent@example.com", "password": "wrong"},
    )
    assert response.status_code == expected_status
