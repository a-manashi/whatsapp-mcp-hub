from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class McpSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_name: str = "WhatsApp MCP Hub MCP"
    app_version: str = "0.1.0"
    mcp_host: str = "0.0.0.0"
    mcp_port: int = 8001
    log_level: str = "INFO"


@lru_cache
def get_mcp_settings() -> McpSettings:
    return McpSettings()
