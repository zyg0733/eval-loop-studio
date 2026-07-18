"""Run-row insertion and lifecycle mutations."""

import sqlite3
from datetime import datetime
from typing import assert_never

from eval_loop_studio.canonical import canonical_json_bytes
from eval_loop_studio.domain import RunState
from eval_loop_studio.store_codec import (
    INT_ROW,
    TEXT_ROW,
    encode_time,
    load_receipts,
    parse_run_id,
    require_run,
)
from eval_loop_studio.store_models import (
    CancellationDisposition,
    CancellationResult,
    InvalidStateError,
    RunId,
    StoredRun,
)


def interrupt_active(connection: sqlite3.Connection, recovered_at: datetime) -> int:
    """Make stale queued and running work terminal without resuming it."""
    cursor = connection.execute(
        """
        UPDATE runs SET state = 'INTERRUPTED', terminal_at = ?
        WHERE state IN ('QUEUED', 'RUNNING')
        """,
        (encode_time(recovered_at),),
    )
    return cursor.rowcount


def insert_run(connection: sqlite3.Connection, run: StoredRun) -> None:
    """Insert one draft and its canonical checks inside the caller transaction."""
    _ = connection.execute(
        """
        INSERT INTO runs(
            run_id, task_json, task_hash, state, app_version, model_version,
            verifier_version, created_at, cancel_requested
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
        """,
        (
            run.run_id,
            canonical_json_bytes(run.task),
            run.task_hash,
            run.state,
            run.app_version,
            run.model_version,
            run.verifier_version,
            encode_time(run.created_at),
        ),
    )
    for position, check in enumerate(run.task.checks, start=1):
        _ = connection.execute(
            """
            INSERT INTO run_checks(run_id, position, kind, check_json)
            VALUES (?, ?, ?, ?)
            """,
            (run.run_id, position, check.kind, canonical_json_bytes(check)),
        )


def claim_next(
    connection: sqlite3.Connection,
    started_at: datetime,
) -> StoredRun | None:
    """Claim the oldest queued run only when no run is already active."""
    running = INT_ROW.validate_python(
        connection.execute(
            "SELECT 1 FROM runs WHERE state = 'RUNNING' LIMIT 1"
        ).fetchone()
    )
    if running is not None:
        return None
    row = TEXT_ROW.validate_python(
        connection.execute(
            """
            SELECT run_id FROM runs WHERE state = 'QUEUED'
            ORDER BY queued_at, run_id LIMIT 1
            """
        ).fetchone()
    )
    if row is None:
        return None
    run_id = parse_run_id(row[0])
    cursor = connection.execute(
        """
        UPDATE runs SET state = 'RUNNING', started_at = ?
        WHERE run_id = ? AND state = 'QUEUED'
        """,
        (encode_time(started_at), run_id),
    )
    if cursor.rowcount != 1:
        return None
    return require_run(connection, run_id)


def cancel(
    connection: sqlite3.Connection,
    run_id: RunId,
    cancelled_at: datetime,
) -> CancellationResult:
    """Persist immediate or cooperative cancellation by current state."""
    current = require_run(connection, run_id)
    match current.state:
        case RunState.DRAFT | RunState.QUEUED:
            _ = connection.execute(
                """
                UPDATE runs SET state = 'CANCELLED', cancel_requested = 1,
                terminal_at = ? WHERE run_id = ? AND state = ?
                """,
                (encode_time(cancelled_at), run_id, current.state),
            )
            disposition = CancellationDisposition.CANCELLED
        case RunState.RUNNING:
            _ = connection.execute(
                "UPDATE runs SET cancel_requested = 1 WHERE run_id = ?",
                (run_id,),
            )
            disposition = CancellationDisposition.REQUESTED
        case RunState.CANCELLED:
            disposition = CancellationDisposition.ALREADY_CANCELLED
        case (
            RunState.PASSED
            | RunState.EXHAUSTED
            | RunState.FAILED
            | RunState.INTERRUPTED
        ):
            raise InvalidStateError(run_id, current.state, "cancel")
        case unreachable:
            assert_never(unreachable)
    return CancellationResult(
        disposition=disposition,
        run=require_run(connection, run_id),
        attempts=load_receipts(connection, run_id),
    )


def complete_requested_cancellation(
    connection: sqlite3.Connection,
    run_id: RunId,
    completed_at: datetime,
) -> StoredRun:
    """Finish cooperative cancellation only after a RUNNING request flag."""
    current = require_run(connection, run_id)
    match current.state:
        case RunState.RUNNING:
            if not current.cancel_requested:
                raise InvalidStateError(
                    run_id,
                    current.state,
                    "complete requested cancellation",
                )
            cursor = connection.execute(
                """
                UPDATE runs
                SET state = 'CANCELLED', terminal_at = ?, terminal_error = NULL
                WHERE run_id = ? AND state = 'RUNNING' AND cancel_requested = 1
                """,
                (encode_time(completed_at), run_id),
            )
            if cursor.rowcount != 1:
                raise InvalidStateError(
                    run_id,
                    current.state,
                    "complete requested cancellation",
                )
            return require_run(connection, run_id)
        case RunState.CANCELLED:
            return current
        case (
            RunState.DRAFT
            | RunState.QUEUED
            | RunState.PASSED
            | RunState.EXHAUSTED
            | RunState.FAILED
            | RunState.INTERRUPTED
        ):
            raise InvalidStateError(
                run_id,
                current.state,
                "complete requested cancellation",
            )
        case unreachable:
            assert_never(unreachable)
