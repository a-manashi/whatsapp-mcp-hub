from fastapi import FastAPI
from services.mcp.app.config import get_mcp_settings
from packages.backend.database.registry import SystemMetadata

settings = get_mcp_settings()
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    docs_url="/docs",
    redoc_url="/redoc",
)
app.state.shared_model_metadata = SystemMetadata.metadata


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "mcp", "version": settings.app_version}
