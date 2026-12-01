from services.worker.app.celery_app import infrastructure_ping


def test_ping_task():
    result = infrastructure_ping.apply().get(timeout=5)
    assert result["status"] == "ok"
    assert result["task"] == "infrastructure.ping"
