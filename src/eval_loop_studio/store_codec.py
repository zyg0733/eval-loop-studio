"""Typed codecs for repository inputs and SQLite rows."""

import json
import re
import sqlite3
from datetime import UTC, datetime
from typing import Final, NamedTuple, overload
from uuid import UUID, uuid4

from pydantic import TypeAdapter, ValidationError

from eval_loop_studio.canonical import canonical_json_bytes, canonical_sha256
from eval_loop_studio.domain import AttemptReceipt, RunState, TaskSpec
from eval_loop_studio.store_models import (
    CorruptLedgerError,
    IdempotencyKey,
    InvalidIdempotencyKeyError,
    InvalidRunIdError,
    InvalidTimestampError,
    RequestFingerprint,
    RunId,
    RunNotFoundError,
    StoredRun,
    TerminalErrorCategory,
)

INT_ROW: Final[TypeAdapter[tuple[int] | None]] = TypeAdapter(tuple[int] | None)
TEXT_ROW: Final[TypeAdapter[tuple[str] | None]] = TypeAdapter(tuple[str] | None)

_KEY_PATTERN: Final = re.compile(r"[!-~]{1,128}\Z", flags=re.ASCII)
_UUID4_VERSION: Final[int] = 4
_TASK_ADAPTER: Final[TypeAdapter[TaskSpec]] = TypeAdapter(TaskSpec)
_ATTEMPT_ADAPTER: Final[TypeAdapter[AttemptReceipt]] = TypeAdapter(AttemptReceipt)


class _RunRow(NamedTuple):
    run_id: str
    task_json: bytes
    task_hash: str
    state: RunState
    app_version: str
    model_version: str
    verifier_version: str
    created_at: str
    queued_at: str | None
    started_at: str | None
    terminal_at: str | None
    cancel_requested: int
    terminal_error: TerminalErrorCategory | None


class _ReceiptRow(NamedTuple):
    receipt_json: bytes


_RUN_ROW: Final[TypeAdapter[_RunRow | None]] = TypeAdapter(_RunRow | None)
_RECEIPT_ROWS: Final[TypeAdapter[tuple[_ReceiptRow, ...]]] = TypeAdapter(
    tuple[_ReceiptRow, ...]
)


def new_run_id() -> RunId:
    """Return one canonical lowercase UUID4 identifier."""
    return RunId(str(uuid4()))


def parse_run_id(value: str) -> RunId:
    """Parse only a canonical lowercase hyphenated UUID4 identifier."""
    try:
        parsed = UUID(value)
    except ValueError as error:
        raise InvalidRunIdError(value=value) from error
    if parsed.version != _UUID4_VERSION or str(parsed) != value:
        raise InvalidRunIdError(value=value)
    return RunId(value)


def parse_idempotency_key(value: str) -> IdempotencyKey:
    """Parse a case-sensitive visible-ASCII idempotency key."""
    if _KEY_PATTERN.fullmatch(value) is None:
        raise InvalidIdempotencyKeyError(reason="expected 1-128 visible ASCII bytes")
    return IdempotencyKey(value)


def task_fingerprint(task: TaskSpec) -> RequestFingerprint:
    """Return the canonical UTF-8 task request bytes."""
    return RequestFingerprint(canonical_json_bytes(task))


def start_fingerprint(run_id: RunId) -> RequestFingerprint:
    """Return canonical bytes for the empty-body start request scope."""
    return RequestFingerprint(f'{{"run_id":"{run_id}"}}'.encode())


def receipt_bytes(receipt: AttemptReceipt) -> bytes:
    """Serialize a receipt canonically without computed properties."""
    return json.dumps(
        receipt.model_dump(mode="json", exclude_computed_fields=True),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def encode_time(value: datetime) -> str:
    """Encode one timezone-aware timestamp as canonical UTC text."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise InvalidTimestampError
    return (
        value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
    )


@overload
def decode_time(value: str) -> datetime: ...


@overload
def decode_time(value: None) -> None: ...


def decode_time(value: str | None) -> datetime | None:
    """Decode canonical persisted time or preserve a missing value."""
    if value is None:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError as error:
        raise CorruptLedgerError(reason="invalid persisted timestamp") from error


def load_run(connection: sqlite3.Connection, run_id: RunId) -> StoredRun | None:
    """Parse one SQLite run row into its strict persisted model."""
    row = _RUN_ROW.validate_python(
        connection.execute(
            """
            SELECT run_id, task_json, task_hash, state, app_version,
                   model_version, verifier_version, created_at, queued_at,
                   started_at, terminal_at, cancel_requested, terminal_error
            FROM runs WHERE run_id = ?
            """,
            (run_id,),
        ).fetchone()
    )
    if row is None:
        return None
    try:
        task = _TASK_ADAPTER.validate_json(row.task_json)
    except ValidationError as error:
        raise CorruptLedgerError(reason="invalid persisted task") from error
    if canonical_sha256(task) != row.task_hash:
        raise CorruptLedgerError(reason="task hash mismatch")
    return StoredRun(
        run_id=row.run_id,
        task=task,
        task_hash=row.task_hash,
        state=row.state,
        app_version=row.app_version,
        model_version=row.model_version,
        verifier_version=row.verifier_version,
        created_at=decode_time(row.created_at),
        queued_at=decode_time(row.queued_at),
        started_at=decode_time(row.started_at),
        terminal_at=decode_time(row.terminal_at),
        cancel_requested=bool(row.cancel_requested),
        terminal_error=row.terminal_error,
    )


def require_run(connection: sqlite3.Connection, run_id: RunId) -> StoredRun:
    """Load one run or raise the typed repository absence error."""
    run = load_run(connection, run_id)
    if run is None:
        raise RunNotFoundError(run_id=run_id)
    return run


def load_receipts(
    connection: sqlite3.Connection,
    run_id: RunId,
) -> tuple[AttemptReceipt, ...]:
    """Parse immutable receipts in attempt-number order."""
    rows = _RECEIPT_ROWS.validate_python(
        connection.execute(
            """
            SELECT receipt_json FROM attempts
            WHERE run_id = ? ORDER BY attempt_no
            """,
            (run_id,),
        ).fetchall()
    )
    try:
        return tuple(_ATTEMPT_ADAPTER.validate_json(row.receipt_json) for row in rows)
    except ValidationError as error:
        raise CorruptLedgerError(reason="invalid persisted receipt") from error
