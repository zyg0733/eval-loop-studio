"""Typed domain contracts for EvalLoop Studio."""

from enum import StrEnum, unique
from typing import Annotated, ClassVar, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    computed_field,
)

from eval_loop_studio.canonical import normalize_text

type GoalText = Annotated[
    StrictStr,
    AfterValidator(normalize_text),
    Field(min_length=1, max_length=4_000),
]
type CheckText = Annotated[
    StrictStr,
    AfterValidator(normalize_text),
    Field(min_length=1, max_length=500),
]
type JsonKey = Annotated[
    StrictStr,
    AfterValidator(normalize_text),
    Field(min_length=1, max_length=100),
]
type CheckNumber = Annotated[StrictInt, Field(ge=0, le=20_000)]
type IterationCount = Annotated[StrictInt, Field(ge=1, le=5)]
type CandidateText = Annotated[
    StrictStr,
    AfterValidator(normalize_text),
    Field(max_length=20_000),
]
type ReceiptText = Annotated[
    StrictStr,
    AfterValidator(normalize_text),
    Field(min_length=1, max_length=4_000),
]
type VersionText = Annotated[
    StrictStr,
    AfterValidator(normalize_text),
    Field(min_length=1, max_length=100),
]
type TaskHash = Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
type TokenCount = Annotated[StrictInt, Field(ge=0)]
type AttemptNumber = Annotated[StrictInt, Field(ge=1, le=5)]
type CheckPosition = Annotated[StrictInt, Field(ge=1, le=5)]


class FrozenModel(BaseModel):
    """Forbid unknown fields and mutation across domain boundaries."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)


class ContainsCheck(FrozenModel):
    """Require an exact case-sensitive substring."""

    kind: Literal["contains"]
    value: CheckText


class NotContainsCheck(FrozenModel):
    """Forbid an exact case-sensitive substring."""

    kind: Literal["not_contains"]
    value: CheckText


class MinCharsCheck(FrozenModel):
    """Require a minimum normalized character count."""

    kind: Literal["min_chars"]
    value: CheckNumber


class MaxCharsCheck(FrozenModel):
    """Require a maximum normalized character count."""

    kind: Literal["max_chars"]
    value: CheckNumber


class ValidJsonCheck(FrozenModel):
    """Require standard-library JSON parsing to succeed."""

    kind: Literal["valid_json"]


class JsonHasKeysCheck(FrozenModel):
    """Require named keys on a top-level JSON object."""

    kind: Literal["json_has_keys"]
    keys: Annotated[tuple[JsonKey, ...], Field(min_length=1, max_length=20)]


type Check = Annotated[
    ContainsCheck
    | NotContainsCheck
    | MinCharsCheck
    | MaxCharsCheck
    | ValidJsonCheck
    | JsonHasKeysCheck,
    Field(discriminator="kind"),
]


class TaskSpec(FrozenModel):
    """Define one bounded generation objective and its deterministic checks."""

    goal: GoalText
    checks: Annotated[tuple[Check, ...], Field(min_length=1, max_length=5)]
    max_iterations: IterationCount


class AttemptOutput(FrozenModel):
    """Carry one normalized, size-bounded model candidate."""

    candidate: CandidateText


@unique
class CheckKind(StrEnum):
    """Identify the closed set of deterministic verifier checks."""

    CONTAINS = "contains"
    NOT_CONTAINS = "not_contains"
    MIN_CHARS = "min_chars"
    MAX_CHARS = "max_chars"
    VALID_JSON = "valid_json"
    JSON_HAS_KEYS = "json_has_keys"


@unique
class RunState(StrEnum):
    """Identify every persisted run lifecycle state."""

    DRAFT = "DRAFT"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    PASSED = "PASSED"
    EXHAUSTED = "EXHAUSTED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    INTERRUPTED = "INTERRUPTED"


class TokenUsage(FrozenModel):
    """Record bounded token accounting for one model request."""

    request_count: Literal[1]
    input_tokens: TokenCount
    output_tokens: TokenCount
    total_tokens: TokenCount


class CheckReceipt(FrozenModel):
    """Record one deterministic check's expected and observed facts."""

    position: CheckPosition
    kind: CheckKind
    passed: StrictBool
    expected: ReceiptText
    observed: ReceiptText


class VerificationResult(FrozenModel):
    """Collect immutable check evidence and its derived verdict."""

    checks: Annotated[tuple[CheckReceipt, ...], Field(min_length=1, max_length=5)]

    @computed_field
    @property
    def passed(self) -> bool:
        """Require every deterministic check to pass."""
        return all(receipt.passed for receipt in self.checks)


class AttemptReceiptBase(FrozenModel):
    """Carry audit metadata shared by every issued model request."""

    attempt_no: AttemptNumber
    task_hash: TaskHash
    app_version: VersionText
    model_version: VersionText
    verifier_version: VersionText


class GeneratedAttemptReceipt(AttemptReceiptBase):
    """Record a generated candidate with usage and verifier evidence."""

    outcome: Literal["GENERATED"] = "GENERATED"
    candidate: CandidateText
    usage: TokenUsage
    checks: Annotated[tuple[CheckReceipt, ...], Field(min_length=1, max_length=5)]

    @computed_field
    @property
    def passed(self) -> bool:
        """Derive success exclusively from host-owned check receipts."""
        return all(receipt.passed for receipt in self.checks)


class FailureAttemptReceiptBase(AttemptReceiptBase):
    """Enforce the candidate-null, checks-empty failure shape."""

    candidate: None = None
    checks: tuple[()] = ()
    usage: TokenUsage | None = None
    message: ReceiptText


class TimeoutAttemptReceipt(FailureAttemptReceiptBase):
    """Record an application timeout."""

    outcome: Literal["TIMEOUT"] = "TIMEOUT"


class ProviderAttemptReceipt(FailureAttemptReceiptBase):
    """Record a provider transport or HTTP failure."""

    outcome: Literal["PROVIDER"] = "PROVIDER"


class ContentFilterAttemptReceipt(FailureAttemptReceiptBase):
    """Record an explicit provider content-filter outcome."""

    outcome: Literal["CONTENT_FILTER"] = "CONTENT_FILTER"


class UsageLimitAttemptReceipt(FailureAttemptReceiptBase):
    """Record an inner-loop usage-limit failure."""

    outcome: Literal["USAGE_LIMIT"] = "USAGE_LIMIT"


class InvalidOutputAttemptReceipt(FailureAttemptReceiptBase):
    """Record a terminal structured-output validation failure."""

    outcome: Literal["INVALID_OUTPUT"] = "INVALID_OUTPUT"


class InternalAttemptReceipt(FailureAttemptReceiptBase):
    """Record an otherwise-unclassified application defect."""

    outcome: Literal["INTERNAL"] = "INTERNAL"


type GenerationFailureReceipt = (
    TimeoutAttemptReceipt
    | ProviderAttemptReceipt
    | ContentFilterAttemptReceipt
    | UsageLimitAttemptReceipt
    | InvalidOutputAttemptReceipt
    | InternalAttemptReceipt
)


type AttemptReceipt = Annotated[
    GeneratedAttemptReceipt
    | TimeoutAttemptReceipt
    | ProviderAttemptReceipt
    | ContentFilterAttemptReceipt
    | UsageLimitAttemptReceipt
    | InvalidOutputAttemptReceipt
    | InternalAttemptReceipt,
    Field(discriminator="outcome"),
]
