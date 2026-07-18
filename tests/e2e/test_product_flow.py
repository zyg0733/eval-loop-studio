from pathlib import Path

import pytest
from pydantic_ai import ModelAPIError

from eval_loop_studio.domain import GeneratedAttemptReceipt, RunState
from tests.system_helpers import (
    CandidateStep,
    ErrorStep,
    FunctionScenario,
    assert_terminal,
    open_product,
    persisted_detail,
    response_detail,
    task_for,
)


@pytest.mark.anyio
async def test_pass_first_spans_http_worker_ledger_detail_and_web(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    scenario = FunctionScenario((CandidateStep("Ada"),))

    # When
    async with open_product(database, scenario) as product:
        index = await product.client.get("/")
        created = await product.create(task_for("Ada"), "create-pass-first")
        run_id = response_detail(created).run.run_id
        started = await product.start(run_id, "start-pass-first")

    # Then
    detail = persisted_detail(database, run_id)
    assert index.status_code == 200
    assert created.status_code == 201
    assert started.status_code == 202
    assert_terminal(detail, RunState.PASSED, 1)
    assert detail.attempts[0].candidate == "Ada"
    assert detail.attempts[0].passed is True
    assert scenario.call_count == 1
    async with open_product(database, FunctionScenario(())) as reader:
        api_detail = await reader.detail(run_id)
        run_page = await reader.client.get(f"/runs/{run_id}")
    assert api_detail.status_code == 200
    assert response_detail(api_detail) == detail
    assert run_page.status_code == 200
    assert f'data-run-id="{run_id}"' in run_page.text


@pytest.mark.anyio
async def test_failed_receipt_feedback_then_passes_on_second_request(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    scenario = FunctionScenario((CandidateStep("Grace"), CandidateStep("Ada")))

    # When
    async with open_product(database, scenario) as product:
        created = await product.create(
            task_for("Ada", max_iterations=2),
            "create-fail-pass",
        )
        run_id = response_detail(created).run.run_id
        _ = await product.start(run_id, "start-fail-pass")

    # Then
    detail = persisted_detail(database, run_id)
    assert_terminal(detail, RunState.PASSED, 2)
    first_receipt, second_receipt = detail.attempts
    assert isinstance(first_receipt, GeneratedAttemptReceipt)
    assert isinstance(second_receipt, GeneratedAttemptReceipt)
    assert (first_receipt.passed, second_receipt.passed) == (False, True)
    assert scenario.call_count == 2
    assert tuple(len(messages) for messages in scenario.messages) == (1, 1)


@pytest.mark.anyio
async def test_outer_budget_exhausts_after_exact_script_length(tmp_path: Path) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    scenario = FunctionScenario(
        (CandidateStep("wrong-1"), CandidateStep("wrong-2"), CandidateStep("wrong-3"))
    )

    # When
    async with open_product(database, scenario) as product:
        created = await product.create(
            task_for("Ada", max_iterations=3),
            "create-exhaust",
        )
        run_id = response_detail(created).run.run_id
        _ = await product.start(run_id, "start-exhaust")

    # Then
    detail = persisted_detail(database, run_id)
    assert_terminal(detail, RunState.EXHAUSTED, 3)
    assert all(
        isinstance(receipt, GeneratedAttemptReceipt) and not receipt.passed
        for receipt in detail.attempts
    )
    assert scenario.call_count == 3


@pytest.mark.anyio
async def test_generation_failure_is_sanitized_and_never_retried(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    scenario = FunctionScenario(
        (ErrorStep(ModelAPIError("private-model", "private provider failure")),)
    )

    # When
    async with open_product(database, scenario) as product:
        created = await product.create(task_for("Ada"), "create-failure")
        run_id = response_detail(created).run.run_id
        _ = await product.start(run_id, "start-failure")

    # Then
    detail = persisted_detail(database, run_id)
    assert_terminal(detail, RunState.FAILED, 1)
    receipt = detail.attempts[0]
    assert receipt.outcome == "PROVIDER"
    assert receipt.candidate is None
    assert receipt.checks == ()
    assert receipt.message == "The model provider request failed"
    assert "private" not in receipt.message
    assert scenario.call_count == 1
