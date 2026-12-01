from logging.config import fileConfig
from alembic import context
from packages.backend.database.registry import SystemMetadata
import packages.backend.database.models  # noqa: F401
from packages.backend.database.session import build_database_url
from packages.backend.common.config import get_settings

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)

target_metadata = SystemMetadata.metadata


def get_url() -> str:
    settings = get_settings()
    return build_database_url(
        settings.database_host,
        settings.database_port,
        settings.database_name,
        settings.database_user,
        settings.database_password,
    )


def run_migrations_offline() -> None:
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    from sqlalchemy import create_engine

    connectable = create_engine(get_url(), pool_pre_ping=True)
    try:
        with connectable.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
