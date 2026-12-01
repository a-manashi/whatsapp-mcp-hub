from datetime import datetime, timezone
from re import sub
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.backend.database.models import Organization, OrganizationMembership, User
from packages.backend.security.authorization import Permission, Role, has_permission
from packages.backend.security.exceptions import AuthorizationError, ConflictError, NotFoundError


def slugify(name: str) -> str:
    return sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:100]


def create_organization(
    session: Session, owner: User, name: str, slug: str | None = None
) -> Organization:
    normalized_slug = slugify(slug or name)
    if not normalized_slug:
        raise ConflictError("Organization slug is invalid")
    if session.scalar(select(Organization).where(Organization.slug == normalized_slug)):
        raise ConflictError("Organization slug is already in use")
    organization = Organization(
        id=uuid4(), name=name.strip(), slug=normalized_slug, status="active"
    )
    membership = OrganizationMembership(
        id=uuid4(),
        organization=organization,
        user=owner,
        organization_id=organization.id,
        user_id=owner.id,
        role=Role.OWNER.value,
        status="active",
        joined_at=datetime.now(timezone.utc),
    )
    session.add_all([organization, membership])
    session.flush()
    return organization


def get_active_membership(
    session: Session, user_id: UUID, organization_id: UUID
) -> OrganizationMembership:
    membership = session.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == user_id,
            OrganizationMembership.status == "active",
        )
    )
    if membership is None:
        raise NotFoundError("Organization not found")
    organization = session.get(Organization, organization_id)
    if organization is None or organization.status != "active":
        raise NotFoundError("Organization not found")
    return membership


def require_permission(
    session: Session,
    user_id: UUID,
    organization_id: UUID,
    permission: Permission,
) -> OrganizationMembership:
    membership = get_active_membership(session, user_id, organization_id)
    if not has_permission(membership.role, permission):
        raise AuthorizationError("Insufficient organization permission")
    return membership


def transfer_ownership(
    session: Session,
    *,
    actor_user_id: UUID,
    organization_id: UUID,
    target_membership_id: UUID,
) -> OrganizationMembership:
    organization = session.scalar(
        select(Organization).where(Organization.id == organization_id).with_for_update()
    )
    if organization is None or organization.status != "active":
        raise NotFoundError("Organization not found")
    memberships = list(
        session.scalars(
            select(OrganizationMembership)
            .where(OrganizationMembership.organization_id == organization_id)
            .with_for_update()
        )
    )
    actor = next(
        (
            membership
            for membership in memberships
            if membership.user_id == actor_user_id and membership.status == "active"
        ),
        None,
    )
    if actor is None or actor.role != Role.OWNER.value:
        raise AuthorizationError("Only the owner can transfer ownership")
    target = next(
        (membership for membership in memberships if membership.id == target_membership_id),
        None,
    )
    if (
        target is None
        or target.status != "active"
        or target.organization_id != organization_id
        or target.user_id == actor_user_id
    ):
        raise NotFoundError("Active target member not found")
    active_owners = [
        membership
        for membership in memberships
        if membership.status == "active" and membership.role == Role.OWNER.value
    ]
    if len(active_owners) != 1 or active_owners[0].id != actor.id:
        raise ConflictError("Organization ownership state is invalid")
    actor.role = Role.ADMIN.value
    target.role = Role.OWNER.value
    session.flush()
    return target


def remove_membership(
    session: Session,
    *,
    actor_user_id: UUID,
    organization_id: UUID,
    membership_id: UUID,
) -> None:
    organization = session.scalar(
        select(Organization).where(Organization.id == organization_id).with_for_update()
    )
    if organization is None or organization.status != "active":
        raise NotFoundError("Organization not found")
    memberships = list(
        session.scalars(
            select(OrganizationMembership)
            .where(OrganizationMembership.organization_id == organization_id)
            .with_for_update()
        )
    )
    actor = next(
        (
            membership
            for membership in memberships
            if membership.user_id == actor_user_id and membership.status == "active"
        ),
        None,
    )
    if actor is None or not has_permission(actor.role, Permission.MANAGE_MEMBERS):
        raise AuthorizationError("Insufficient organization permission")
    target = next(
        (membership for membership in memberships if membership.id == membership_id),
        None,
    )
    if target is None or target.organization_id != organization_id:
        raise NotFoundError("Membership not found")
    if target.user_id == actor_user_id:
        raise AuthorizationError("Use a dedicated leave flow")
    if target.status == "active" and target.role == Role.OWNER.value:
        active_owners = [
            membership
            for membership in memberships
            if membership.status == "active" and membership.role == Role.OWNER.value
        ]
        if len(active_owners) <= 1:
            raise ConflictError("The organization must have an active owner")
    session.delete(target)


def demote_membership(
    session: Session,
    *,
    actor_user_id: UUID,
    organization_id: UUID,
    membership_id: UUID,
    new_role: str,
    new_status: str | None = None,
) -> OrganizationMembership:
    organization = session.scalar(
        select(Organization).where(Organization.id == organization_id).with_for_update()
    )
    if organization is None or organization.status != "active":
        raise NotFoundError("Organization not found")
    memberships = list(
        session.scalars(
            select(OrganizationMembership)
            .where(OrganizationMembership.organization_id == organization_id)
            .with_for_update()
        )
    )
    actor = next(
        (
            membership
            for membership in memberships
            if membership.user_id == actor_user_id and membership.status == "active"
        ),
        None,
    )
    if actor is None or not has_permission(actor.role, Permission.MANAGE_MEMBERS):
        raise AuthorizationError("Insufficient organization permission")
    target = next(
        (membership for membership in memberships if membership.id == membership_id),
        None,
    )
    if target is None or target.organization_id != organization_id:
        raise NotFoundError("Membership not found")
    if target.user_id == actor_user_id:
        raise AuthorizationError("Users cannot demote their own membership")
    if new_role not in {Role.ADMIN.value, Role.MEMBER.value}:
        raise ConflictError("Invalid organization role")
    if new_status not in {None, "active", "revoked", "suspended", "inactive"}:
        raise ConflictError("Invalid membership status")
    becomes_inactive = new_status in {"revoked", "suspended", "inactive"}
    if target.role == Role.OWNER.value:
        active_owners = [
            membership
            for membership in memberships
            if membership.status == "active" and membership.role == Role.OWNER.value
        ]
        if becomes_inactive and len(active_owners) <= 1:
            raise ConflictError("The organization must have an active owner")
        if new_role != Role.OWNER.value and len(active_owners) <= 1:
            raise ConflictError("The organization must have an active owner")
        if actor.role != Role.OWNER.value:
            raise AuthorizationError("Only the owner can demote the owner")
    if new_role == Role.ADMIN.value and actor.role != Role.OWNER.value:
        raise AuthorizationError("Only the owner can assign ADMIN")
    target.role = new_role
    if new_status is not None:
        target.status = new_status
    session.flush()
    return target
