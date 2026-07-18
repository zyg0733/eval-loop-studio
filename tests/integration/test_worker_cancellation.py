from functools import partial
from pathlib import Path

import anyio
import pytest
from anyio.to_thread import run_sync as run_sync_in_worker_thread

from eval_loop_studio.agent import GenerationFailure, GenerationFailureCode
from eval_loop_studio.domain import RunState
from eval_loop_studio.worker import LocalWorker
from tests.integration.store_helpers import (
    create_draft,
    make_store,
    make_task,
    queue_run,
)
from tests.loop_helpers import FixedClock, GatedGenerator, generated


@pytest.mark.anyio
async def test_cancellation_during_passing_generation_persists_then_wins(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    clock = FixedClock()
    generator = GatedGenerator([generated("Ada")])
    worker = LocalWorker(store, generator, clock)
    run_id = create_draft(store, make_task(), suffix="cancel-pass")

    # When
    async with anyio.create_task_group() as task_group:
        await worker.start(task_group)
        queue_run(store, run_id, suffix="cancel-pass")
        worker.wake()
        with anyio.fail_after(2):
            await generator.started.wait()
        _ = await run_sync_in_worker_thread(
            partial(store.cancel_run, run_id, cancelled_at=clock.now())
        )
        generator.release.set()
        await worker.aclose()

    # Then
    detail = store.get_run(run_id)
    assert detail is not None
    assert detail.run.state is RunState.CANCELLED
    assert detail.run.terminal_error is None
    assert len(detail.attempts) == 1
    assert detail.attempts[0].outcome == "GENERATED"
    assert detail.attempts[0].candidate == "Ada"
    assert len(generator.contexts) == 1


@pytest.mark.anyio
async def test_cancellation_during_generation_failure_persists_then_wins(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    clock = FixedClock()
    failure = GenerationFailure(
        code=GenerationFailureCode.PROVIDER,
        message="The model provider request failed",
    )
    generator = GatedGenerator([failure])
    worker = LocalWorker(store, generator, clock)
    run_id = create_draft(store, make_task(), suffix="cancel-provider")

    # When
    async with anyio.create_task_group() as task_group:
        await worker.start(task_group)
        queue_run(store, run_id, suffix="cancel-provider")
        worker.wake()
        with anyio.fail_after(2):
            await generator.started.wait()
        _ = await run_sync_in_worker_thread(
            partial(store.cancel_run, run_id, cancelled_at=clock.now())
        )
        generator.release.set()
        await worker.aclose()

    # Then
    detail = store.get_run(run_id)
    assert detail is not None
    assert detail.run.state is RunState.CANCELLED
    assert detail.run.terminal_error is None
    assert len(detail.attempts) == 1
    assert detail.attempts[0].outcome == "PROVIDER"
    assert detail.attempts[0].candidate is None
    assert detail.attempts[0].checks == ()
    assert len(generator.contexts) == 1
