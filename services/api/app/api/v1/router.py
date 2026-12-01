from fastapi import APIRouter
from services.api.app.api.v1.health import router as health_router
from services.api.app.api.v1.auth import router as auth_router
from services.api.app.api.v1.organizations import router as organizations_router

router = APIRouter(prefix="/api/v1")
router.include_router(health_router)
router.include_router(auth_router)
router.include_router(organizations_router)
