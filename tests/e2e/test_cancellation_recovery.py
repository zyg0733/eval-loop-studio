from pathlib import Path

import anyio
import pytest

from eval_loop_studio.domain import GeneratedAttemptReceipt, RunState
from tests.integration.store_helpers import create_draft, make_store, queue_run
from tests.system_helpers import (
    CandidateStep,
    FunctionScenario,
    SteppingClock,
    assert_terminal,
    open_product,
    persisted_detail,
    response_detail,
    task_for,
)


@pytest.mark.anyio
async def test_draft_cancel_is_immediate_without_a_model_request(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    scenario = FunctionScenario(())

    # When
    async with open_product(database, scenario) as product:
        created = await product.create(task_for("Ada"), "create-draft-cancel")
        run_id = response_detail(created).run.run_id
        cancelled = await product.cancel(run_id)

    # Then
    assert cancelled.status_code == 200
    assert response_detail(cancelled).run.state is RunState.CANCELLED
    assert_terminal(persisted_detail(database, run_id), RunState.CANCELLED, 0)
    assert scenario.call_count == 0


@pytest.mark.anyio
async def test_queued_cancel_while_first_run_backpressures_worker(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    scenario = FunctionScenario(
        (CandidateStep("first"), CandidateStep("second")),
        gate_call=1,
    )

    # When
    try:
        async with open_product(database, scenario) as product:
            blocker = await product.create(task_for("first"), "create-blocker")
            blocker_id = response_detail(blocker).run.run_id
            _ = await product.start(blocker_id, "start-blocker")
            with anyio.fail_after(2):
                await scenario.started.wait()
            queued = await product.create(task_for("second"), "create-queued")
            queued_id = response_detail(queued).run.run_id
            _ = await product.start(queued_id, "start-queued")
            cancelled = await product.cancel(queued_id)
            scenario.release.set()
    finally:
        scenario.release.set()

    # Then
    assert cancelled.status_code == 200
    assert_terminal(persisted_detail(database, blocker_id), RunState.PASSED, 1)
    assert_terminal(persisted_detail(database, queued_id), RunState.CANCELLED, 0)
    assert scenario.call_count == 1


@pytest.mark.anyio
async def test_running_cancel_is_cooperative_and_stores_inflight_receipt(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    scenario = FunctionScenario((CandidateStep("wrong"),), gate_call=1)

    # When
    try:
        async with open_product(database, scenario) as product:
            created = await product.create(task_for("Ada"), "create-running-cancel")
            run_id = response_detail(created).run.run_id
            _ = await product.start(run_id, "start-running-cancel")
            with anyio.fail_after(2):
                await scenario.started.wait()
            requested = await product.cancel(run_id)
            scenario.release.set()
    finally:
        scenario.release.set()

    # Then
    assert requested.status_code == 202
    assert response_detail(requested).run.cancel_requested is True
    detail = persisted_detail(database, run_id)
    assert_terminal(detail, RunState.CANCELLED, 1)
    assert detail.attempts[0].candidate == "wrong"


@pytest.mark.anyio
async def test_cancel_request_wins_even_when_inflight_candidate_passes(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    scenario = FunctionScenario((CandidateStep("Ada"),), gate_call=1)

    # When
    try:
        async with open_product(database, scenario) as product:
            created = await product.create(task_for("Ada"), "create-cancel-pass")
            run_id = response_detail(created).run.run_id
            _ = await product.start(run_id, "start-cancel-pass")
            with anyio.fail_after(2):
                await scenario.started.wait()
            _ = await product.cancel(run_id)
            scenario.release.set()
    finally:
        scenario.release.set()

    # Then
    detail = persisted_detail(database, run_id)
    assert_terminal(detail, RunState.CANCELLED, 1)
    receipt = detail.attempts[0]
    assert isinstance(receipt, GeneratedAttemptReceipt)
    assert receipt.passed is True
    assert detail.run.terminal_error is None


@pytest.mark.anyio
async def test_restart_interrupts_queued_and_running_without_resuming(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    store = make_store(database)
    running_id = create_draft(store, task_for("running"), suffix="system-running")
    queued_id = create_draft(store, task_for("queued"), suffix="system-queued")
    queue_run(store, running_id, suffix="system-running")
    queue_run(store, queued_id, suffix="system-queued")
    assert store.claim_next(SteppingClock().now()) is not None
    scenario = FunctionScenario(())

    # When
    async with open_product(database, scenario) as product:
        running = await product.detail(str(running_id))
        queued = await product.detail(str(queued_id))

    # Then
    assert response_detail(running).run.state is RunState.INTERRUPTED
    assert response_detail(queued).run.state is RunState.INTERRUPTED
    assert scenario.call_count == 0
