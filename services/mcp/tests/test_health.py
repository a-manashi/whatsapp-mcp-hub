from fastapi.testclient import TestClient
from services.mcp.app.main import app


def test_mcp_health():
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json()["service"] == "mcp"
