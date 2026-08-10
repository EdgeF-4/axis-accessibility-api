"""Configuration fail-closed behavior."""

from __future__ import annotations

import pytest
from pydantic import SecretStr, ValidationError

from axis.config import Settings


def test_development_mode_keeps_local_defaults() -> None:
    assert Settings(_env_file=None).env == "development"


def test_production_rejects_short_signing_material() -> None:
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(
            _env_file=None,
            env="production",
            jwt_secret=SecretStr("too-short"),
        )


def test_production_accepts_runtime_signing_material() -> None:
    settings = Settings(
        _env_file=None,
        env="production",
        jwt_secret=SecretStr("s" * 48),
    )
    assert settings.env == "production"
