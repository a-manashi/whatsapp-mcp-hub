from uuid import UUID

from packages.backend.common.exceptions import ApplicationError


class AuthenticationError(ApplicationError):
    pass


class RefreshTokenReuseError(AuthenticationError):
    def __init__(
        self,
        *,
        session_id: UUID,
        user_id: UUID,
        refresh_token_id: UUID,
        organization_id: UUID | None,
    ) -> None:
        super().__init__("Refresh token reuse detected")
        self.session_id = session_id
        self.user_id = user_id
        self.refresh_token_id = refresh_token_id
        self.organization_id = organization_id


class AuthorizationError(ApplicationError):
    pass


class NotFoundError(ApplicationError):
    pass


class ConflictError(ApplicationError):
    pass


class ValidationError(ApplicationError):
    pass
