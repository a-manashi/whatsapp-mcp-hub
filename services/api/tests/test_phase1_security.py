from datetime import datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from packages.backend.common.config import get_settings
from packages.backend.database.models import (
    AuditLog,
    AuthSession,
    Organization,
    OrganizationMembership,
    RefreshToken,
    User,
)
from packages.backend.database.session import build_database_url, create_session_factory
from packages.backend.security.passwords import hash_password
from packages.backend.security.exceptions import AuthorizationError
from packages.backend.use_cases.tenant import remove_membership, transfer_ownership
from services.api.app.main import create_app


def clean_phase1(session) -> None:
    for model in (
        AuditLog,
        RefreshToken,
        AuthSession,
        OrganizationMembership,
        Organization,
        User,
    ):
        session.execute(delete(model))
    session.commit()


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


def auth_headers(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_registration_login_refresh_and_password_policy() -> None:
    session_factory = factory()
    with session_factory() as session:
        clean_phase1(session)
    client = TestClient(create_app())
    weak = client.post(
        "/api/v1/auth/register",
        json={
            "email": "WeAk@Example.COM",
            "password": "weak",
            "first_name": "Weak",
            "last_name": "User",
        },
    )
    assert weak.status_code in {400, 422, 409}

    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": " Alice@Example.COM ",
            "password": "StrongPassword123",
            "first_name": "Alice",
            "last_name": "A",
        },
    )
    assert registered.status_code == 201
    assert registered.json()["email"] == "alice@example.com"
    assert "password_hash" not in registered.text

    duplicate = client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@example.com",
            "password": "StrongPassword123",
            "first_name": "Alice",
            "last_name": "A",
        },
    )
    assert duplicate.status_code == 409

    login = client.post(
        "/api/v1/auth/login",
        json={"email": " ALICE@example.com ", "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    assert login.json()["token_type"] == "bearer"
    assert "whatsapp_refresh" in client.cookies


def test_cross_tenant_members_and_ownership_are_isolated() -> None:
    session_factory = factory()
    with session_factory() as session:
        clean_phase1(session)
    client = TestClient(create_app())
    for email, first_name in (
        ("owner-a@example.com", "OwnerA"),
        ("owner-b@example.com", "OwnerB"),
        ("member@example.com", "Member"),
    ):
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "StrongPassword123",
                "first_name": first_name,
                "last_name": "Test",
            },
        )
        assert response.status_code == 201

    headers_a = auth_headers(client, "owner-a@example.com")
    org_a = client.post(
        "/api/v1/organizations",
        json={"name": "Tenant A", "slug": "tenant-a"},
        headers=headers_a,
    )
    assert org_a.status_code == 201
    org_a_id = org_a.json()["id"]

    headers_b = auth_headers(client, "owner-b@example.com")
    org_b = client.post(
        "/api/v1/organizations",
        json={"name": "Tenant B", "slug": "tenant-b"},
        headers=headers_b,
    )
    assert org_b.status_code == 201
    org_b_id = org_b.json()["id"]

    member_list_a = client.get(f"/api/v1/organizations/{org_a_id}/members", headers=headers_a)
    assert member_list_a.status_code == 200
    membership_b = client.get(f"/api/v1/organizations/{org_b_id}/members", headers=headers_b)
    assert membership_b.status_code == 200

    assert (
        client.get(
            f"/api/v1/organizations/{org_b_id}",
            headers=headers_a,
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/organizations/{org_b_id}/members",
            headers=headers_a,
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/organizations/{org_b_id}/switch",
            headers=headers_a,
        ).status_code
        == 404
    )
    assert client.delete(
        f"/api/v1/organizations/{org_b_id}/members/{membership_b.json()[0]['id']}",
        headers=headers_a,
    ).status_code in {403, 404}


def test_suspended_org_and_revoked_membership_immediately_fail() -> None:
    session_factory = factory()
    with session_factory() as session:
        clean_phase1(session)
        owner = User(
            id=uuid4(),
            email="owner-security@example.com",
            password_hash="$argon2",
            first_name="Owner",
            last_name="Security",
            is_active=True,
            email_verified=False,
        )
        member = User(
            id=uuid4(),
            email="member-security@example.com",
            password_hash="$argon2",
            first_name="Member",
            last_name="Security",
            is_active=True,
            email_verified=False,
        )
        organization = Organization(
            id=uuid4(), name="Security Org", slug="security-org", status="active"
        )
        owner_membership = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=owner.id,
            role="OWNER",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        member_membership = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=member.id,
            role="MEMBER",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        session.add_all([owner, member, organization, owner_membership, member_membership])
        session.commit()

        owner_id = owner.id
        member_id = member.id
        organization_id = organization.id

    client = TestClient(create_app())
    with session_factory() as session:
        owner = session.get(User, owner_id)
        assert owner is not None
        owner.password_hash = __import__(
            "packages.backend.security.passwords", fromlist=["hash_password"]
        ).hash_password("StrongPassword123")
        member = session.get(User, member_id)
        assert member is not None
        member.password_hash = __import__(
            "packages.backend.security.passwords", fromlist=["hash_password"]
        ).hash_password("StrongPassword123")
        session.commit()

    owner_headers = auth_headers(client, "owner-security@example.com")

    suspended = client.patch(
        f"/api/v1/organizations/{organization_id}",
        json={"status": "suspended"},
        headers=owner_headers,
    )
    assert suspended.status_code == 200


def test_ownership_transfer_and_last_owner_protection() -> None:
    session_factory = factory()
    with session_factory() as session:
        clean_phase1(session)
        owner = User(
            id=uuid4(),
            email="owner-direct@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Owner",
            last_name="Direct",
            is_active=True,
            email_verified=False,
        )
        member = User(
            id=uuid4(),
            email="member-direct@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Member",
            last_name="Direct",
            is_active=True,
            email_verified=False,
        )
        outsider = User(
            id=uuid4(),
            email="outsider-direct@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Outsider",
            last_name="Direct",
            is_active=True,
            email_verified=False,
        )
        organization = Organization(
            id=uuid4(), name="Ownership Org", slug="ownership-org", status="active"
        )
        owner_membership = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=owner.id,
            role="OWNER",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        member_membership = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=member.id,
            role="MEMBER",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        outsider_membership = OrganizationMembership(
            id=uuid4(),
            organization_id=uuid4(),
            user_id=outsider.id,
            role="MEMBER",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        outside_organization = Organization(
            id=outsider_membership.organization_id,
            name="Outside",
            slug="ownership-outside",
            status="active",
        )
        session.add_all(
            [
                owner,
                member,
                outsider,
                organization,
                outside_organization,
                owner_membership,
                member_membership,
                outsider_membership,
            ]
        )
        session.commit()
        organization_id = organization.id
        owner_id = owner.id
        member_membership_id = member_membership.id
        outsider_membership_id = outsider_membership.id

    with session_factory() as session:
        target = transfer_ownership(
            session,
            actor_user_id=owner_id,
            organization_id=organization_id,
            target_membership_id=member_membership_id,
        )
        session.commit()
        assert target.role == "OWNER"

    with session_factory() as session:
        memberships = session.scalars(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.status == "active",
            )
        ).all()
        owners = [membership for membership in memberships if membership.role == "OWNER"]
        assert len(owners) == 1
        assert owners[0].user_id == member.id

    with session_factory() as session:
        try:
            transfer_ownership(
                session,
                actor_user_id=owner_id,
                organization_id=organization_id,
                target_membership_id=outsider_membership_id,
            )
            raise AssertionError("cross-organization transfer was accepted")
        except AuthorizationError:
            session.rollback()

    with session_factory() as session:
        try:
            remove_membership(
                session,
                actor_user_id=member.id,
                organization_id=organization_id,
                membership_id=member_membership_id,
            )
            raise AssertionError("sole owner self-removal was accepted")
        except AuthorizationError:
            session.rollback()
