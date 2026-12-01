from collections.abc import Generator
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from urllib.parse import quote_plus


def build_database_url(
    host: str,
    port: int,
    database: str,
    user: str,
    password: str,
) -> str:
    return (
        f"mysql+pymysql://{quote_plus(user)}:{quote_plus(password)}"
        f"@{host}:{port}/{quote_plus(database)}?charset=utf8mb4"
    )


def create_database_engine(
    database_url: str,
    pool_size: int = 5,
    max_overflow: int = 10,
    *,
    connect_timeout: int = 5,
    pool_timeout: int = 5,
) -> Engine:
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout,
        connect_args={"connect_timeout": connect_timeout},
    )


def create_session_factory(
    database_url: str, pool_size: int = 5, max_overflow: int = 10
) -> sessionmaker[Session]:
    engine = create_database_engine(database_url, pool_size, max_overflow)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    with session_factory() as session:
        yield session
