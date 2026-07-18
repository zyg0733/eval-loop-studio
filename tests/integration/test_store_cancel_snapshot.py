import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from threading import Event

import pytest

from eval_loop_studio import store_runs
from eval_loop_studio.domain import AttemptReceipt, RunState
from eval_loop_studio.store_codec import load_receipts
from eval_loop_studio.store_models import RunDetail, RunId
from tests.integration.store_helpers import (
    BASE_TIME,
    claim_run,
    create_draft,
    generated_receipt,
    make_store,
    make_task,
    queue_run,
)


def test_running_cancel_returns_every_receipt_from_its_transaction(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix="cancel-snapshot")
    queue_run(store, run_id, suffix="cancel-snapshot")
    running = claim_run(store)
    first = generated_receipt(running, attempt_no=1, passed=False)
    _ = store.record_attempt(
        run_id,
        first,
        recorded_at=BASE_TIME + timedelta(seconds=3),
    )

    # When
    cancelled = store.cancel_run(
        run_id,
        cancelled_at=BASE_TIME + timedelta(seconds=4),
    )

    # Then
    detail = RunDetail(run=cancelled.run, attempts=cancelled.attempts)
    assert cancelled.run.state is RunState.RUNNING
    assert cancelled.run.cancel_requested is True
    assert detail.attempts == (first,)


def test_cancel_snapshot_stays_self_consistent_during_worker_completion(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix="cancel-race")
    queue_run(store, run_id, suffix="cancel-race")
    running = claim_run(store)
    first = generated_receipt(running, attempt_no=1, passed=False)
    _ = store.record_attempt(
        run_id,
        first,
        recorded_at=BASE_TIME + timedelta(seconds=3),
    )
    passing = generated_receipt(running, attempt_no=2, passed=True)
    snapshot_loaded = Event()
    release_snapshot = Event()

    def gated_load_receipts(
        connection: sqlite3.Connection,
        requested_id: RunId,
    ) -> tuple[AttemptReceipt, ...]:
        receipts = load_receipts(connection, requested_id)
        snapshot_loaded.set()
        assert release_snapshot.wait(timeout=2.0)
        return receipts

    monkeypatch.setattr(store_runs, "load_receipts", gated_load_receipts)

    # When
    with ThreadPoolExecutor(max_workers=2) as executor:
        cancel_future = executor.submit(
            store.cancel_run,
            run_id,
            cancelled_at=BASE_TIME + timedelta(seconds=4),
        )
        assert snapshot_loaded.wait(timeout=2.0)
        completion_future = executor.submit(
            store.record_attempt,
            run_id,
            passing,
            recorded_at=BASE_TIME + timedelta(seconds=5),
        )
        release_snapshot.set()
        cancelled = cancel_future.result(timeout=2.0)
        completed = completion_future.result(timeout=2.0)

    # Then
    final_detail = store.get_run(run_id)
    assert cancelled.run.state is RunState.RUNNING
    assert cancelled.run.cancel_requested is True
    assert cancelled.attempts == (first,)
    assert completed.state is RunState.CANCELLED
    assert final_detail is not None
    assert final_detail.attempts == (first, passing)
