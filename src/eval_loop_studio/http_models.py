"""Strict JSON boundary models for the local HTTP API."""

from typing import Annotated, Final, Literal, assert_never

from pydantic import BeforeValidator, Field, StrictInt, StrictStr
from pydantic_core import PydanticCustomError

from eval_loop_studio.domain import FrozenModel

_CANONICAL_INTEGER_CODE: Final = "canonical_integer"
_CANONICAL_INTEGER_MESSAGE: Final = "Input should be a canonical base-10 integer"


def _parse_query_int(value: str | int | list[str]) -> int:
    match value:
        case int():
            return value
        case str():
            canonical = value == "0" or (
                value.isascii() and value.isdigit() and not value.startswith("0")
            )
            if not canonical:
                raise PydanticCustomError(
                    _CANONICAL_INTEGER_CODE,
                    _CANONICAL_INTEGER_MESSAGE,
                )
            return int(value)
        case list():
            raise PydanticCustomError(
                _CANONICAL_INTEGER_CODE,
                _CANONICAL_INTEGER_MESSAGE,
            )
        case unreachable:
            assert_never(unreachable)


type CanonicalQueryInteger = Annotated[StrictInt, BeforeValidator(_parse_query_int)]


class HealthResponse(FrozenModel):
    """Report only coarse local service readiness."""

    status: Literal["ok"] = "ok"
    runtime: Literal["demo", "openai"]
    database: Literal["ok"] = "ok"
    worker: Literal["ready"] = "ready"


class ProblemResponse(FrozenModel):
    """Expose one sanitized RFC 9457-style problem document."""

    type: StrictStr
    title: StrictStr
    status: int
    detail: StrictStr
    code: StrictStr


class EmptyBody(FrozenModel):
    """Accept only an explicit empty JSON object."""


class NoQuery(FrozenModel):
    """Reject every query parameter on a closed endpoint."""


class RunListQuery(FrozenModel):
    """Parse the closed canonical pagination query."""

    limit: Annotated[CanonicalQueryInteger, Field(ge=1, le=100)] = 20
    offset: Annotated[CanonicalQueryInteger, Field(ge=0, le=10_000)] = 0
