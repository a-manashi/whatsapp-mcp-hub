from packages.backend.database.base import Base
from packages.backend.database.registry import SystemMetadata
from packages.backend.database.session import build_database_url


def test_model_registry() -> None:
    assert "system_metadata" in Base.metadata.tables
    assert SystemMetadata.__tablename__ == "system_metadata"


def test_database_url_is_configured() -> None:
    url = build_database_url("mysql", 3306, "whatsapp_hub", "app", "secret")
    assert "mysql+pymysql://" in url
    assert "charset=utf8mb4" in url
