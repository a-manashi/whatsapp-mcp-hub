from uuid import uuid4
import time
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from services.api.app.core.config import get_settings
from services.api.app.core.logging import configure_logging
from services.api.app.core.lifespan import lifespan
from services.api.app.core.health import check_dependencies
from services.api.app.api.v1.router import router as v1_router


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.app_debug,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Correlation-ID",
            "X-CSRF-Token",
        ],
    )

    @app.middleware("http")
    async def correlation_middleware(request: Request, call_next):
        correlation_id = request.headers.get("X-Correlation-ID", str(uuid4()))
        started = time.monotonic()
        request.state.correlation_id = correlation_id
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id
        response.headers["Server-Timing"] = (
            f"duration;dur={round((time.monotonic() - started) * 1000, 2)}"
        )
        return response

    @app.exception_handler(Exception)
    async def safe_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        import logging

        logging.getLogger("api.errors").error(
            "Unhandled API error",
            extra={
                "correlation_id": getattr(request.state, "correlation_id", ""),
                "exception_type": type(exc).__name__,
            },
        )
        if app.debug:
            return JSONResponse(
                status_code=500,
                content={"error": {"code": "INTERNAL_ERROR", "message": "Internal server error"}},
                headers={"X-Correlation-ID": getattr(request.state, "correlation_id", "")},
            )
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "INTERNAL_ERROR", "message": "Internal server error"}},
        )

    @app.get("/health")
    async def root_health() -> dict[str, str]:
        return {"status": "ok", "service": "api", "version": settings.app_version}

    @app.get("/ready")
    async def root_ready() -> JSONResponse:
        dependencies = check_dependencies(settings)
        ready = all(state == "healthy" for state in dependencies.values())
        return JSONResponse(
            status_code=200 if ready else 503,
            content={
                "status": "ready" if ready else "not_ready",
                "dependencies": {
                    **dependencies,
                },
            },
        )

    app.include_router(v1_router)
    return app


app = create_app()
