from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_name: str = "WhatsApp MCP Hub"
    app_version: str = "0.1.0"
    app_debug: bool = False
    app_secret_key: str = Field(min_length=32, default="development-only-change-me-before-prod")
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_cors_origins: str = "http://localhost:5173"
    database_host: str = "mysql"
    database_port: int = 3306
    database_name: str = "whatsapp_hub"
    database_user: str = "whatsapp_hub"
    database_password: str = "local-development-only"
    database_pool_size: int = 5
    database_max_overflow: int = 10
    redis_host: str = "redis"
    redis_port: int = 6379
    redis_password: str = ""
    celery_broker_url: str = "redis://redis:6379/0"
    celery_result_backend: str = "redis://redis:6379/1"
    log_level: str = "INFO"
    log_format: str = "json"
    timezone: str = "UTC"
    jwt_issuer: str = "whatsapp-mcp-hub"
    jwt_audience: str = "whatsapp-mcp-hub-api"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    refresh_cookie_name: str = "whatsapp_refresh"
    refresh_cookie_secure: bool = False
    refresh_cookie_samesite: str = "lax"
    csrf_cookie_name: str = "whatsapp_csrf"
    auth_rate_limit_per_minute: int = 10
    auth_rate_limit_backend: str = "redis"
    csrf_trusted_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @model_validator(mode="after")
    def validate_environment_security(self) -> "Settings":
        if "*" in self.cors_origins():
            raise ValueError("Wildcard CORS origins are not allowed")
        if self.app_env.lower() == "production":
            if self.app_debug:
                raise ValueError("APP_DEBUG must be false in production")
            if self.app_secret_key in {
                "development-only-change-me-before-prod",
                "replace-with-a-long-random-development-secret",
            }:
                raise ValueError("APP_SECRET_KEY must be configured in production")
        return self

    def cors_origins(self) -> list[str]:
        return [item.strip() for item in self.api_cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
