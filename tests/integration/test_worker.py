from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import anyio
import pytest
from anyio.to_thread import run_sync as run_sync_in_worker_thread

from eval_loop_studio.agent import GenerationFailure, GenerationFailureCode
from eval_loop_studio.domain import RunState
from eval_loop_studio.store import RunStore
from eval_loop_studio.worker import LocalWorker, WorkerAlreadyRunningError
from tests.integration.store_helpers import (
    QUEUED_TIME,
    create_draft,
    make_store,
    make_task,
    queue_run,
)
from tests.loop_helpers import (
    FixedClock,
    GatedGenerator,
    ScriptedGenerator,
    generated,
)

if TYPE_CHECKING:
    from eval_loop_studio.store_models import RunDetail


@pytest.mark.anyio
async def test_worker_processes_one_wakeup_and_closes_cleanly(tmp_path: Path) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    generator = ScriptedGenerator([generated("Ada")])
    worker = LocalWorker(store, generator, FixedClock())
    run_id = create_draft(store, make_task(), suffix="worker-pass")

    # When
    async with anyio.create_task_group() as task_group:
        await worker.start(task_group)
        queue_run(store, run_id, suffix="worker-pass")
        worker.wake()
        await worker.aclose()

    # Then
    detail = store.get_run(run_id)
    assert detail is not None
    assert detail.run.state is RunState.PASSED
    assert len(detail.attempts) == 1
    assert generator.closed is True


@pytest.mark.anyio
@pytest.mark.parametrize("iteration", range(5))
async def test_busy_worker_preserves_fifo_and_coalesces_wakeups(
    tmp_path: Path,
    iteration: int,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    generator = GatedGenerator([generated("Ada"), generated("Ada")])
    worker = LocalWorker(store, generator, FixedClock())
    first_id = create_draft(
        store,
        make_task(),
        suffix=f"fifo-first-{iteration}",
    )
    second_id = create_draft(
        store,
        make_task(),
        suffix=f"fifo-second-{iteration}",
    )
    first_busy: RunDetail | None = None
    second_waiting: RunDetail | None = None

    # When
    async with anyio.create_task_group() as task_group:
        await worker.start(task_group)
        queue_run(store, first_id, suffix=f"fifo-first-{iteration}")
        queue_run(
            store,
            second_id,
            suffix=f"fifo-second-{iteration}",
            queued_at=QUEUED_TIME + timedelta(microseconds=1),
        )
        worker.wake()
        worker.wake()
        worker.wake()
        with anyio.fail_after(2):
            await generator.started.wait()
        first_busy = await run_sync_in_worker_thread(store.get_run, first_id)
        second_waiting = await run_sync_in_worker_thread(store.get_run, second_id)
        generator.release.set()
        await worker.aclose()

    # Then
    first_done = store.get_run(first_id)
    second_done = store.get_run(second_id)
    assert first_busy is not None
    assert first_busy.run.state is RunState.RUNNING
    assert second_waiting is not None
    assert second_waiting.run.state is RunState.QUEUED
    assert first_done is not None
    assert first_done.run.state is RunState.PASSED
    assert second_done is not None
    assert second_done.run.state is RunState.PASSED
    assert tuple(context.task.goal for context in generator.contexts) == (
        "Return Ada",
        "Return Ada",
    )


@pytest.mark.anyio
async def test_worker_polling_fallback_claims_work_without_a_wakeup(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    generator = GatedGenerator([generated("Ada")])
    worker = LocalWorker(store, generator, FixedClock())
    run_id = create_draft(store, make_task(), suffix="poll")

    # When
    async with anyio.create_task_group() as task_group:
        await worker.start(task_group)
        queue_run(store, run_id, suffix="poll")
        with anyio.fail_after(2):
            await generator.started.wait()
        generator.release.set()
        await worker.aclose()

    # Then
    detail = store.get_run(run_id)
    assert detail is not None
    assert detail.run.state is RunState.PASSED
    assert len(generator.contexts) == 1


@pytest.mark.anyio
async def test_worker_startup_interrupts_stale_work_without_resuming(
    tmp_path: Path,
) -> None:
    # Given
    database_path = tmp_path / "ledger.sqlite3"
    original = make_store(database_path)
    running_id = create_draft(original, make_task(), suffix="stale-running")
    queued_id = create_draft(original, make_task(), suffix="stale-queued")
    queue_run(original, running_id, suffix="stale-running")
    queue_run(original, queued_id, suffix="stale-queued")
    claimed = original.claim_next(FixedClock().now())
    assert claimed is not None
    generator = ScriptedGenerator([])
    restarted = RunStore(database_path)
    worker = LocalWorker(restarted, generator, FixedClock())

    # When
    async with anyio.create_task_group() as task_group:
        await worker.start(task_group)
        await worker.aclose()

    # Then
    running = restarted.get_run(running_id)
    queued = restarted.get_run(queued_id)
    assert running is not None
    assert running.run.state is RunState.INTERRUPTED
    assert queued is not None
    assert queued.run.state is RunState.INTERRUPTED
    assert generator.contexts == []


@pytest.mark.anyio
async def test_provider_failure_is_terminal_after_one_worker_call(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    failure = GenerationFailure(
        code=GenerationFailureCode.PROVIDER,
        message="The model provider request failed",
    )
    generator = ScriptedGenerator([failure])
    worker = LocalWorker(store, generator, FixedClock())
    run_id = create_draft(store, make_task(), suffix="provider")

    # When
    async with anyio.create_task_group() as task_group:
        await worker.start(task_group)
        queue_run(store, run_id, suffix="provider")
        worker.wake()
        await worker.aclose()

    # Then
    detail = store.get_run(run_id)
    assert detail is not None
    assert detail.run.state is RunState.FAILED
    assert detail.run.terminal_error == "PROVIDER"
    assert len(detail.attempts) == 1
    assert len(generator.contexts) == 1


@pytest.mark.anyio
async def test_worker_rejects_a_second_live_consumer(tmp_path: Path) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    generator = ScriptedGenerator([])
    worker = LocalWorker(store, generator, FixedClock())

    # When / Then
    async with anyio.create_task_group() as task_group:
        await worker.start(task_group)
        with pytest.raises(WorkerAlreadyRunningError):
            await worker.run()
        await worker.aclose()
