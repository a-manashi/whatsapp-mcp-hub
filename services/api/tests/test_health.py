from fastapi.testclient import TestClient
from services.api.app.main import create_app


def test_health():
    client = TestClient(create_app())
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_versioned_health():
    client = TestClient(create_app())
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"]


def test_health_does_not_expose_secrets():
    client = TestClient(create_app())
    text = client.get("/health").text
    assert "password" not in text.lower()
    assert "mysql://" not in text


def test_ready_returns_dependency_status(monkeypatch):
    monkeypatch.setattr(
        "services.api.app.main.check_dependencies",
        lambda settings: {"mysql": "healthy", "redis": "healthy"},
    )
    response = TestClient(create_app()).get("/ready")
    assert response.status_code == 200
    assert response.json()["dependencies"] == {"mysql": "healthy", "redis": "healthy"}


def test_versioned_dependencies_returns_dependency_status(monkeypatch):
    monkeypatch.setattr(
        "services.api.app.api.v1.health.check_dependency_status",
        lambda settings: {"mysql": "healthy", "redis": "healthy"},
    )
    response = TestClient(create_app()).get("/api/v1/health/dependencies")
    assert response.status_code == 200
    assert response.json()["dependencies"]["mysql"]["status"] == "healthy"
