from datetime import datetime, timezone
from uuid import uuid4

import pytest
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


def factory():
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


def headers_for(client: TestClient, email: str) -> dict[str, str]:
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.parametrize("role", ["OWNER", "ADMIN", "MEMBER"])
def test_member_listing_role_matrix(role: str) -> None:
    session_factory = factory()
    client = TestClient(create_app())
    email = f"matrix-list-{role.lower()}-{uuid4().hex}@example.com"
    register = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "first_name": "Matrix",
            "last_name": role,
        },
    )
    assert register.status_code == 201
    headers = headers_for(client, email)

    with session_factory() as session:
        user = session.scalar(select(User).where(User.email == email))
        assert user is not None
        organization = Organization(
            id=uuid4(),
            name=f"List {role}",
            slug=f"list-{role.lower()}-{uuid4().hex[:8]}",
            status="active",
        )
        membership = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=user.id,
            role=role,
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        session.add_all([organization, membership])
        session.commit()
        organization_id = organization.id

    response = client.get(
        f"/api/v1/organizations/{organization_id}/members",
        headers=headers,
    )
    assert response.status_code == 200
    assert all(membership["role"] in {"OWNER", "ADMIN", "MEMBER"} for membership in response.json())


@pytest.mark.parametrize("role", ["ADMIN", "MEMBER"])
def test_member_creation_role_matrix(role: str) -> None:
    session_factory = factory()
    client = TestClient(create_app())
    actor_email = f"actor-{role.lower()}-{uuid4().hex}@example.com"
    target_email = f"target-{role.lower()}-{uuid4().hex}@example.com"
    for email in (actor_email, target_email):
        registered = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "StrongPassword123",
                "first_name": "Matrix",
                "last_name": role,
            },
        )
        assert registered.status_code == 201
    actor_headers = headers_for(client, actor_email)

    with session_factory() as session:
        actor = session.scalar(select(User).where(User.email == actor_email))
        assert actor is not None
        organization = Organization(
            id=uuid4(),
            name=f"Create {role}",
            slug=f"create-{role.lower()}-{uuid4().hex[:8]}",
            status="active",
        )
        membership = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=actor.id,
            role=role,
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        session.add_all([organization, membership])
        session.commit()
        organization_id = organization.id

    before = client.get(
        f"/api/v1/organizations/{organization_id}/members",
        headers=actor_headers,
    )
    before_count = len(before.json()) if before.status_code == 200 else -1
    response = client.post(
        f"/api/v1/organizations/{organization_id}/members",
        json={"email": target_email, "role": "MEMBER"},
        headers=actor_headers,
    )
    if role == "ADMIN":
        assert response.status_code == 201
    else:
        assert response.status_code == 403

    after = client.get(
        f"/api/v1/organizations/{organization_id}/members",
        headers=actor_headers,
    )
    after_count = len(after.json()) if after.status_code == 200 else -1
    if role == "ADMIN":
        assert after_count == before_count + 1
    else:
        assert after_count == before_count


@pytest.mark.parametrize(
    ("role", "status", "expected"),
    [
        ("OWNER", "active", 200),
        ("ADMIN", "active", 200),
        ("MEMBER", "active", 403),
        ("OWNER", "revoked", 404),
    ],
)
def test_update_endpoint_role_membership_state_matrix(
    role: str, status: str, expected: int
) -> None:
    session_factory = factory()
    client = TestClient(create_app())
    email = f"update-{role.lower()}-{status}-{uuid4().hex}@example.com"
    register = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "first_name": "Matrix",
            "last_name": "Update",
        },
    )
    assert register.status_code == 201
    headers = headers_for(client, email)

    with session_factory() as session:
        user = session.scalar(select(User).where(User.email == email))
        assert user is not None
        organization = Organization(
            id=uuid4(),
            name=f"Update {role}",
            slug=f"update-{role.lower()}-{uuid4().hex[:8]}",
            status="active",
        )
        membership = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=user.id,
            role=role,
            status=status,
            joined_at=datetime.now(timezone.utc),
        )
        session.add_all([organization, membership])
        session.commit()
        organization_id = organization.id

    response = client.patch(
        f"/api/v1/organizations/{organization_id}",
        json={"name": "Unauthorized Mutation"},
        headers=headers,
    )
    assert response.status_code == expected

    with session_factory() as session:
        organization = session.get(Organization, organization_id)
        assert organization is not None
        if expected == 200:
            assert organization.name == "Unauthorized Mutation"
        else:
            assert organization.name != "Unauthorized Mutation"
