from datetime import timedelta
from pathlib import Path

import pytest

from eval_loop_studio.domain import RunState
from eval_loop_studio.store import (
    CancellationDisposition,
    InvalidStateError,
    RunStore,
    StoredHttpResponse,
    parse_idempotency_key,
)
from tests.integration.store_helpers import (
    BASE_TIME,
    claim_run,
    create_draft,
    generated_receipt,
    make_store,
    make_task,
    queue_run,
)


@pytest.mark.parametrize("queued", [False, True])
def test_draft_or_queued_cancellation_is_immediate_and_terminal(
    tmp_path: Path,
    *,
    queued: bool,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix=f"idle-{queued}")
    if queued:
        queue_run(store, run_id, suffix="idle")

    # When
    cancelled = store.cancel_run(
        run_id,
        cancelled_at=BASE_TIME + timedelta(seconds=3),
    )

    # Then
    assert cancelled.disposition is CancellationDisposition.CANCELLED
    assert cancelled.run.state is RunState.CANCELLED
    assert cancelled.run.cancel_requested is True
    repeated = store.cancel_run(
        run_id,
        cancelled_at=BASE_TIME + timedelta(seconds=4),
    )
    assert repeated.disposition is CancellationDisposition.ALREADY_CANCELLED


def test_running_cancellation_is_cooperative_and_wins_over_a_passing_receipt(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix="cancel-pass")
    queue_run(store, run_id, suffix="cancel-pass")
    running = claim_run(store)
    passing = generated_receipt(running, attempt_no=1, passed=True)
    requested = store.cancel_run(
        run_id,
        cancelled_at=BASE_TIME + timedelta(seconds=3),
    )

    # When
    completed = store.record_attempt(
        run_id,
        passing,
        recorded_at=BASE_TIME + timedelta(seconds=4),
    )

    # Then
    detail = store.get_run(run_id)
    assert requested.disposition is CancellationDisposition.REQUESTED
    assert requested.run.state is RunState.RUNNING
    assert requested.run.cancel_requested is True
    assert completed.state is RunState.CANCELLED
    assert detail is not None
    assert detail.attempts == (passing,)


def test_last_failed_generated_candidate_exhausts_outer_budget(tmp_path: Path) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(
        store,
        make_task(max_iterations=1),
        suffix="exhaust",
    )
    queue_run(store, run_id, suffix="exhaust")
    running = claim_run(store)

    # When
    completed = store.record_attempt(
        run_id,
        generated_receipt(running, attempt_no=1, passed=False),
        recorded_at=BASE_TIME + timedelta(seconds=3),
    )

    # Then
    assert completed.state is RunState.EXHAUSTED


def test_terminal_run_rejects_restart_without_storing_idempotency_result(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix="terminal")
    queue_run(store, run_id, suffix="terminal")
    running = claim_run(store)
    _ = store.record_attempt(
        run_id,
        generated_receipt(running, attempt_no=1, passed=True),
        recorded_at=BASE_TIME + timedelta(seconds=3),
    )

    # When / Then
    with pytest.raises(InvalidStateError, match="from PASSED"):
        _ = store.start_run(
            run_id,
            key=parse_idempotency_key("new-start-after-pass"),
            queued_at=BASE_TIME + timedelta(seconds=4),
            response=StoredHttpResponse(status_code=202, body=b"must-not-store"),
        )
    detail = store.get_run(run_id)
    assert detail is not None
    assert detail.run.state is RunState.PASSED


def test_restart_interrupts_queued_and_running_work_without_resuming(
    tmp_path: Path,
) -> None:
    # Given
    database_path = tmp_path / "ledger.sqlite3"
    store = make_store(database_path)
    first_id = create_draft(store, make_task(), suffix="running")
    second_id = create_draft(
        store,
        make_task(value="Grace"),
        suffix="queued",
        created_at=BASE_TIME + timedelta(microseconds=1),
    )
    queue_run(store, first_id, suffix="running")
    queue_run(
        store,
        second_id,
        suffix="queued",
        queued_at=BASE_TIME + timedelta(seconds=1, microseconds=1),
    )
    _ = claim_run(store)
    restarted = RunStore(database_path)

    # When
    interrupted = restarted.startup(BASE_TIME + timedelta(seconds=10))

    # Then
    first = restarted.get_run(first_id)
    second = restarted.get_run(second_id)
    assert interrupted == 2
    assert first is not None
    assert first.run.state is RunState.INTERRUPTED
    assert second is not None
    assert second.run.state is RunState.INTERRUPTED
    assert restarted.claim_next(BASE_TIME + timedelta(seconds=11)) is None
    assert restarted.startup(BASE_TIME + timedelta(seconds=12)) == 0


def test_schema_version_is_explicit_and_stable_across_startup(tmp_path: Path) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")

    # When
    version = store.schema_version()

    # Then
    assert version == 1
