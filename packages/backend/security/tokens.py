from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID, uuid4

import jwt
from jwt import InvalidAudienceError, InvalidIssuerError, InvalidTokenError

from packages.backend.common.config import Settings


class AccessTokenError(Exception):
    pass


def create_access_token(
    settings: Settings,
    user_id: UUID,
    session_id: UUID,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "sub": str(user_id),
        "sid": str(session_id),
        "jti": str(uuid4()),
        "type": "access",
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.app_secret_key, algorithm="HS256")


def decode_access_token(settings: Settings, credential: str) -> dict[str, object]:
    try:
        claims = jwt.decode(
            credential,
            settings.app_secret_key,
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["sub", "sid", "jti", "exp", "iat", "nbf", "type"]},
        )
    except (InvalidAudienceError, InvalidIssuerError, InvalidTokenError) as exc:
        raise AccessTokenError("Invalid access token") from exc
    if claims.get("type") != "access":
        raise AccessTokenError("Invalid access token type")
    return dict(claims)


def create_refresh_token() -> tuple[str, str]:
    raw = token_urlsafe(48)
    return raw, sha256(raw.encode("ascii")).hexdigest()
