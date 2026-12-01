from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker
from packages.backend.common.config import get_settings
from packages.backend.database.session import build_database_url, create_database_engine


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.shared_package_ready = True
    settings = get_settings()
    database_url = build_database_url(
        settings.database_host,
        settings.database_port,
        settings.database_name,
        settings.database_user,
        settings.database_password,
    )
    app.state.database_engine = create_database_engine(
        database_url,
        settings.database_pool_size,
        settings.database_max_overflow,
    )
    app.state.session_factory = sessionmaker(
        bind=app.state.database_engine,
        autoflush=False,
        expire_on_commit=False,
    )
    yield
    app.state.database_engine.dispose()
