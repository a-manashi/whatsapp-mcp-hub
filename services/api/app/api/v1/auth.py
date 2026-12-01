from datetime import datetime, timezone
from secrets import token_urlsafe
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.backend.database.models import AuthSession, RefreshToken, User
from packages.backend.security.exceptions import AuthenticationError, RefreshTokenReuseError
from packages.backend.use_cases.auth import authenticate_user, register_user
from packages.backend.use_cases.refresh import rotate_refresh_token
from packages.backend.use_cases.audit import write_audit
from services.api.app.core.config import get_settings
from services.api.app.dependencies import enforce_auth_rate_limit, get_current_user, get_db

router = APIRouter(prefix="/auth", tags=["authentication"])


def clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        settings.refresh_cookie_name,
        path="/api/v1/auth",
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite=settings.refresh_cookie_samesite,
    )
    response.delete_cookie(
        settings.csrf_cookie_name,
        path="/",
        httponly=False,
        secure=settings.refresh_cookie_secure,
        samesite=settings.refresh_cookie_samesite,
    )


def validate_auth_origin(request: Request, *, require_origin: bool = False) -> None:
    origin = request.headers.get("Origin")
    if origin is None:
        if require_origin:
            raise HTTPException(status_code=403, detail="Missing origin")
        return
    trusted = {
        item.strip() for item in get_settings().csrf_trusted_origins.split(",") if item.strip()
    }
    if origin not in trusted:
        raise HTTPException(status_code=403, detail="Untrusted origin")


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=128)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=320)
    password: str


class UserResponse(BaseModel):
    id: UUID
    email: str
    first_name: str
    last_name: str
    is_active: bool
    email_verified: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


def safe_user(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        is_active=user.is_active,
        email_verified=user.email_verified,
    )


def set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=raw_token,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite=settings.refresh_cookie_samesite,
        max_age=settings.refresh_token_days * 24 * 60 * 60,
        path="/api/v1/auth",
    )
    response.set_cookie(
        key=get_settings().csrf_cookie_name,
        value=token_urlsafe(32),
        httponly=False,
        secure=get_settings().refresh_cookie_secure,
        samesite=get_settings().refresh_cookie_samesite,
        max_age=get_settings().refresh_token_days * 24 * 60 * 60,
        path="/",
    )


@router.post("/register", status_code=201)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
    _: None = Depends(enforce_auth_rate_limit),
) -> UserResponse:
    settings = get_settings()
    try:
        user = register_user(
            session,
            settings,
            email=payload.email,
            password=payload.password,
            first_name=payload.first_name,
            last_name=payload.last_name,
        )
        write_audit(
            session,
            action="auth.registration",
            target_type="user",
            target_id=user.id,
            actor_user_id=user.id,
            source_ip=request.client.host if request.client else None,
            metadata={"status": "registered"},
        )
        session.commit()
    except AuthenticationError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc))
    return safe_user(user)


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
    _: None = Depends(enforce_auth_rate_limit),
) -> TokenResponse:
    settings = get_settings()
    try:
        user, access, refresh, auth_session = authenticate_user(
            session,
            settings,
            email=payload.email,
            password=payload.password,
        )
        write_audit(
            session,
            action="auth.login.success",
            target_type="auth_session",
            target_id=auth_session.id,
            actor_user_id=user.id,
            source_ip=request.client.host if request.client else None,
            metadata={"status": "success"},
        )
        session.commit()
    except AuthenticationError:
        session.rollback()
        write_audit(
            session,
            action="auth.login.failure",
            target_type="user",
            target_id=None,
            source_ip=request.client.host if request.client else None,
            metadata={"status": "failure"},
        )
        session.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password")
    set_refresh_cookie(response, refresh)
    return TokenResponse(
        access_token=access,
        expires_in=settings.access_token_minutes * 60,
        user=safe_user(user),
    )


@router.post("/refresh")
def refresh(
    response: Response,
    request: Request,
    session: Session = Depends(get_db),
    _: None = Depends(enforce_auth_rate_limit),
) -> TokenResponse:
    validate_auth_origin(request, require_origin=True)
    refresh_cookie = request.cookies.get(get_settings().refresh_cookie_name)
    csrf = request.cookies.get(get_settings().csrf_cookie_name)
    if csrf is None or request.headers.get("X-CSRF-Token") != csrf:
        clear_auth_cookies(response)
        raise HTTPException(status_code=403, detail="CSRF validation failed")
    if not refresh_cookie:
        clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Refresh session required")
    settings = get_settings()
    try:
        user, access, raw_next, auth_session = rotate_refresh_token(
            session, settings, refresh_cookie
        )
        session.commit()
    except RefreshTokenReuseError as exc:
        clear_auth_cookies(response)
        write_audit(
            session,
            action="auth.refresh.reuse",
            target_type="refresh_token",
            target_id=exc.refresh_token_id,
            actor_user_id=exc.user_id,
            organization_id=exc.organization_id,
            source_ip=request.client.host if request.client else None,
            metadata={
                "session_id": str(exc.session_id),
                "status": "family_revoked",
            },
        )
        session.commit()
        raise HTTPException(status_code=401, detail=str(exc))
    except AuthenticationError as exc:
        session.rollback()
        clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail=str(exc))
    set_refresh_cookie(response, raw_next)
    return TokenResponse(
        access_token=access,
        expires_in=settings.access_token_minutes * 60,
        user=safe_user(user),
    )


@router.post("/logout")
def logout(
    response: Response,
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> dict[str, bool]:
    validate_auth_origin(request, require_origin=True)
    csrf = request.cookies.get(get_settings().csrf_cookie_name)
    if csrf is None or request.headers.get("X-CSRF-Token") != csrf:
        clear_auth_cookies(response)
        raise HTTPException(status_code=403, detail="CSRF validation failed")
    auth_session_id = getattr(request.state, "auth_session_id", None)
    auth_session = session.get(AuthSession, auth_session_id) if auth_session_id else None
    if auth_session is not None and auth_session.user_id == user.id:
        auth_session.revoked_at = datetime.now(timezone.utc)
        write_audit(
            session,
            action="auth.logout",
            target_type="auth_session",
            target_id=auth_session.id,
            actor_user_id=user.id,
            source_ip=request.client.host if request.client else None,
            metadata={"session_id": str(auth_session.id), "status": "revoked"},
        )
    for token in session.scalars(
        select(RefreshToken)
        .join(AuthSession)
        .where(
            AuthSession.id == auth_session_id,
            RefreshToken.revoked_at.is_(None),
        )
    ):
        token.revoked_at = datetime.now(timezone.utc)
    session.commit()
    clear_auth_cookies(response)
    return {"logged_out": True}


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> UserResponse:
    return safe_user(user)


@router.get("/sessions")
def sessions(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> list[dict[str, object]]:
    records = session.scalars(select(AuthSession).where(AuthSession.user_id == user.id)).all()
    return [
        {
            "id": record.id,
            "active_organization_id": record.active_organization_id,
            "revoked": record.revoked_at is not None,
            "expires_at": record.expires_at,
            "created_at": record.created_at,
        }
        for record in records
    ]


@router.delete("/sessions/{session_id}", status_code=204)
def revoke_session(
    session_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> Response:
    record = session.get(AuthSession, session_id)
    if record is None or record.user_id != user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    record.revoked_at = datetime.now(timezone.utc)
    write_audit(
        session,
        action="auth.session.revoked",
        target_type="auth_session",
        target_id=record.id,
        actor_user_id=user.id,
        source_ip=None,
        metadata={"session_id": str(record.id), "status": "revoked"},
    )
    for token in session.scalars(
        select(RefreshToken).where(
            RefreshToken.session_id == record.id,
            RefreshToken.revoked_at.is_(None),
        )
    ):
        token.revoked_at = datetime.now(timezone.utc)
    session.commit()
    return Response(status_code=204)
