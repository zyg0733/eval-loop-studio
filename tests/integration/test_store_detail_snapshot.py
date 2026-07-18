import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from threading import Event

import pytest

import eval_loop_studio.store as store_module
from eval_loop_studio.domain import RunState
from eval_loop_studio.store_codec import load_run
from eval_loop_studio.store_models import RunId, StoredRun
from tests.integration.store_helpers import (
    BASE_TIME,
    claim_run,
    create_draft,
    generated_receipt,
    make_store,
    make_task,
    queue_run,
)


def test_get_run_reads_state_and_receipts_from_one_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(max_iterations=1), suffix="detail-snapshot")
    queue_run(store, run_id, suffix="detail-snapshot")
    running = claim_run(store)
    passing = generated_receipt(running, attempt_no=1, passed=True)
    state_loaded = Event()
    writer_committed = Event()

    def load_run_before_writer(
        connection: sqlite3.Connection,
        requested_id: RunId,
    ) -> StoredRun | None:
        loaded = load_run(connection, requested_id)
        state_loaded.set()
        assert writer_committed.wait(timeout=2.0)
        return loaded

    monkeypatch.setattr(store_module, "load_run", load_run_before_writer)

    # When
    with ThreadPoolExecutor(max_workers=1) as executor:
        detail_future = executor.submit(store.get_run, run_id)
        assert state_loaded.wait(timeout=2.0)
        try:
            _ = store.record_attempt(
                run_id,
                passing,
                recorded_at=BASE_TIME + timedelta(seconds=3),
            )
        finally:
            writer_committed.set()
        detail = detail_future.result(timeout=2.0)

    # Then
    assert detail is not None
    observed = (detail.run.state, len(detail.attempts))
    assert observed in {(RunState.RUNNING, 0), (RunState.PASSED, 1)}
