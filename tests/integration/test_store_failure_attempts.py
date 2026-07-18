import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from typing import Literal

import pytest
from pydantic import TypeAdapter

from eval_loop_studio.domain import (
    GenerationFailureReceipt,
    RunState,
    TimeoutAttemptReceipt,
    TokenUsage,
)
from eval_loop_studio.store_models import StoredRun
from tests.integration.store_helpers import (
    BASE_TIME,
    claim_run,
    create_draft,
    make_store,
    make_task,
    queue_run,
)

_FAILURE_DB_ROW: TypeAdapter[tuple[str | None, int]] = TypeAdapter(
    tuple[str | None, int]
)
_FAILURE_ADAPTER: TypeAdapter[GenerationFailureReceipt] = TypeAdapter(
    GenerationFailureReceipt
)
type FailureOutcome = Literal[
    "TIMEOUT",
    "PROVIDER",
    "CONTENT_FILTER",
    "USAGE_LIMIT",
    "INVALID_OUTPUT",
    "INTERNAL",
]


def _failure_receipt(
    outcome: FailureOutcome,
    run: StoredRun,
    usage: TokenUsage | None = None,
) -> GenerationFailureReceipt:
    return _FAILURE_ADAPTER.validate_python(
        {
            "outcome": outcome,
            "attempt_no": 1,
            "task_hash": run.task_hash,
            "app_version": run.app_version,
            "model_version": run.model_version,
            "verifier_version": run.verifier_version,
            "message": f"safe {outcome.lower()} diagnostic",
            "usage": usage,
        }
    )


def test_generation_failure_persists_null_candidate_and_stable_error_category(
    tmp_path: Path,
) -> None:
    # Given
    database_path = tmp_path / "ledger.sqlite3"
    store = make_store(database_path)
    run_id = create_draft(store, make_task(), suffix="timeout")
    queue_run(store, run_id, suffix="timeout")
    running = claim_run(store)
    receipt = TimeoutAttemptReceipt(
        attempt_no=1,
        task_hash=running.task_hash,
        app_version=running.app_version,
        model_version=running.model_version,
        verifier_version=running.verifier_version,
        message="request timed out",
    )

    # When
    completed = store.record_attempt(
        run_id,
        receipt,
        recorded_at=BASE_TIME + timedelta(seconds=3),
    )

    # Then
    detail = store.get_run(run_id)
    assert completed.state is RunState.FAILED
    assert completed.terminal_error == "TIMEOUT"
    assert detail is not None
    assert detail.attempts == (receipt,)
    with closing(sqlite3.connect(database_path)) as connection:
        row = _FAILURE_DB_ROW.validate_python(
            connection.execute(
                """
                SELECT candidate,
                       (SELECT COUNT(*) FROM attempt_checks WHERE run_id = ?)
                FROM attempts WHERE run_id = ? AND attempt_no = 1
                """,
                (run_id, run_id),
            ).fetchone()
        )
    assert row == (None, 0)


@pytest.mark.parametrize(
    "outcome",
    [
        "TIMEOUT",
        "PROVIDER",
        "CONTENT_FILTER",
        "USAGE_LIMIT",
        "INVALID_OUTPUT",
        "INTERNAL",
    ],
)
def test_each_generation_failure_round_trips_with_closed_shape(
    tmp_path: Path,
    outcome: FailureOutcome,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix=outcome.lower())
    queue_run(store, run_id, suffix=outcome.lower())
    running = claim_run(store)
    usage = (
        TokenUsage(
            request_count=1,
            input_tokens=7,
            output_tokens=0,
            total_tokens=7,
        )
        if outcome == "PROVIDER"
        else None
    )
    receipt = _failure_receipt(outcome, running, usage)

    # When
    completed = store.record_attempt(
        run_id,
        receipt,
        recorded_at=BASE_TIME + timedelta(seconds=3),
    )

    # Then
    detail = store.get_run(run_id)
    assert completed.state is RunState.FAILED
    assert completed.terminal_error == outcome
    assert detail is not None
    assert detail.attempts == (receipt,)
    assert detail.attempts[0].candidate is None
    assert detail.attempts[0].checks == ()
    assert detail.attempts[0].usage == usage


def test_cancellation_wins_over_inflight_generation_failure(tmp_path: Path) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix="cancel-failure")
    queue_run(store, run_id, suffix="cancel-failure")
    running = claim_run(store)
    receipt = _failure_receipt("PROVIDER", running)
    _ = store.cancel_run(
        run_id,
        cancelled_at=BASE_TIME + timedelta(seconds=3),
    )

    # When
    completed = store.record_attempt(
        run_id,
        receipt,
        recorded_at=BASE_TIME + timedelta(seconds=4),
    )

    # Then
    detail = store.get_run(run_id)
    assert completed.state is RunState.CANCELLED
    assert completed.terminal_error is None
    assert detail is not None
    assert detail.attempts == (receipt,)
