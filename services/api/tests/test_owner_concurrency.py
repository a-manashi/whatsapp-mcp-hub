from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from packages.backend.common.config import get_settings
from packages.backend.database.models import (
    AuditLog,
    Organization,
    OrganizationMembership,
    User,
)
from packages.backend.database.session import build_database_url, create_session_factory
from packages.backend.security.exceptions import AuthorizationError, ConflictError, NotFoundError
from packages.backend.security.passwords import hash_password
from packages.backend.use_cases.tenant import (
    demote_membership,
    remove_membership,
    transfer_ownership,
)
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


def test_last_owner_demotion_and_removal_are_rejected() -> None:
    factory = make_factory()
    with factory() as session:
        owner = User(
            id=uuid4(),
            email=f"owner-{uuid4().hex}@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Last",
            last_name="Owner",
            is_active=True,
            email_verified=False,
        )
        member = User(
            id=uuid4(),
            email=f"member-{uuid4().hex}@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Active",
            last_name="Member",
            is_active=True,
            email_verified=False,
        )
        organization = Organization(
            id=uuid4(),
            name="Concurrent Owner Org",
            slug=f"owner-{uuid4().hex[:12]}",
            status="active",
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
        organization_id = organization.id
        owner_id = owner.id
        owner_membership_id = owner_membership.id
        member_membership_id = member_membership.id

    with factory() as session:
        try:
            remove_membership(
                session,
                actor_user_id=owner_id,
                organization_id=organization_id,
                membership_id=owner_membership_id,
            )
            raise AssertionError("last OWNER removal was accepted")
        except AuthorizationError:
            session.rollback()

    with factory() as session:
        actor = session.get(OrganizationMembership, owner_membership_id)
        assert actor is not None
        assert actor.role == "OWNER"
        assert actor.status == "active"

    with factory() as session:
        target = transfer_ownership(
            session,
            actor_user_id=owner_id,
            organization_id=organization_id,
            target_membership_id=member_membership_id,
        )
        session.commit()
        assert target.role == "OWNER"

    with factory() as session:
        owners = session.scalars(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.status == "active",
                OrganizationMembership.role == "OWNER",
            )
        ).all()
        assert len(owners) == 1


def test_last_owner_role_status_change_is_rejected_without_partial_mutation() -> None:
    factory = make_factory()
    with factory() as session:
        owner = User(
            id=uuid4(),
            email=f"last-owner-state-{uuid4().hex}@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Last",
            last_name="Owner",
            is_active=True,
            email_verified=False,
        )
        organization = Organization(
            id=uuid4(),
            name="Last Owner State",
            slug=f"last-state-{uuid4().hex[:12]}",
            status="active",
        )
        owner_membership = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=owner.id,
            role="OWNER",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        session.add_all([owner, organization, owner_membership])
        session.commit()
        organization_id = organization.id
        owner_id = owner.id
        owner_membership_id = owner_membership.id

    with factory() as session:
        for new_role, new_status in (
            ("MEMBER", None),
            ("OWNER", "revoked"),
            ("ADMIN", "suspended"),
            ("OWNER", "inactive"),
        ):
            try:
                demote_membership(
                    session,
                    actor_user_id=owner_id,
                    organization_id=organization_id,
                    membership_id=owner_membership_id,
                    new_role=new_role,
                    new_status=new_status,
                )
                session.commit()
                raise AssertionError("last-owner role/status mutation was accepted")
            except (AuthorizationError, ConflictError):
                session.rollback()

    with factory() as session:
        membership = session.get(OrganizationMembership, owner_membership_id)
        assert membership is not None
        assert membership.role == "OWNER"
        assert membership.status == "active"
        owners = session.scalars(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.status == "active",
                OrganizationMembership.role == "OWNER",
            )
        ).all()
        assert len(owners) == 1


def test_last_owner_demotion_removal_and_concurrent_changes_preserve_owner() -> None:
    factory = make_factory()
    with factory() as session:
        owner = User(
            id=uuid4(),
            email=f"demotion-owner-{uuid4().hex}@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Demotion",
            last_name="Owner",
            is_active=True,
            email_verified=False,
        )
        member = User(
            id=uuid4(),
            email=f"demotion-member-{uuid4().hex}@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Demotion",
            last_name="Member",
            is_active=True,
            email_verified=False,
        )
        organization = Organization(
            id=uuid4(),
            name="Demotion Race",
            slug=f"demotion-{uuid4().hex[:12]}",
            status="active",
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
        organization_id = organization.id
        owner_id = owner.id
        owner_membership_id = owner_membership.id

    with factory() as session:
        try:
            demote_membership(
                session,
                actor_user_id=owner_id,
                organization_id=organization_id,
                membership_id=owner_membership_id,
                new_role="MEMBER",
            )
            raise AssertionError("self-demotion was accepted")
        except AuthorizationError:
            session.rollback()

    with factory() as session:
        try:
            remove_membership(
                session,
                actor_user_id=owner_id,
                organization_id=organization_id,
                membership_id=owner_membership_id,
            )
            raise AssertionError("last-owner removal was accepted")
        except AuthorizationError:
            session.rollback()

    barrier = Barrier(2)

    def demote_last_owner() -> str:
        with factory() as session:
            try:
                barrier.wait(timeout=10)
                demote_membership(
                    session,
                    actor_user_id=owner_id,
                    organization_id=organization_id,
                    membership_id=owner_membership_id,
                    new_role="MEMBER",
                )
                session.commit()
                return "demote-success"
            except (AuthorizationError, ConflictError, NotFoundError):
                session.rollback()
                return "demote-rejected"

    def remove_last_owner() -> str:
        with factory() as session:
            try:
                barrier.wait(timeout=10)
                remove_membership(
                    session,
                    actor_user_id=owner_id,
                    organization_id=organization_id,
                    membership_id=owner_membership_id,
                )
                session.commit()
                return "remove-success"
            except (AuthorizationError, ConflictError, NotFoundError):
                session.rollback()
                return "remove-rejected"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda fn: fn(), [demote_last_owner, remove_last_owner]))

    assert "demote-success" not in results
    assert "remove-success" not in results

    with factory() as session:
        organization = session.get(Organization, organization_id)
        assert organization is not None
        owners = session.scalars(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.status == "active",
                OrganizationMembership.role == "OWNER",
            )
        ).all()
        assert len(owners) == 1
        if organization.status == "active":
            assert owners[0].id == owner_membership_id


def test_concurrent_owner_transfer_and_member_removal_preserve_one_owner() -> None:
    factory = make_factory()
    with factory() as session:
        owner = User(
            id=uuid4(),
            email=f"concurrent-owner-{uuid4().hex}@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Concurrent",
            last_name="Owner",
            is_active=True,
            email_verified=False,
        )
        member_a = User(
            id=uuid4(),
            email=f"member-a-{uuid4().hex}@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Member",
            last_name="A",
            is_active=True,
            email_verified=False,
        )
        member_b = User(
            id=uuid4(),
            email=f"member-b-{uuid4().hex}@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Member",
            last_name="B",
            is_active=True,
            email_verified=False,
        )
        organization = Organization(
            id=uuid4(),
            name="Race Org",
            slug=f"race-{uuid4().hex[:12]}",
            status="active",
        )
        owner_membership = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=owner.id,
            role="OWNER",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        membership_a = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=member_a.id,
            role="MEMBER",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        membership_b = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=member_b.id,
            role="MEMBER",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        session.add_all(
            [
                owner,
                member_a,
                member_b,
                organization,
                owner_membership,
                membership_a,
                membership_b,
            ]
        )
        session.commit()
        organization_id = organization.id
        owner_id = owner.id
        membership_a_id = membership_a.id
        membership_b_id = membership_b.id

    barrier = Barrier(2)

    def transfer_to_a() -> str:
        with factory() as session:
            try:
                barrier.wait(timeout=10)
                transfer_ownership(
                    session,
                    actor_user_id=owner_id,
                    organization_id=organization_id,
                    target_membership_id=membership_a_id,
                )
                session.commit()
                return "transfer-success"
            except (AuthorizationError, ConflictError, NotFoundError):
                session.rollback()
                return "transfer-rejected"

    def remove_b() -> str:
        with factory() as session:
            try:
                barrier.wait(timeout=10)
                remove_membership(
                    session,
                    actor_user_id=owner_id,
                    organization_id=organization_id,
                    membership_id=membership_b_id,
                )
                session.commit()
                return "remove-success"
            except (AuthorizationError, ConflictError, NotFoundError):
                session.rollback()
                return "remove-rejected"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda fn: fn(), [transfer_to_a, remove_b]))

    assert "transfer-success" in results
    assert "remove-success" in results

    with factory() as session:
        owners = session.scalars(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.status == "active",
                OrganizationMembership.role == "OWNER",
            )
        ).all()
        assert len(owners) == 1


def test_http_rejects_demotion_and_suspension_of_last_owner() -> None:
    client = TestClient(create_app())
    owner_email = f"http-owner-{uuid4().hex}@example.com"
    target_email = f"http-target-{uuid4().hex}@example.com"

    for email in (owner_email, target_email):
        registered = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "StrongPassword123",
                "first_name": "HTTP",
                "last_name": "Owner",
            },
        )
        assert registered.status_code == 201

    login = client.post(
        "/api/v1/auth/login",
        json={"email": owner_email, "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    organization = client.post(
        "/api/v1/organizations",
        json={"name": "HTTP Owner Guard", "slug": f"http-owner-{uuid4().hex[:12]}"},
        headers=headers,
    )
    assert organization.status_code == 201
    organization_id = organization.json()["id"]

    membership = client.post(
        f"/api/v1/organizations/{organization_id}/members",
        json={"email": target_email, "role": "MEMBER"},
        headers=headers,
    )
    assert membership.status_code == 201
    membership_id = membership.json()["id"]

    transfer = client.post(
        f"/api/v1/organizations/{organization_id}/transfer-ownership",
        json={"target_membership_id": membership_id},
        headers=headers,
    )
    assert transfer.status_code == 200

    demotion = client.patch(
        f"/api/v1/organizations/{organization_id}/members/{membership_id}",
        json={"role": "MEMBER"},
        headers=headers,
    )
    assert demotion.status_code == 409

    for status in ("suspended", "revoked", "inactive"):
        response = client.patch(
            f"/api/v1/organizations/{organization_id}/members/{membership_id}",
            json={"role": "OWNER", "status": status},
            headers=headers,
        )
        assert response.status_code == 409

    factory = make_factory()
    with factory() as session:
        target = session.get(OrganizationMembership, UUID(membership_id))
        assert target is not None
        assert target.role == "OWNER"
        assert target.status == "active"
        role_change_audits = session.scalar(
            select(func.count(AuditLog.id)).where(
                AuditLog.action == "organization.membership.role_changed",
                AuditLog.target_id == membership_id,
            )
        )
        assert role_change_audits == 0


def test_competing_ownership_transfers_serialize_with_independent_sessions() -> None:
    factory = make_factory()
    with factory() as session:
        owner = User(
            id=uuid4(),
            email=f"compete-owner-{uuid4().hex}@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Compete",
            last_name="Owner",
            is_active=True,
            email_verified=False,
        )
        target_a = User(
            id=uuid4(),
            email=f"compete-a-{uuid4().hex}@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Compete",
            last_name="A",
            is_active=True,
            email_verified=False,
        )
        target_b = User(
            id=uuid4(),
            email=f"compete-b-{uuid4().hex}@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Compete",
            last_name="B",
            is_active=True,
            email_verified=False,
        )
        organization = Organization(
            id=uuid4(),
            name="Competing Transfers",
            slug=f"compete-{uuid4().hex[:12]}",
            status="active",
        )
        owner_membership = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=owner.id,
            role="OWNER",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        membership_a = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=target_a.id,
            role="MEMBER",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        membership_b = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=target_b.id,
            role="MEMBER",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        session.add_all(
            [owner, target_a, target_b, organization, owner_membership, membership_a, membership_b]
        )
        session.commit()
        organization_id = organization.id
        owner_id = owner.id
        membership_ids = (membership_a.id, membership_b.id)

    barrier = Barrier(2)

    def transfer(target_membership_id: UUID) -> str:
        with factory() as session:
            try:
                barrier.wait(timeout=10)
                transfer_ownership(
                    session,
                    actor_user_id=owner_id,
                    organization_id=organization_id,
                    target_membership_id=target_membership_id,
                )
                session.commit()
                return "success"
            except (AuthorizationError, ConflictError, NotFoundError):
                session.rollback()
                return "rejected"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(transfer, membership_ids))

    assert results.count("success") == 1
    assert results.count("rejected") == 1
    with factory() as session:
        owners = session.scalars(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.status == "active",
                OrganizationMembership.role == "OWNER",
            )
        ).all()
        assert len(owners) == 1
        assert owners[0].id in membership_ids
        old_owner = session.get(OrganizationMembership, owner_membership.id)
        assert old_owner is not None and old_owner.role == "ADMIN"


def test_concurrent_valid_transfer_and_member_demotion_preserve_one_owner() -> None:
    factory = make_factory()
    with factory() as session:
        owner = User(
            id=uuid4(),
            email=f"valid-race-owner-{uuid4().hex}@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Valid",
            last_name="Owner",
            is_active=True,
            email_verified=False,
        )
        new_owner = User(
            id=uuid4(),
            email=f"valid-race-target-{uuid4().hex}@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Valid",
            last_name="Target",
            is_active=True,
            email_verified=False,
        )
        other_member = User(
            id=uuid4(),
            email=f"valid-race-member-{uuid4().hex}@example.com",
            password_hash=hash_password("StrongPassword123"),
            first_name="Valid",
            last_name="Member",
            is_active=True,
            email_verified=False,
        )
        organization = Organization(
            id=uuid4(),
            name="Transfer and Demotion",
            slug=f"valid-race-{uuid4().hex[:12]}",
            status="active",
        )
        owner_membership = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=owner.id,
            role="OWNER",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        target_membership = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=new_owner.id,
            role="MEMBER",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        other_membership = OrganizationMembership(
            id=uuid4(),
            organization_id=organization.id,
            user_id=other_member.id,
            role="ADMIN",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        session.add_all(
            [
                owner,
                new_owner,
                other_member,
                organization,
                owner_membership,
                target_membership,
                other_membership,
            ]
        )
        session.commit()
        organization_id = organization.id
        owner_id = owner.id
        target_membership_id = target_membership.id
        other_membership_id = other_membership.id

    barrier = Barrier(2)

    def transfer() -> str:
        with factory() as session:
            try:
                barrier.wait(timeout=10)
                transfer_ownership(
                    session,
                    actor_user_id=owner_id,
                    organization_id=organization_id,
                    target_membership_id=target_membership_id,
                )
                session.commit()
                return "transfer-success"
            except (AuthorizationError, ConflictError, NotFoundError):
                session.rollback()
                return "transfer-rejected"

    def demote_other_member() -> str:
        with factory() as session:
            try:
                barrier.wait(timeout=10)
                demote_membership(
                    session,
                    actor_user_id=owner_id,
                    organization_id=organization_id,
                    membership_id=other_membership_id,
                    new_role="MEMBER",
                )
                session.commit()
                return "demotion-success"
            except (AuthorizationError, ConflictError, NotFoundError):
                session.rollback()
                return "demotion-rejected"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda operation: operation(), [transfer, demote_other_member]))

    assert "transfer-success" in results
    assert "demotion-success" in results
    with factory() as session:
        memberships = session.scalars(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.status == "active",
            )
        ).all()
        owners = [item for item in memberships if item.role == "OWNER"]
        assert len(owners) == 1
        assert owners[0].id == target_membership_id
        member = session.get(OrganizationMembership, other_membership_id)
        assert member is not None and member.role == "MEMBER"


def test_concurrent_competing_owner_demotions_leave_one_owner() -> None:
    factory = make_factory()
    with factory() as session:
        users = [
            User(
                id=uuid4(),
                email=f"demote-race-{index}-{uuid4().hex}@example.com",
                password_hash=hash_password("StrongPassword123"),
                first_name="Race",
                last_name=f"Owner {index}",
                is_active=True,
                email_verified=False,
            )
            for index in range(2)
        ]
        organization = Organization(
            id=uuid4(),
            name="Competing Demotions",
            slug=f"demote-race-{uuid4().hex[:12]}",
            status="active",
        )
        memberships = [
            OrganizationMembership(
                id=uuid4(),
                organization_id=organization.id,
                user_id=user.id,
                role="OWNER",
                status="active",
                joined_at=datetime.now(timezone.utc),
            )
            for user in users
        ]
        session.add_all([*users, organization, *memberships])
        session.commit()
        organization_id = organization.id
        owner_ids = (users[0].id, users[1].id)
        membership_ids = (memberships[0].id, memberships[1].id)

    barrier = Barrier(2)

    def demote(actor_index: int) -> str:
        with factory() as session:
            try:
                barrier.wait(timeout=10)
                demote_membership(
                    session,
                    actor_user_id=owner_ids[actor_index],
                    organization_id=organization_id,
                    membership_id=membership_ids[1 - actor_index],
                    new_role="MEMBER",
                )
                session.commit()
                return "success"
            except (AuthorizationError, ConflictError, NotFoundError):
                session.rollback()
                return "rejected"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(demote, (0, 1)))

    assert results.count("success") == 1
    assert results.count("rejected") == 1
    with factory() as session:
        owners = session.scalars(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.status == "active",
                OrganizationMembership.role == "OWNER",
            )
        ).all()
        assert len(owners) == 1
