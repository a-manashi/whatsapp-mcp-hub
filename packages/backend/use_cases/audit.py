from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from packages.backend.database.models import AuditLog


SAFE_KEYS = frozenset(
    {
        "status",
        "role",
        "organization_slug",
        "membership_id",
        "session_id",
        "email",
        "reason",
    }
)


def write_audit(
    session: Session,
    *,
    action: str,
    target_type: str,
    target_id: UUID | str | None,
    actor_user_id: UUID | None = None,
    organization_id: UUID | None = None,
    source_ip: str | None = None,
    metadata: dict[str, object] | None = None,
) -> AuditLog:
    safe_metadata = {
        key: value
        for key, value in (metadata or {}).items()
        if key in SAFE_KEYS and isinstance(value, (str, int, bool, type(None)))
    }
    record = AuditLog(
        id=uuid4(),
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        metadata_json=safe_metadata,
        source_ip=source_ip,
    )
    session.add(record)
    session.flush()
    return record
