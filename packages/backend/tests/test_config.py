import pytest
from pydantic import ValidationError

from packages.backend.common.config import Settings


def test_wildcard_cors_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(api_cors_origins="*")


def test_production_requires_configured_secret_and_debug_off() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="production", app_debug=False)

    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            app_debug=True,
            app_secret_key="not-the-development-secret-and-long-enough",
        )
