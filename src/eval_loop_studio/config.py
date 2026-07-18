"""Typed server configuration."""

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, ClassVar, Final, Literal, Self, assert_never, override

from pydantic import Field, SecretStr, StrictStr, model_validator
from pydantic_core import PydanticCustomError
from pydantic_settings import BaseSettings, SettingsConfigDict

type AppMode = Literal["demo", "openai"]
type OpenAIModelName = Annotated[StrictStr, Field(min_length=1, max_length=100)]

_STARTUP_ERROR_MESSAGE: Final = "Server runtime configuration is invalid"
_OPENAI_ERROR_CODE: Final = "openai_configuration"
_OPENAI_ERROR_MESSAGE: Final = "openai runtime is not configured"


@dataclass(frozen=True, slots=True)
class StartupConfigurationError(RuntimeError):
    """Report invalid startup settings without including their values."""

    @override
    def __str__(self) -> str:
        """Return the fixed secret-free public diagnostic."""
        return _STARTUP_ERROR_MESSAGE


class AppSettings(BaseSettings):
    """Server-owned settings accepted by the application factory."""

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="EVAL_LOOP_",
        extra="forbid",
        frozen=True,
        strict=True,
    )

    mode: AppMode = "demo"
    db_path: Path = Path("var/eval-loop-studio.sqlite3")
    openai_model: OpenAIModelName | None = None
    openai_api_key: SecretStr | None = Field(
        default=None,
        validation_alias="OPENAI_API_KEY",
    )

    @model_validator(mode="after")
    def require_openai_credentials(self) -> Self:
        """Reject incomplete provider configuration without exposing its values."""
        match self.mode:
            case "demo":
                return self
            case "openai":
                key_missing = (
                    self.openai_api_key is None
                    or not self.openai_api_key.get_secret_value().strip()
                )
                model_missing = (
                    self.openai_model is None or not self.openai_model.strip()
                )
                if key_missing or model_missing:
                    raise PydanticCustomError(
                        _OPENAI_ERROR_CODE,
                        _OPENAI_ERROR_MESSAGE,
                    )
                return self
            case unreachable:
                assert_never(unreachable)
