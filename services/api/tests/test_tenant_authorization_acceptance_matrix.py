from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from packages.backend.common.config import get_settings
from packages.backend.database.models import (
    AuthSession,
    Organization,
    OrganizationMembership,
    User,
)
from packages.backend.database.session import build_database_url, create_session_factory
from packages.backend.security.tokens import create_access_token
from packages.backend.security.passwords import hash_password
from services.api.app.main import create_app


ENDPOINTS = (
    "detail",
    "members",
    "organization_update",
    "organization_suspend",
    "switch",
    "membership_create",
    "membership_remove",
    "membership_role_update",
    "ownership_transfer",
)
ROLES = ("OWNER", "ADMIN", "MEMBER", "NON_MEMBER")
MEMBERSHIP_STATES = ("active", "suspended", "revoked", "inactive", "invited")
ROLE_STATE_CASES = [(role, state) for role in ROLES[:3] for state in MEMBERSHIP_STATES] + [
    ("NON_MEMBER", "none")
]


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


def create_user(email: str) -> User:
    return User(
        id=uuid4(),
        email=email,
        password_hash=hash_password("StrongPassword123"),
        first_name="Acceptance",
        last_name="Matrix",
        is_active=True,
        email_verified=False,
    )


def seed_scenario(
    *,
    role: str,
    membership_status: str,
    organization_status: str = "active",
    target_status: str = "active",
) -> dict[str, object]:
    settings = get_settings()
    session_factory = factory()
    actor = create_user(f"matrix-actor-{uuid4().hex}@example.com")
    target = create_user(f"matrix-target-{uuid4().hex}@example.com")
    added_user = create_user(f"matrix-added-{uuid4().hex}@example.com")
    organization = Organization(
        id=uuid4(),
        name="Acceptance Matrix",
        slug=f"acceptance-{uuid4().hex[:16]}",
        status=organization_status,
    )
    target_membership = OrganizationMembership(
        id=uuid4(),
        organization_id=organization.id,
        user_id=target.id,
        role="MEMBER",
        status=target_status,
        joined_at=datetime.now(timezone.utc),
    )
    memberships = [target_membership]
    actor_membership = None
    if role != "NON_MEMBER":
        actor_membership = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=actor.id,
            role=role,
            status=membership_status,
            joined_at=datetime.now(timezone.utc),
        )
        memberships.append(actor_membership)
    auth_session = AuthSession(
        id=uuid4(),
        user_id=actor.id,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )
    with session_factory() as session:
        session.add_all([actor, target, added_user, organization])
        session.flush()
        session.add_all([*memberships, auth_session])
        session.commit()
    token = create_access_token(settings, actor.id, auth_session.id)
    return {
        "factory": session_factory,
        "actor_id": actor.id,
        "target_id": target.id,
        "target_email": target.email,
        "added_email": added_user.email,
        "organization_id": organization.id,
        "membership_id": target_membership.id,
        "actor_membership_id": actor_membership.id if actor_membership else None,
        "auth_session_id": auth_session.id,
        "token": token,
    }


def request_endpoint(
    client: TestClient,
    endpoint: str,
    organization_id: str,
    membership_id: str,
    *,
    target_email: str,
    added_email: str,
    headers: dict[str, str],
    actor_role: str,
):
    if endpoint == "detail":
        return client.get(f"/api/v1/organizations/{organization_id}", headers=headers)
    if endpoint == "members":
        return client.get(f"/api/v1/organizations/{organization_id}/members", headers=headers)
    if endpoint == "organization_update":
        return client.patch(
            f"/api/v1/organizations/{organization_id}",
            json={"name": "Updated by matrix"},
            headers=headers,
        )
    if endpoint == "organization_suspend":
        return client.patch(
            f"/api/v1/organizations/{organization_id}",
            json={"status": "suspended"},
            headers=headers,
        )
    if endpoint == "switch":
        return client.post(f"/api/v1/organizations/{organization_id}/switch", headers=headers)
    if endpoint == "membership_create":
        return client.post(
            f"/api/v1/organizations/{organization_id}/members",
            json={"email": added_email, "role": "MEMBER"},
            headers=headers,
        )
    if endpoint == "membership_remove":
        return client.delete(
            f"/api/v1/organizations/{organization_id}/members/{membership_id}",
            headers=headers,
        )
    if endpoint == "membership_role_update":
        role = "ADMIN" if actor_role == "OWNER" else "MEMBER"
        return client.patch(
            f"/api/v1/organizations/{organization_id}/members/{membership_id}",
            json={"role": role},
            headers=headers,
        )
    if endpoint == "ownership_transfer":
        return client.post(
            f"/api/v1/organizations/{organization_id}/transfer-ownership",
            json={"target_membership_id": membership_id},
            headers=headers,
        )
    raise AssertionError(f"Unknown endpoint matrix key: {endpoint}")


def expected_status(endpoint: str, role: str, membership_status: str) -> int:
    if role == "NON_MEMBER":
        return (
            403
            if endpoint
            in {
                "membership_remove",
                "membership_role_update",
                "ownership_transfer",
            }
            else 404
        )
    if membership_status != "active":
        return (
            403
            if endpoint
            in {
                "membership_remove",
                "membership_role_update",
                "ownership_transfer",
            }
            else 404
        )
    if endpoint in {"detail", "members", "switch"}:
        return 200
    if endpoint in {"organization_update", "organization_suspend"}:
        return 200 if role in {"OWNER", "ADMIN"} else 403
    if endpoint in {"membership_create", "membership_remove", "membership_role_update"}:
        return {
            "OWNER": 201
            if endpoint == "membership_create"
            else 204
            if endpoint == "membership_remove"
            else 200,
            "ADMIN": 201
            if endpoint == "membership_create"
            else 204
            if endpoint == "membership_remove"
            else 200,
            "MEMBER": 403,
        }[role]
    if endpoint == "ownership_transfer":
        return 200 if role == "OWNER" else 403
    raise AssertionError(f"Unknown endpoint matrix key: {endpoint}")


def snapshot(factory_, organization_id, membership_id, auth_session_id) -> tuple[object, ...]:
    with factory_() as session:
        organization = session.get(Organization, organization_id)
        membership = session.get(OrganizationMembership, membership_id)
        member_count = session.scalar(
            select(func.count())
            .select_from(OrganizationMembership)
            .where(OrganizationMembership.organization_id == organization_id)
        )
        auth_session = session.get(AuthSession, auth_session_id)
        assert organization is not None
        assert auth_session is not None
        return (
            organization.name,
            organization.status,
            membership.role if membership is not None else None,
            membership.status if membership is not None else None,
            member_count,
            auth_session.active_organization_id,
        )


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize(("role", "membership_status"), ROLE_STATE_CASES)
def test_tenant_endpoint_role_and_membership_state_matrix(
    endpoint: str, role: str, membership_status: str
) -> None:
    data = seed_scenario(role=role, membership_status=membership_status)
    client = TestClient(create_app())
    organization_id = str(data["organization_id"])
    membership_id = str(data["membership_id"])
    headers = {
        "Authorization": f"Bearer {data['token']}",
    }
    before = snapshot(
        data["factory"],
        data["organization_id"],
        data["membership_id"],
        data["auth_session_id"],
    )
    response = request_endpoint(
        client,
        endpoint,
        organization_id,
        membership_id,
        target_email=str(data["target_email"]),
        added_email=str(data["added_email"]),
        headers=headers,
        actor_role=role,
    )
    expected = expected_status(endpoint, role, membership_status)
    assert response.status_code == expected, (endpoint, role, membership_status, response.text)
    after = snapshot(
        data["factory"],
        data["organization_id"],
        data["membership_id"],
        data["auth_session_id"],
    )
    if expected in {403, 404}:
        assert after == before
    elif endpoint == "organization_update":
        assert after[0] == "Updated by matrix"
    elif endpoint == "organization_suspend":
        assert after[1] == "suspended"
    elif endpoint == "membership_create":
        assert after[4] == before[4] + 1
    elif endpoint == "membership_remove":
        assert after[4] == before[4] - 1
    elif endpoint == "membership_role_update" and role == "OWNER":
        assert after[2] == "ADMIN"
    elif endpoint == "ownership_transfer":
        with data["factory"]() as session:
            target = session.get(OrganizationMembership, data["membership_id"])
            actor_membership = session.scalar(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == data["organization_id"],
                    OrganizationMembership.user_id == data["actor_id"],
                )
            )
            assert target is not None and target.role == "OWNER"
            assert actor_membership is not None and actor_membership.role == "ADMIN"


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize("role", ROLES)
def test_tenant_endpoints_reject_non_active_organizations(endpoint: str, role: str) -> None:
    organization_status = "suspended"
    data = seed_scenario(
        role=role,
        membership_status="active" if role != "NON_MEMBER" else "none",
        organization_status=organization_status,
    )
    client = TestClient(create_app())
    response = request_endpoint(
        client,
        endpoint,
        str(data["organization_id"]),
        str(data["membership_id"]),
        target_email=str(data["target_email"]),
        added_email=str(data["added_email"]),
        headers={"Authorization": f"Bearer {data['token']}"},
        actor_role="OWNER",
    )
    assert response.status_code == 404, (endpoint, organization_status, response.text)


def test_organization_deactivated_status_is_rejected_as_unsupported() -> None:
    data = seed_scenario(role="OWNER", membership_status="active")
    client = TestClient(create_app())
    before = snapshot(
        data["factory"],
        data["organization_id"],
        data["membership_id"],
        data["auth_session_id"],
    )
    response = client.patch(
        f"/api/v1/organizations/{data['organization_id']}",
        json={"status": "deactivated"},
        headers={"Authorization": f"Bearer {data['token']}"},
    )
    assert response.status_code == 400
    after = snapshot(
        data["factory"],
        data["organization_id"],
        data["membership_id"],
        data["auth_session_id"],
    )
    assert after == before


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize("actor_role", ["OWNER", "ADMIN", "MEMBER"])
def test_tenant_endpoint_cross_organization_identifiers_are_denied(
    endpoint: str, actor_role: str
) -> None:
    data = seed_scenario(role=actor_role, membership_status="active")
    foreign = seed_scenario(role="OWNER", membership_status="active")
    client = TestClient(create_app())
    before = snapshot(
        foreign["factory"],
        foreign["organization_id"],
        foreign["membership_id"],
        foreign["auth_session_id"],
    )
    response = request_endpoint(
        client,
        endpoint,
        str(foreign["organization_id"]),
        str(foreign["membership_id"]),
        target_email=str(foreign["target_email"]),
        added_email=str(foreign["added_email"]),
        headers={"Authorization": f"Bearer {data['token']}"},
        actor_role=actor_role,
    )
    assert response.status_code in {403, 404}, (endpoint, response.text)
    after = snapshot(
        foreign["factory"],
        foreign["organization_id"],
        foreign["membership_id"],
        foreign["auth_session_id"],
    )
    assert after == before


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_tenant_endpoints_require_authentication(endpoint: str) -> None:
    data = seed_scenario(role="OWNER", membership_status="active")
    response = request_endpoint(
        TestClient(create_app()),
        endpoint,
        str(data["organization_id"]),
        str(data["membership_id"]),
        target_email=str(data["target_email"]),
        added_email=str(data["added_email"]),
        headers={},
        actor_role="OWNER",
    )
    assert response.status_code == 401, (endpoint, response.text)


def test_same_user_admin_and_member_roles_are_resolved_per_organization() -> None:
    settings = get_settings()
    session_factory = factory()
    user = create_user(f"same-user-matrix-{uuid4().hex}@example.com")
    org_admin = Organization(
        id=uuid4(), name="Admin Tenant", slug=f"admin-tenant-{uuid4().hex[:12]}", status="active"
    )
    org_member = Organization(
        id=uuid4(), name="Member Tenant", slug=f"member-tenant-{uuid4().hex[:12]}", status="active"
    )
    session = AuthSession(
        id=uuid4(), user_id=user.id, expires_at=datetime.now(timezone.utc) + timedelta(hours=1)
    )
    with session_factory() as db:
        db.add_all([user, org_admin, org_member])
        db.flush()
        db.add(session)
        db.add_all(
            [
                OrganizationMembership(
                    id=uuid4(),
                    organization_id=org_admin.id,
                    user_id=user.id,
                    role="ADMIN",
                    status="active",
                    joined_at=datetime.now(timezone.utc),
                ),
                OrganizationMembership(
                    id=uuid4(),
                    organization_id=org_member.id,
                    user_id=user.id,
                    role="MEMBER",
                    status="active",
                    joined_at=datetime.now(timezone.utc),
                ),
            ]
        )
        db.commit()
    headers = {"Authorization": f"Bearer {create_access_token(settings, user.id, session.id)}"}
    client = TestClient(create_app())
    admin_update = client.patch(
        f"/api/v1/organizations/{org_admin.id}", json={"name": "Admin Updated"}, headers=headers
    )
    member_update = client.patch(
        f"/api/v1/organizations/{org_member.id}", json={"name": "Member Hijack"}, headers=headers
    )
    assert admin_update.status_code == 200
    assert member_update.status_code == 403
    with session_factory() as db:
        member_org = db.get(Organization, org_member.id)
        assert member_org is not None and member_org.name == "Member Tenant"


@pytest.mark.parametrize(("role", "membership_status"), ROLE_STATE_CASES)
def test_organization_collection_visibility_and_creation(role: str, membership_status: str) -> None:
    data = seed_scenario(role=role, membership_status=membership_status)
    headers = {"Authorization": f"Bearer {data['token']}"}
    client = TestClient(create_app())

    listed = client.get("/api/v1/organizations", headers=headers)
    assert listed.status_code == 200
    visible_ids = {item["id"] for item in listed.json()}
    if role != "NON_MEMBER" and membership_status == "active":
        assert str(data["organization_id"]) in visible_ids
    else:
        assert str(data["organization_id"]) not in visible_ids

    created = client.post(
        "/api/v1/organizations",
        json={"name": "Created through collection", "slug": f"collection-{uuid4().hex[:12]}"},
        headers=headers,
    )
    assert created.status_code == 201
    assert created.json()["role"] == "OWNER"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/v1/organizations", None),
        ("POST", "/api/v1/organizations", {"name": "Anonymous Org"}),
    ],
)
def test_organization_collection_requires_authentication(
    method: str, path: str, body: dict[str, str] | None
) -> None:
    response = TestClient(create_app()).request(method, path, json=body)
    assert response.status_code == 401


@pytest.mark.parametrize("role", ["OWNER", "ADMIN", "MEMBER"])
def test_admin_assignment_is_owner_only(role: str) -> None:
    data = seed_scenario(role=role, membership_status="active")
    before = snapshot(
        data["factory"],
        data["organization_id"],
        data["membership_id"],
        data["auth_session_id"],
    )
    response = TestClient(create_app()).post(
        f"/api/v1/organizations/{data['organization_id']}/members",
        json={"email": data["added_email"], "role": "ADMIN"},
        headers={"Authorization": f"Bearer {data['token']}"},
    )
    assert response.status_code == (201 if role == "OWNER" else 403)
    after = snapshot(
        data["factory"],
        data["organization_id"],
        data["membership_id"],
        data["auth_session_id"],
    )
    if role == "OWNER":
        assert after[4] == before[4] + 1
    else:
        assert after == before


def test_member_cannot_escalate_or_deactivate_own_membership() -> None:
    data = seed_scenario(role="MEMBER", membership_status="active")
    actor_membership_id = data["actor_membership_id"]
    assert actor_membership_id is not None
    before = snapshot(
        data["factory"],
        data["organization_id"],
        actor_membership_id,
        data["auth_session_id"],
    )
    client = TestClient(create_app())
    for payload in (
        {"role": "ADMIN"},
        {"role": "MEMBER", "status": "inactive"},
        {"role": "MEMBER", "status": "suspended"},
    ):
        response = client.patch(
            f"/api/v1/organizations/{data['organization_id']}/members/{actor_membership_id}",
            json=payload,
            headers={"Authorization": f"Bearer {data['token']}"},
        )
        assert response.status_code == 403
        assert (
            snapshot(
                data["factory"],
                data["organization_id"],
                actor_membership_id,
                data["auth_session_id"],
            )
            == before
        )


@pytest.mark.parametrize("endpoint", ["membership_remove", "membership_role_update"])
@pytest.mark.parametrize("actor_role", ["OWNER", "ADMIN", "MEMBER"])
@pytest.mark.parametrize("target_status", MEMBERSHIP_STATES)
def test_member_mutations_cover_target_membership_states(
    endpoint: str, actor_role: str, target_status: str
) -> None:
    data = seed_scenario(
        role=actor_role,
        membership_status="active",
        target_status=target_status,
    )
    before = snapshot(
        data["factory"],
        data["organization_id"],
        data["membership_id"],
        data["auth_session_id"],
    )
    response = request_endpoint(
        TestClient(create_app()),
        endpoint,
        str(data["organization_id"]),
        str(data["membership_id"]),
        target_email=str(data["target_email"]),
        added_email=str(data["added_email"]),
        headers={"Authorization": f"Bearer {data['token']}"},
        actor_role=actor_role,
    )
    expected = 403 if actor_role == "MEMBER" else 204 if endpoint == "membership_remove" else 200
    assert response.status_code == expected, (endpoint, actor_role, target_status, response.text)
    after = snapshot(
        data["factory"],
        data["organization_id"],
        data["membership_id"],
        data["auth_session_id"],
    )
    if expected == 403:
        assert after == before
    elif endpoint == "membership_remove":
        assert after[4] == before[4] - 1
    else:
        assert after[2] == ("ADMIN" if actor_role == "OWNER" else "MEMBER")


@pytest.mark.parametrize("target_status", MEMBERSHIP_STATES)
def test_ownership_transfer_requires_an_active_target(target_status: str) -> None:
    data = seed_scenario(
        role="OWNER",
        membership_status="active",
        target_status=target_status,
    )
    before = snapshot(
        data["factory"],
        data["organization_id"],
        data["membership_id"],
        data["auth_session_id"],
    )
    response = request_endpoint(
        TestClient(create_app()),
        "ownership_transfer",
        str(data["organization_id"]),
        str(data["membership_id"]),
        target_email=str(data["target_email"]),
        added_email=str(data["added_email"]),
        headers={"Authorization": f"Bearer {data['token']}"},
        actor_role="OWNER",
    )
    assert response.status_code == (200 if target_status == "active" else 404)
    after = snapshot(
        data["factory"],
        data["organization_id"],
        data["membership_id"],
        data["auth_session_id"],
    )
    if target_status == "active":
        assert after[2] == "OWNER"
    else:
        assert after == before
