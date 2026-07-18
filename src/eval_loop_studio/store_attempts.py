"""Attempt validation and persistence."""

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import assert_never

from eval_loop_studio import store_attempt_state as _store_attempt_state
from eval_loop_studio.domain import (
    AttemptReceipt,
    CheckReceipt,
    ContentFilterAttemptReceipt,
    GeneratedAttemptReceipt,
    InternalAttemptReceipt,
    InvalidOutputAttemptReceipt,
    ProviderAttemptReceipt,
    RunState,
    TimeoutAttemptReceipt,
    TokenUsage,
    UsageLimitAttemptReceipt,
)
from eval_loop_studio.store_codec import INT_ROW, encode_time, receipt_bytes
from eval_loop_studio.store_models import (
    DuplicateAttemptError,
    InvalidAttemptError,
    InvalidStateError,
    RunId,
    StoredRun,
)

resulting_state = _store_attempt_state.resulting_state


@dataclass(frozen=True, slots=True)
class _AttemptColumns:
    candidate: str | None
    message: str | None
    usage: TokenUsage | None
    checks: tuple[CheckReceipt, ...]


def _columns(receipt: AttemptReceipt) -> _AttemptColumns:
    match receipt:
        case GeneratedAttemptReceipt(candidate=candidate, usage=usage, checks=checks):
            return _AttemptColumns(candidate, None, usage, checks)
        case (
            TimeoutAttemptReceipt(message=message, usage=usage)
            | ProviderAttemptReceipt(message=message, usage=usage)
            | ContentFilterAttemptReceipt(message=message, usage=usage)
            | UsageLimitAttemptReceipt(message=message, usage=usage)
            | InvalidOutputAttemptReceipt(message=message, usage=usage)
            | InternalAttemptReceipt(message=message, usage=usage)
        ):
            return _AttemptColumns(None, message, usage, ())
        case unreachable:
            assert_never(unreachable)


def _usage_values(usage: TokenUsage | None) -> tuple[int | None, ...]:
    if usage is None:
        return (None, None, None, None)
    return (
        usage.request_count,
        usage.input_tokens,
        usage.output_tokens,
        usage.total_tokens,
    )


def validate_attempt(
    connection: sqlite3.Connection,
    run: StoredRun,
    receipt: AttemptReceipt,
) -> None:
    """Reject duplicates, gaps, budget overruns, and metadata drift."""
    duplicate = INT_ROW.validate_python(
        connection.execute(
            "SELECT 1 FROM attempts WHERE run_id = ? AND attempt_no = ?",
            (run.run_id, receipt.attempt_no),
        ).fetchone()
    )
    if duplicate is not None:
        raise DuplicateAttemptError(RunId(run.run_id), receipt.attempt_no)
    maximum = INT_ROW.validate_python(
        connection.execute(
            "SELECT COALESCE(MAX(attempt_no), 0) FROM attempts WHERE run_id = ?",
            (run.run_id,),
        ).fetchone()
    )
    previous = 0 if maximum is None else maximum[0]
    failures = (
        (receipt.attempt_no != previous + 1, "attempt numbers must be contiguous"),
        (receipt.attempt_no > run.task.max_iterations, "attempt exceeds outer budget"),
        (receipt.task_hash != run.task_hash, "task hash mismatch"),
        (receipt.app_version != run.app_version, "app version mismatch"),
        (receipt.model_version != run.model_version, "model version mismatch"),
        (receipt.verifier_version != run.verifier_version, "verifier version mismatch"),
    )
    for failed, reason in failures:
        if failed:
            raise InvalidAttemptError(RunId(run.run_id), reason)
    match receipt:
        case GeneratedAttemptReceipt(checks=checks):
            expected = tuple(
                (position, check.kind)
                for position, check in enumerate(run.task.checks, start=1)
            )
            observed = tuple((check.position, check.kind.value) for check in checks)
            if observed != expected:
                raise InvalidAttemptError(
                    RunId(run.run_id),
                    "check receipt shape mismatch",
                )
        case (
            TimeoutAttemptReceipt()
            | ProviderAttemptReceipt()
            | ContentFilterAttemptReceipt()
            | UsageLimitAttemptReceipt()
            | InvalidOutputAttemptReceipt()
            | InternalAttemptReceipt()
        ):
            return
        case unreachable:
            assert_never(unreachable)


def insert_attempt(
    connection: sqlite3.Connection,
    run_id: RunId,
    receipt: AttemptReceipt,
    recorded_at: datetime,
) -> None:
    """Insert an attempt and all per-check evidence in the caller transaction."""
    columns = _columns(receipt)
    _ = connection.execute(
        """
        INSERT INTO attempts(
            run_id, attempt_no, outcome, receipt_json, task_hash, app_version,
            model_version, verifier_version, candidate, message,
            usage_request_count, usage_input_tokens, usage_output_tokens,
            usage_total_tokens, recorded_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id,
            receipt.attempt_no,
            receipt.outcome,
            receipt_bytes(receipt),
            receipt.task_hash,
            receipt.app_version,
            receipt.model_version,
            receipt.verifier_version,
            columns.candidate,
            columns.message,
            *_usage_values(columns.usage),
            encode_time(recorded_at),
        ),
    )
    for check in columns.checks:
        _ = connection.execute(
            """
            INSERT INTO attempt_checks(
                run_id, attempt_no, position, kind, passed, expected, observed
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                receipt.attempt_no,
                check.position,
                check.kind,
                int(check.passed),
                check.expected,
                check.observed,
            ),
        )


def require_running(run: StoredRun) -> None:
    """Allow attempt recording only from RUNNING."""
    match run.state:
        case RunState.RUNNING:
            return
        case (
            RunState.DRAFT
            | RunState.QUEUED
            | RunState.PASSED
            | RunState.EXHAUSTED
            | RunState.FAILED
            | RunState.CANCELLED
            | RunState.INTERRUPTED
        ):
            raise InvalidStateError(RunId(run.run_id), run.state, "record attempt")
        case unreachable:
            assert_never(unreachable)
