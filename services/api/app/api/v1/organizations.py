from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.backend.database.models import (
    AuthSession,
    Organization,
    OrganizationMembership,
    User,
)
from packages.backend.security.authorization import Permission, Role
from packages.backend.security.exceptions import AuthorizationError, ConflictError, NotFoundError
from packages.backend.security.passwords import normalize_email
from packages.backend.use_cases.tenant import (
    create_organization,
    demote_membership,
    get_active_membership,
    require_permission,
    remove_membership,
    transfer_ownership as transfer_ownership_use_case,
)
from packages.backend.use_cases.audit import write_audit
from services.api.app.dependencies import get_current_user, get_db

router = APIRouter(prefix="/organizations", tags=["organizations"])


class OrganizationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=200)
    slug: str | None = Field(default=None, max_length=100)


class OrganizationResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    status: str
    role: str | None = None


class MemberRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=320)
    role: str = Field(default="MEMBER")


class MemberUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str
    status: str | None = None


class OrganizationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=2, max_length=200)
    slug: str | None = Field(default=None, max_length=100)
    status: str | None = None


class MemberResponse(BaseModel):
    id: UUID
    user_id: UUID
    email: str
    role: str
    status: str


class TransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_membership_id: UUID


def organization_response(
    organization: Organization,
    membership: OrganizationMembership | None = None,
) -> OrganizationResponse:
    return OrganizationResponse(
        id=organization.id,
        name=organization.name,
        slug=organization.slug,
        status=organization.status,
        role=membership.role if membership else None,
    )


@router.post("", status_code=201)
def create(
    payload: OrganizationRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> OrganizationResponse:
    try:
        organization = create_organization(session, user, payload.name, payload.slug)
        write_audit(
            session,
            action="organization.created",
            target_type="organization",
            target_id=organization.id,
            actor_user_id=user.id,
            organization_id=organization.id,
            metadata={"organization_slug": organization.slug, "status": organization.status},
        )
        session.commit()
    except ConflictError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc))
    membership = get_active_membership(session, user.id, organization.id)
    return organization_response(organization, membership)


@router.get("")
def list_organizations(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> list[OrganizationResponse]:
    memberships = session.scalars(
        select(OrganizationMembership).where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.status == "active",
        )
    ).all()
    response: list[OrganizationResponse] = []
    for membership in memberships:
        organization = session.get(Organization, membership.organization_id)
        if organization is not None and organization.status == "active":
            response.append(organization_response(organization, membership))
    return response


@router.get("/{organization_id}")
def organization_details(
    organization_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> OrganizationResponse:
    try:
        membership = get_active_membership(session, user.id, organization_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    organization = session.get(Organization, organization_id)
    if organization is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    return organization_response(organization, membership)


@router.patch("/{organization_id}")
def update_organization(
    organization_id: UUID,
    payload: OrganizationUpdateRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> OrganizationResponse:
    try:
        membership = require_permission(
            session, user.id, organization_id, Permission.UPDATE_ORGANIZATION
        )
    except (NotFoundError, AuthorizationError) as exc:
        raise HTTPException(
            status_code=404 if isinstance(exc, NotFoundError) else 403,
            detail=str(exc),
        )
    organization = session.get(Organization, organization_id)
    if organization is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    if payload.name is not None:
        organization.name = payload.name
    if payload.status is not None:
        if payload.status not in {"active", "suspended"}:
            raise HTTPException(status_code=400, detail="Invalid organization status")
        organization.status = payload.status
    if payload.slug is not None:
        from packages.backend.use_cases.tenant import slugify

        slug = slugify(payload.slug)
        conflict = session.scalar(
            select(Organization).where(
                Organization.slug == slug,
                Organization.id != organization_id,
            )
        )
        if conflict is not None:
            raise HTTPException(status_code=409, detail="Organization slug is already in use")
        organization.slug = slug
    write_audit(
        session,
        action="organization.suspended"
        if organization.status == "suspended"
        else "organization.updated",
        target_type="organization",
        target_id=organization.id,
        actor_user_id=user.id,
        organization_id=organization.id,
        metadata={"status": organization.status, "organization_slug": organization.slug},
    )
    session.commit()
    return organization_response(organization, membership)


@router.post("/{organization_id}/switch")
def switch_organization(
    organization_id: UUID,
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> OrganizationResponse:
    try:
        membership = get_active_membership(session, user.id, organization_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    auth_session_id = getattr(request.state, "auth_session_id", None)
    if auth_session_id is not None:
        auth_session = session.get(AuthSession, auth_session_id)
        if auth_session is not None and auth_session.user_id == user.id:
            auth_session.active_organization_id = organization_id
            session.commit()
    organization = session.get(Organization, organization_id)
    if organization is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    return organization_response(organization, membership)


@router.get("/{organization_id}/members")
def list_members(
    organization_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> list[MemberResponse]:
    try:
        require_permission(session, user.id, organization_id, Permission.VIEW_MEMBERS)
    except (NotFoundError, AuthorizationError) as exc:
        raise HTTPException(
            status_code=404 if isinstance(exc, NotFoundError) else 403, detail=str(exc)
        )
    memberships = session.scalars(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id
        )
    ).all()
    result: list[MemberResponse] = []
    for membership in memberships:
        member = session.get(User, membership.user_id)
        if member is not None:
            result.append(
                MemberResponse(
                    id=membership.id,
                    user_id=member.id,
                    email=member.email,
                    role=membership.role,
                    status=membership.status,
                )
            )
    return result


@router.post("/{organization_id}/members", status_code=201)
def add_member(
    organization_id: UUID,
    payload: MemberRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> MemberResponse:
    try:
        actor = require_permission(session, user.id, organization_id, Permission.MANAGE_MEMBERS)
    except (NotFoundError, AuthorizationError) as exc:
        raise HTTPException(
            status_code=404 if isinstance(exc, NotFoundError) else 403, detail=str(exc)
        )
    if payload.role not in {Role.ADMIN.value, Role.MEMBER.value}:
        raise HTTPException(status_code=400, detail="Invalid organization role")
    if payload.role == Role.ADMIN.value and actor.role != Role.OWNER.value:
        raise HTTPException(status_code=403, detail="Only the owner can assign ADMIN")
    target = session.scalar(select(User).where(User.email == normalize_email(payload.email)))
    if target is None:
        raise HTTPException(status_code=404, detail="Registered user not found")
    existing = session.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == target.id,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="Membership already exists")
    membership = OrganizationMembership(
        id=uuid4(),
        organization_id=organization_id,
        user_id=target.id,
        role=payload.role,
        status="active",
        joined_at=datetime.now(timezone.utc),
    )
    session.add(membership)
    write_audit(
        session,
        action="organization.membership.created",
        target_type="organization_membership",
        target_id=membership.id,
        actor_user_id=user.id,
        organization_id=organization_id,
        metadata={"membership_id": str(membership.id), "role": membership.role},
    )
    session.commit()
    return MemberResponse(
        id=membership.id,
        user_id=target.id,
        email=target.email,
        role=membership.role,
        status=membership.status,
    )


@router.patch("/{organization_id}/members/{membership_id}")
def update_member(
    organization_id: UUID,
    membership_id: UUID,
    payload: MemberUpdateRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> MemberResponse:
    try:
        membership = demote_membership(
            session,
            actor_user_id=user.id,
            organization_id=organization_id,
            membership_id=membership_id,
            new_role=payload.role,
            new_status=payload.status,
        )
        write_audit(
            session,
            action="organization.membership.role_changed",
            target_type="organization_membership",
            target_id=membership.id,
            actor_user_id=user.id,
            organization_id=organization_id,
            metadata={"membership_id": str(membership.id), "role": membership.role},
        )
        session.commit()
    except (NotFoundError, AuthorizationError, ConflictError) as exc:
        raise HTTPException(
            status_code=404
            if isinstance(exc, NotFoundError)
            else 409
            if isinstance(exc, ConflictError)
            else 403,
            detail=str(exc),
        )
    member = session.get(User, membership.user_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Member not found")
    return MemberResponse(
        id=membership.id,
        user_id=member.id,
        email=member.email,
        role=membership.role,
        status=membership.status,
    )


@router.delete("/{organization_id}/members/{membership_id}", status_code=204)
def remove_member(
    organization_id: UUID,
    membership_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> None:
    try:
        remove_membership(
            session,
            actor_user_id=user.id,
            organization_id=organization_id,
            membership_id=membership_id,
        )
        write_audit(
            session,
            action="organization.membership.removed",
            target_type="organization_membership",
            target_id=membership_id,
            actor_user_id=user.id,
            organization_id=organization_id,
            metadata={"membership_id": str(membership_id), "status": "removed"},
        )
        session.commit()
    except (NotFoundError, AuthorizationError, ConflictError) as exc:
        raise HTTPException(
            status_code=404
            if isinstance(exc, NotFoundError)
            else 409
            if isinstance(exc, ConflictError)
            else 403,
            detail=str(exc),
        )


@router.post("/{organization_id}/transfer-ownership")
def transfer_ownership(
    organization_id: UUID,
    payload: TransferRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> MemberResponse:
    try:
        target = transfer_ownership_use_case(
            session,
            actor_user_id=user.id,
            organization_id=organization_id,
            target_membership_id=payload.target_membership_id,
        )
        write_audit(
            session,
            action="organization.ownership.transferred",
            target_type="organization_membership",
            target_id=target.id,
            actor_user_id=user.id,
            organization_id=organization_id,
            metadata={"membership_id": str(target.id), "role": Role.OWNER.value},
        )
        session.commit()
    except (NotFoundError, AuthorizationError, ConflictError) as exc:
        raise HTTPException(
            status_code=404
            if isinstance(exc, NotFoundError)
            else 409
            if isinstance(exc, ConflictError)
            else 403,
            detail=str(exc),
        )
    member = session.get(User, target.user_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Member not found")
    return MemberResponse(
        id=target.id,
        user_id=member.id,
        email=member.email,
        role=target.role,
        status=target.status,
    )
