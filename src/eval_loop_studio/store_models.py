"""Typed persistence contracts shared by the repository and HTTP layer."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum, unique
from typing import Annotated, NewType, override

from pydantic import Field, StrictBool, StrictBytes, StrictInt, StrictStr

from eval_loop_studio.domain import (
    AttemptReceipt,
    FrozenModel,
    RunState,
    TaskHash,
    TaskSpec,
    VersionText,
)

RunId = NewType("RunId", str)
IdempotencyKey = NewType("IdempotencyKey", str)
RequestFingerprint = NewType("RequestFingerprint", bytes)


@unique
class TerminalErrorCategory(StrEnum):
    """Identify the stable category of a terminal generation failure."""

    TIMEOUT = "TIMEOUT"
    PROVIDER = "PROVIDER"
    CONTENT_FILTER = "CONTENT_FILTER"
    USAGE_LIMIT = "USAGE_LIMIT"
    INVALID_OUTPUT = "INVALID_OUTPUT"
    INTERNAL = "INTERNAL"


class StoredHttpResponse(FrozenModel):
    """Preserve an idempotent HTTP response byte for byte."""

    status_code: Annotated[StrictInt, Field(ge=100, le=599)]
    body: StrictBytes
    location: StrictStr | None = None


class IdempotentWriteResult(FrozenModel):
    """Return either a newly stored response or its exact replay."""

    replayed: StrictBool
    response: StoredHttpResponse


class StoredRun(FrozenModel):
    """Expose one validated run reconstructed from the SQLite ledger."""

    run_id: StrictStr
    task: TaskSpec
    task_hash: TaskHash
    state: RunState
    app_version: VersionText
    model_version: VersionText
    verifier_version: VersionText
    created_at: datetime
    queued_at: datetime | None = None
    started_at: datetime | None = None
    terminal_at: datetime | None = None
    cancel_requested: StrictBool
    terminal_error: TerminalErrorCategory | None = None


class RunDetail(FrozenModel):
    """Pair one run with its immutable attempt receipts."""

    run: StoredRun
    attempts: tuple[AttemptReceipt, ...]


@unique
class CancellationDisposition(StrEnum):
    """Describe whether cancellation completed or remains cooperative."""

    CANCELLED = "CANCELLED"
    REQUESTED = "REQUESTED"
    ALREADY_CANCELLED = "ALREADY_CANCELLED"


class CancellationResult(FrozenModel):
    """Return one atomic post-cancellation run-and-receipts snapshot."""

    disposition: CancellationDisposition
    run: StoredRun
    attempts: tuple[AttemptReceipt, ...]


@dataclass(frozen=True, slots=True)
class NewRun:
    """Carry trusted fields needed to create one draft run."""

    run_id: RunId
    task: TaskSpec
    app_version: str
    model_version: str
    verifier_version: str
    created_at: datetime


class StoreError(Exception):
    """Base class for typed repository failures."""


class InvalidIdempotencyKeyError(StoreError):
    """Report a key that is not visible ASCII within the fixed bound."""

    reason: str

    def __init__(self, reason: str) -> None:
        """Initialize the rejection reason."""
        self.reason = reason
        super().__init__(reason)

    @override
    def __str__(self) -> str:
        """Render a stable invalid-key diagnostic."""
        return f"invalid idempotency key: {self.reason}"


class InvalidRunIdError(StoreError):
    """Report a non-canonical UUID4 run identifier."""

    value: str

    def __init__(self, value: str) -> None:
        """Initialize the rejected identifier."""
        self.value = value
        super().__init__(value)

    @override
    def __str__(self) -> str:
        """Render a stable invalid-identifier diagnostic."""
        return f"invalid run id: {self.value!r}"


class RunNotFoundError(StoreError):
    """Report a missing run."""

    run_id: RunId

    def __init__(self, run_id: RunId) -> None:
        """Initialize the missing identifier."""
        self.run_id = run_id
        super().__init__(run_id)

    @override
    def __str__(self) -> str:
        """Render a stable not-found diagnostic."""
        return f"run {self.run_id} was not found"


class InvalidStateError(StoreError):
    """Report an operation forbidden by the persisted state machine."""

    run_id: RunId
    state: RunState
    operation: str

    def __init__(self, run_id: RunId, state: RunState, operation: str) -> None:
        """Initialize the rejected state transition."""
        self.run_id = run_id
        self.state = state
        self.operation = operation
        super().__init__(run_id, state, operation)

    @override
    def __str__(self) -> str:
        """Render a stable invalid-state diagnostic."""
        return f"cannot {self.operation} run {self.run_id} from {self.state}"


class IdempotencyConflictError(StoreError):
    """Report reuse of a key for a different canonical request."""

    endpoint: str
    scope: str
    key: IdempotencyKey

    def __init__(self, endpoint: str, scope: str, key: IdempotencyKey) -> None:
        """Initialize the conflicting address."""
        self.endpoint = endpoint
        self.scope = scope
        self.key = key
        super().__init__(endpoint, scope, key)

    @override
    def __str__(self) -> str:
        """Render a stable idempotency-conflict diagnostic."""
        return f"idempotency conflict for {self.endpoint} scope {self.scope}"


class DuplicateAttemptError(StoreError):
    """Report reuse of an immutable attempt number."""

    run_id: RunId
    attempt_no: int

    def __init__(self, run_id: RunId, attempt_no: int) -> None:
        """Initialize the duplicate attempt identity."""
        self.run_id = run_id
        self.attempt_no = attempt_no
        super().__init__(run_id, attempt_no)

    @override
    def __str__(self) -> str:
        """Render a stable duplicate-attempt diagnostic."""
        return f"attempt {self.attempt_no} already exists for run {self.run_id}"


class InvalidAttemptError(StoreError):
    """Report receipt metadata or sequencing that violates the run contract."""

    run_id: RunId
    reason: str

    def __init__(self, run_id: RunId, reason: str) -> None:
        """Initialize the invalid attempt facts."""
        self.run_id = run_id
        self.reason = reason
        super().__init__(run_id, reason)

    @override
    def __str__(self) -> str:
        """Render a stable invalid-attempt diagnostic."""
        return f"invalid attempt for run {self.run_id}: {self.reason}"


class InvalidTimestampError(StoreError):
    """Report a timestamp without timezone information."""

    @override
    def __str__(self) -> str:
        """Render a stable timestamp diagnostic."""
        return "timestamps must include timezone information"


class CorruptLedgerError(StoreError):
    """Report persisted data that cannot satisfy typed ledger contracts."""

    reason: str

    def __init__(self, reason: str) -> None:
        """Initialize the corruption reason."""
        self.reason = reason
        super().__init__(reason)

    @override
    def __str__(self) -> str:
        """Render a stable ledger-corruption diagnostic."""
        return f"corrupt ledger: {self.reason}"
