"""Typed and sanitized candidate-generation failures."""

from dataclasses import dataclass
from enum import StrEnum, unique
from typing import TYPE_CHECKING, assert_never

if TYPE_CHECKING:
    from eval_loop_studio.domain import TokenUsage


@unique
class GenerationFailureCode(StrEnum):
    """Identify the closed set of public generation failures."""

    TIMEOUT = "TIMEOUT"
    USAGE_LIMIT = "USAGE_LIMIT"
    CONTENT_FILTER = "CONTENT_FILTER"
    INVALID_OUTPUT = "INVALID_OUTPUT"
    PROVIDER = "PROVIDER"
    INTERNAL = "INTERNAL"


@dataclass(frozen=True, slots=True)
class GenerationFailure:
    """Return a fixed diagnostic without provider or prompt details."""

    code: GenerationFailureCode
    message: str
    usage: "TokenUsage | None" = None


def generation_failure(code: GenerationFailureCode) -> GenerationFailure:
    """Map a failure code to its fixed public diagnostic."""
    match code:
        case GenerationFailureCode.TIMEOUT:
            message = "Generation timed out"
        case GenerationFailureCode.USAGE_LIMIT:
            message = "Generation exceeded its usage limit"
        case GenerationFailureCode.CONTENT_FILTER:
            message = "Generation was blocked by the content filter"
        case GenerationFailureCode.INVALID_OUTPUT:
            message = "The model returned invalid structured output"
        case GenerationFailureCode.PROVIDER:
            message = "The model provider request failed"
        case GenerationFailureCode.INTERNAL:
            message = "Generation failed due to an internal error"
        case unreachable:
            assert_never(unreachable)
    return GenerationFailure(code=code, message=message)
