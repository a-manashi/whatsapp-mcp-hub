from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select

from packages.backend.common.config import get_settings
from packages.backend.database.models import (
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

    def demote_last_owner() -> str:
        with factory() as session:
            try:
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

    def transfer_to_a() -> str:
        with factory() as session:
            try:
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
