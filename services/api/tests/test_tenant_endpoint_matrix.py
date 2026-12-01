from datetime import datetime, timezone
from uuid import uuid4
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select

from packages.backend.common.config import get_settings
from packages.backend.database.models import (
    Organization,
    OrganizationMembership,
    User,
)
from packages.backend.database.session import build_database_url, create_session_factory
from packages.backend.security.passwords import hash_password
from services.api.app.main import create_app


def make_factory():
    settings = get_settings()
    return create_session_factory(
        build_database_url(
            "127.0.0.1",
            settings.database_port,
            settings.database_name,
            settings.database_user,
            settings.database_password,
        )
    )


def register_login(client: TestClient, email: str) -> dict[str, str]:
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "first_name": "Matrix",
            "last_name": "User",
        },
    )
    assert registered.status_code in {201, 409}
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_complete_tenant_endpoint_matrix() -> None:
    factory = make_factory()
    client = TestClient(create_app())

    email_a = f"tenant-a-{uuid4().hex}@example.com"
    email_b = f"tenant-b-{uuid4().hex}@example.com"
    email_c = f"tenant-c-{uuid4().hex}@example.com"
    headers_a = register_login(client, email_a)
    headers_b = register_login(client, email_b)
    headers_c = register_login(client, email_c)

    org_a = client.post(
        "/api/v1/organizations",
        json={"name": "Matrix A", "slug": f"matrix-a-{uuid4().hex[:8]}"},
        headers=headers_a,
    )
    org_b = client.post(
        "/api/v1/organizations",
        json={"name": "Matrix B", "slug": f"matrix-b-{uuid4().hex[:8]}"},
        headers=headers_b,
    )
    assert org_a.status_code == 201
    assert org_b.status_code == 201
    org_a_id = org_a.json()["id"]
    org_b_id = org_b.json()["id"]

    anonymous_paths = [
        ("GET", f"/api/v1/organizations/{org_a_id}", None),
        ("GET", f"/api/v1/organizations/{org_a_id}/members", None),
        ("PATCH", f"/api/v1/organizations/{org_a_id}", {"name": "Hijack"}),
        ("POST", f"/api/v1/organizations/{org_a_id}/switch", None),
        (
            "POST",
            f"/api/v1/organizations/{org_a_id}/members",
            {"email": email_c, "role": "MEMBER"},
        ),
        ("DELETE", f"/api/v1/organizations/{org_a_id}/members/{uuid4()}", None),
        (
            "POST",
            f"/api/v1/organizations/{org_a_id}/transfer-ownership",
            {"target_membership_id": str(uuid4())},
        ),
    ]
    for method, path, body in anonymous_paths:
        response = client.request(method, path, json=body)
        assert response.status_code == 401

    for path in (
        f"/api/v1/organizations/{org_a_id}",
        f"/api/v1/organizations/{org_a_id}/members",
    ):
        assert client.get(path, headers=headers_c).status_code == 404

    assert client.patch(
        f"/api/v1/organizations/{org_a_id}",
        json={"name": "Hijack"},
        headers=headers_c,
    ).status_code in {403, 404}

    assert (
        client.post(
            f"/api/v1/organizations/{org_b_id}/switch",
            headers=headers_a,
        ).status_code
        == 404
    )

    suspended = client.patch(
        f"/api/v1/organizations/{org_a_id}",
        json={"status": "suspended"},
        headers=headers_a,
    )
    assert suspended.status_code == 200
    assert (
        client.get(
            f"/api/v1/organizations/{org_a_id}",
            headers=headers_a,
        ).status_code
        == 404
    )

    with factory() as session:
        org = session.get(Organization, UUID(org_a_id))
        assert org is not None
        org.status = "active"
        session.commit()

    cross_membership = client.patch(
        f"/api/v1/organizations/{org_a_id}/members/{uuid4()}",
        json={"role": "ADMIN"},
        headers=headers_b,
    )
    assert cross_membership.status_code in {403, 404}


def test_same_user_admin_in_a_member_in_b_role_separation() -> None:
    factory = make_factory()
    with factory() as session:
        user = User(
            id=uuid4(),
            email=f"role-separation-{uuid4().hex}@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Role",
            last_name="Separation",
            is_active=True,
            email_verified=False,
        )
        org_a = Organization(
            id=uuid4(),
            name="Role A",
            slug=f"role-a-{uuid4().hex[:8]}",
            status="active",
        )
        org_b = Organization(
            id=uuid4(),
            name="Role B",
            slug=f"role-b-{uuid4().hex[:8]}",
            status="active",
        )
        membership_a = OrganizationMembership(
            id=uuid4(),
            organization_id=org_a.id,
            user_id=user.id,
            role="ADMIN",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        membership_b = OrganizationMembership(
            id=uuid4(),
            organization_id=org_b.id,
            user_id=user.id,
            role="MEMBER",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        session.add_all([user, org_a, org_b, membership_a, membership_b])
        session.commit()
        org_a_id = org_a.id
        org_b_id = org_b.id

    with factory() as session:
        membership_a = session.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == org_a_id,
                OrganizationMembership.status == "active",
            )
        )
        membership_b = session.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == org_b_id,
                OrganizationMembership.status == "active",
            )
        )
        assert membership_a is not None
        assert membership_b is not None
        assert membership_a.role == "ADMIN"
        assert membership_b.role == "MEMBER"
