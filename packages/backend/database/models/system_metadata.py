from sqlalchemy import Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from packages.backend.database.base import Base, TimestampMixin


class SystemMetadata(Base, TimestampMixin):
    __tablename__ = "system_metadata"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(255), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (Index("ix_system_metadata_key", "key", unique=True),)
