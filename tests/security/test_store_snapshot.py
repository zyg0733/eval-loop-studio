import sqlite3
from functools import partial
from pathlib import Path
from threading import Event

import anyio
import pytest
from anyio.to_thread import run_sync as run_sync_in_worker_thread

from eval_loop_studio.domain import RunState
from eval_loop_studio.store_codec import load_run as load_run_row
from eval_loop_studio.store_models import RunDetail, RunId, StoredRun
from tests.integration.store_helpers import (
    create_draft,
    generated_receipt,
    make_store,
    queue_run,
)
from tests.system_helpers import SteppingClock, task_for


@pytest.mark.anyio
async def test_detail_read_never_mixes_run_and_receipt_snapshots(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    clock = SteppingClock()
    run_id = create_draft(store, task_for("Ada"), suffix="snapshot-system")
    queue_run(store, run_id, suffix="snapshot-system")
    claimed = store.claim_next(clock.now())
    assert claimed is not None
    receipt = generated_receipt(claimed, attempt_no=1, passed=True)
    run_loaded = Event()
    resume_receipt_read = Event()
    snapshot: RunDetail | None = None

    def pause_after_run_read(
        connection: sqlite3.Connection,
        current_run_id: RunId,
    ) -> StoredRun | None:
        run = load_run_row(connection, current_run_id)
        run_loaded.set()
        assert resume_receipt_read.wait(timeout=2)
        return run

    monkeypatch.setattr("eval_loop_studio.store.load_run", pause_after_run_read)
    send, receive = anyio.create_memory_object_stream[RunDetail | None](1)

    async def read_detail() -> None:
        await send.send(await run_sync_in_worker_thread(store.get_run, run_id))

    # When
    try:
        async with anyio.create_task_group() as task_group:
            _ = task_group.start_soon(read_detail)
            with anyio.fail_after(2):
                loaded = await run_sync_in_worker_thread(
                    partial(run_loaded.wait, 2),
                )
            assert loaded is True
            _ = await run_sync_in_worker_thread(
                partial(
                    store.record_attempt,
                    run_id,
                    receipt,
                    recorded_at=clock.now(),
                )
            )
            resume_receipt_read.set()
            with anyio.fail_after(2):
                snapshot = await receive.receive()
    finally:
        resume_receipt_read.set()
        await send.aclose()
        await receive.aclose()

    # Then
    assert snapshot is not None
    observed = (snapshot.run.state, len(snapshot.attempts))
    assert observed in {(RunState.RUNNING, 0), (RunState.PASSED, 1)}
