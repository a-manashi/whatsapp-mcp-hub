from sqlalchemy import delete

from packages.backend.common.config import get_settings
from packages.backend.database.models import AuditLog
from packages.backend.database.session import build_database_url, create_session_factory
from packages.backend.use_cases.audit import write_audit
from fastapi.testclient import TestClient
from sqlalchemy import select
from uuid import uuid4

from services.api.app.main import create_app


def test_audit_metadata_is_allowlisted_and_secrets_are_excluded() -> None:
    settings = get_settings()
    factory = create_session_factory(
        build_database_url(
            "127.0.0.1",
            settings.database_port,
            settings.database_name,
            settings.database_user,
            settings.database_password,
        )
    )
    with factory() as session:
        session.execute(delete(AuditLog).where(AuditLog.action == "security.test"))
        record = write_audit(
            session,
            action="security.test",
            target_type="test",
            target_id="test-target",
            metadata={
                "status": "safe",
                "role": "MEMBER",
                "password": "must-not-store",
                "access_token": "must-not-store",
                "refresh_token": "must-not-store",
                "cookie": "must-not-store",
            },
        )
        session.commit()
        assert record.metadata_json == {"status": "safe", "role": "MEMBER"}


def test_mandatory_audit_events_exist_after_real_http_operations() -> None:
    client = TestClient(create_app())
    email = f"audit-{uuid4().hex}@example.com"

    register = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "first_name": "Audit",
            "last_name": "User",
        },
    )
    assert register.status_code == 201

    failed_login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPassword123"},
    )
    assert failed_login.status_code == 401

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    access = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {access}"}

    organization = client.post(
        "/api/v1/organizations",
        json={"name": "Audit Org", "slug": f"audit-{uuid4().hex[:8]}"},
        headers=headers,
    )
    assert organization.status_code == 201
    organization_id = organization.json()["id"]

    update = client.patch(
        f"/api/v1/organizations/{organization_id}",
        json={"name": "Audit Org Updated"},
        headers=headers,
    )
    assert update.status_code == 200

    suspension = client.patch(
        f"/api/v1/organizations/{organization_id}",
        json={"status": "suspended"},
        headers=headers,
    )
    assert suspension.status_code == 200

    csrf = client.cookies.get("whatsapp_csrf")
    logout = client.post(
        "/api/v1/auth/logout",
        headers={
            "Authorization": f"Bearer {access}",
            "Origin": "http://127.0.0.1:5173",
            "X-CSRF-Token": csrf or "",
        },
    )
    assert logout.status_code == 200

    settings = get_settings()
    factory = create_session_factory(
        build_database_url(
            "127.0.0.1",
            settings.database_port,
            settings.database_name,
            settings.database_user,
            settings.database_password,
        )
    )
    with factory() as session:
        actions = session.scalars(
            select(AuditLog.action).where(
                AuditLog.action.in_(
                    [
                        "auth.registration",
                        "auth.login.failure",
                        "auth.login.success",
                        "auth.logout",
                        "organization.created",
                        "organization.updated",
                        "organization.suspended",
                    ]
                )
            )
        ).all()
        assert "auth.registration" in actions
        assert "auth.login.failure" in actions
        assert "auth.login.success" in actions
        assert "auth.logout" in actions
        assert "organization.created" in actions
        assert "organization.updated" in actions
        assert "organization.suspended" in actions


def test_membership_and_ownership_audit_events_exist() -> None:
    client = TestClient(create_app())
    owner_email = f"audit-owner-{uuid4().hex}@example.com"
    member_email = f"audit-member-{uuid4().hex}@example.com"

    for email in (owner_email, member_email):
        registered = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "StrongPassword123",
                "first_name": "Audit",
                "last_name": "Member",
            },
        )
        assert registered.status_code == 201

    owner_login = client.post(
        "/api/v1/auth/login",
        json={"email": owner_email, "password": "StrongPassword123"},
    )
    assert owner_login.status_code == 200
    owner_headers = {"Authorization": f"Bearer {owner_login.json()['access_token']}"}

    organization = client.post(
        "/api/v1/organizations",
        json={"name": "Audit Members", "slug": f"audit-members-{uuid4().hex[:8]}"},
        headers=owner_headers,
    )
    assert organization.status_code == 201
    organization_id = organization.json()["id"]

    membership = client.post(
        f"/api/v1/organizations/{organization_id}/members",
        json={"email": member_email, "role": "MEMBER"},
        headers=owner_headers,
    )
    assert membership.status_code == 201
    membership_id = membership.json()["id"]

    role_change = client.patch(
        f"/api/v1/organizations/{organization_id}/members/{membership_id}",
        json={"role": "ADMIN"},
        headers=owner_headers,
    )
    assert role_change.status_code in {200, 403}

    transfer = client.post(
        f"/api/v1/organizations/{organization_id}/transfer-ownership",
        json={"target_membership_id": membership_id},
        headers=owner_headers,
    )
    assert transfer.status_code == 200

    removal = client.delete(
        f"/api/v1/organizations/{organization_id}/members/{membership_id}",
        headers={"Authorization": f"Bearer {owner_login.json()['access_token']}"},
    )
    assert removal.status_code == 409

    settings = get_settings()
    factory = create_session_factory(
        build_database_url(
            "127.0.0.1",
            settings.database_port,
            settings.database_name,
            settings.database_user,
            settings.database_password,
        )
    )
    with factory() as session:
        actions = session.scalars(
            select(AuditLog.action).where(
                AuditLog.action.in_(
                    [
                        "organization.membership.created",
                        "organization.membership.role_changed",
                        "organization.membership.removed",
                        "organization.ownership.transferred",
                    ]
                )
            )
        ).all()
        assert "organization.membership.created" in actions
        assert "organization.ownership.transferred" in actions
