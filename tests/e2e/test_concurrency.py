from __future__ import annotations

from typing import TYPE_CHECKING

import anyio
import pytest

from eval_loop_studio.domain import RunState
from eval_loop_studio.http_models import ProblemResponse
from tests.system_helpers import (
    CandidateStep,
    FunctionScenario,
    captured_contexts,
    open_product,
    persisted_detail,
    response_detail,
    task_for,
)

if TYPE_CHECKING:
    from pathlib import Path

    from httpx import Response


@pytest.mark.anyio
async def test_create_key_reuse_with_new_fingerprint_is_rejected(
    tmp_path: Path,
) -> None:
    # Given
    scenario = FunctionScenario(())

    # When
    async with open_product(tmp_path / "ledger.sqlite3", scenario) as product:
        original = await product.create(task_for("Ada"), "same-create-key")
        conflict = await product.create(task_for("Grace"), "same-create-key")

    # Then
    assert original.status_code == 201
    assert conflict.status_code == 409
    problem = ProblemResponse.model_validate_json(conflict.content)
    assert problem.code == "IDEMPOTENCY_CONFLICT"
    assert scenario.call_count == 0


@pytest.mark.anyio
async def test_same_key_concurrent_starts_replay_byte_identical_response(
    tmp_path: Path,
) -> None:
    # Given
    scenario = FunctionScenario((CandidateStep("Ada"),), gate_call=1)
    responses: list[Response] = []

    # When
    try:
        async with open_product(tmp_path / "ledger.sqlite3", scenario) as product:
            created = await product.create(task_for("Ada"), "create-same-key")
            run_id = response_detail(created).run.run_id

            async def submit() -> None:
                responses.append(await product.start(run_id, "same-start-key"))

            async with anyio.create_task_group() as task_group:
                _ = task_group.start_soon(submit)
                _ = task_group.start_soon(submit)
            with anyio.fail_after(2):
                await scenario.started.wait()
            scenario.release.set()
    finally:
        scenario.release.set()

    # Then
    assert [response.status_code for response in responses] == [202, 202]
    assert responses[0].content == responses[1].content
    assert scenario.call_count == 1


@pytest.mark.anyio
async def test_different_key_concurrent_starts_accept_once_and_call_once(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    scenario = FunctionScenario((CandidateStep("Ada"),), gate_call=1)
    responses: list[Response] = []

    # When
    try:
        async with open_product(database, scenario) as product:
            created = await product.create(task_for("Ada"), "create-different-key")
            run_id = response_detail(created).run.run_id

            async def submit(key: str) -> None:
                responses.append(await product.start(run_id, key))

            async with anyio.create_task_group() as task_group:
                _ = task_group.start_soon(submit, "start-a")
                _ = task_group.start_soon(submit, "start-b")
            with anyio.fail_after(2):
                await scenario.started.wait()
            scenario.release.set()
    finally:
        scenario.release.set()

    # Then
    assert sorted(response.status_code for response in responses) == [202, 409]
    conflict = next(response for response in responses if response.status_code == 409)
    assert ProblemResponse.model_validate_json(conflict.content).code == "INVALID_STATE"
    assert scenario.call_count == 1
    assert persisted_detail(database, run_id).run.state is RunState.PASSED


@pytest.mark.anyio
async def test_two_distinct_runs_remain_fifo_under_single_worker_backpressure(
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
            first = await product.create(task_for("first"), "create-first")
            first_id = response_detail(first).run.run_id
            _ = await product.start(first_id, "start-first")
            with anyio.fail_after(2):
                await scenario.started.wait()
            second = await product.create(task_for("second"), "create-second")
            second_id = response_detail(second).run.run_id
            _ = await product.start(second_id, "start-second")
            waiting = response_detail(await product.detail(second_id))
            scenario.release.set()
    finally:
        scenario.release.set()

    # Then
    assert waiting.run.state is RunState.QUEUED
    assert tuple(context.task.goal for context in captured_contexts(scenario)) == (
        "Return first",
        "Return second",
    )
    assert persisted_detail(database, first_id).run.state is RunState.PASSED
    assert persisted_detail(database, second_id).run.state is RunState.PASSED
