from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from eval_loop_studio.domain import RunState
from eval_loop_studio.store import InvalidStateError
from eval_loop_studio.store_models import StoredRun
from tests.integration.store_helpers import (
    BASE_TIME,
    claim_run,
    create_draft,
    generated_receipt,
    make_store,
    make_task,
    queue_run,
)


def test_requested_running_cancellation_completes_and_preserves_receipts(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix="complete-cancel")
    queue_run(store, run_id, suffix="complete-cancel")
    running = claim_run(store)
    failed_receipt = generated_receipt(running, attempt_no=1, passed=False)
    _ = store.record_attempt(
        run_id,
        failed_receipt,
        recorded_at=BASE_TIME + timedelta(seconds=3),
    )
    _ = store.cancel_run(
        run_id,
        cancelled_at=BASE_TIME + timedelta(seconds=4),
    )
    completed_at = BASE_TIME + timedelta(seconds=5)

    # When
    completed = store.complete_requested_cancellation(
        run_id,
        completed_at=completed_at,
    )

    # Then
    detail = store.get_run(run_id)
    assert completed.state is RunState.CANCELLED
    assert completed.cancel_requested is True
    assert completed.terminal_at == completed_at
    assert completed.terminal_error is None
    assert detail is not None
    assert detail.attempts == (failed_receipt,)


def test_running_without_cancel_request_rejects_completion(tmp_path: Path) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix="missing-request")
    queue_run(store, run_id, suffix="missing-request")
    _ = claim_run(store)

    # When / Then
    with pytest.raises(InvalidStateError, match="from RUNNING"):
        _ = store.complete_requested_cancellation(
            run_id,
            completed_at=BASE_TIME + timedelta(seconds=3),
        )
    detail = store.get_run(run_id)
    assert detail is not None
    assert detail.run.state is RunState.RUNNING
    assert detail.run.cancel_requested is False
    assert detail.run.terminal_at is None


def test_queued_run_rejects_completion_without_state_change(tmp_path: Path) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix="queued")
    queue_run(store, run_id, suffix="queued")

    # When / Then
    with pytest.raises(InvalidStateError, match="from QUEUED"):
        _ = store.complete_requested_cancellation(
            run_id,
            completed_at=BASE_TIME + timedelta(seconds=3),
        )
    detail = store.get_run(run_id)
    assert detail is not None
    assert detail.run.state is RunState.QUEUED
    assert detail.run.cancel_requested is False
    assert detail.run.terminal_at is None


def test_passed_terminal_run_rejects_completion_without_mutation(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix="passed")
    queue_run(store, run_id, suffix="passed")
    running = claim_run(store)
    passing = generated_receipt(running, attempt_no=1, passed=True)
    passed = store.record_attempt(
        run_id,
        passing,
        recorded_at=BASE_TIME + timedelta(seconds=3),
    )

    # When / Then
    with pytest.raises(InvalidStateError, match="from PASSED"):
        _ = store.complete_requested_cancellation(
            run_id,
            completed_at=BASE_TIME + timedelta(seconds=4),
        )
    detail = store.get_run(run_id)
    assert detail is not None
    assert detail.run.state is RunState.PASSED
    assert detail.run.terminal_at == passed.terminal_at
    assert detail.attempts == (passing,)


def test_cancelled_terminal_run_replays_as_noop(tmp_path: Path) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix="cancelled-noop")
    queue_run(store, run_id, suffix="cancelled-noop")
    _ = claim_run(store)
    _ = store.cancel_run(
        run_id,
        cancelled_at=BASE_TIME + timedelta(seconds=3),
    )
    first = store.complete_requested_cancellation(
        run_id,
        completed_at=BASE_TIME + timedelta(seconds=4),
    )

    # When
    repeated = store.complete_requested_cancellation(
        run_id,
        completed_at=BASE_TIME + timedelta(seconds=5),
    )

    # Then
    assert repeated == first
    assert repeated.state is RunState.CANCELLED
    assert repeated.terminal_at == BASE_TIME + timedelta(seconds=4)


def test_concurrent_completion_performs_exactly_one_terminal_transition(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix="concurrent-complete")
    queue_run(store, run_id, suffix="concurrent-complete")
    _ = claim_run(store)
    _ = store.cancel_run(
        run_id,
        cancelled_at=BASE_TIME + timedelta(seconds=3),
    )
    completion_times = (
        BASE_TIME + timedelta(seconds=4),
        BASE_TIME + timedelta(seconds=5),
    )

    def complete(completed_at: datetime) -> StoredRun:
        return store.complete_requested_cancellation(
            run_id,
            completed_at=completed_at,
        )

    # When
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = tuple(executor.map(complete, completion_times))

    # Then
    terminal_times = {result.terminal_at for result in results}
    detail = store.get_run(run_id)
    assert all(result.state is RunState.CANCELLED for result in results)
    assert len(terminal_times) == 1
    assert next(iter(terminal_times)) in completion_times
    assert detail is not None
    assert detail.run == results[0]
    assert detail.attempts == ()
