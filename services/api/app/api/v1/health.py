from fastapi import APIRouter
from services.api.app.core.config import get_settings
from services.api.app.core.health import check_dependencies as check_dependency_status

router = APIRouter()


@router.get("/health")
async def health() -> dict[str, str]:
    settings = get_settings()
    return {"status": "ok", "service": "api", "version": settings.app_version}


@router.get("/health/dependencies")
async def dependencies() -> dict[str, object]:
    settings = get_settings()
    status = check_dependency_status(settings)
    return {
        "status": "ready" if all(value == "healthy" for value in status.values()) else "degraded",
        "dependencies": {name: {"status": value} for name, value in status.items()},
    }
