from pathlib import Path

import pytest

from eval_loop_studio.domain import RunState, TaskSpec
from tests.system_helpers import (
    CandidateStep,
    FunctionScenario,
    assert_terminal,
    open_product,
    persisted_detail,
    response_detail,
)


def output_limit_task() -> TaskSpec:
    return TaskSpec.model_validate(
        {
            "goal": "Return a bounded candidate",
            "checks": [{"kind": "max_chars", "value": 20_000}],
            "max_iterations": 1,
        }
    )


@pytest.mark.anyio
async def test_twenty_thousand_character_output_is_preserved_exactly(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    candidate = "x" * 20_000
    scenario = FunctionScenario((CandidateStep(candidate),))

    # When
    async with open_product(database, scenario) as product:
        created = await product.create(output_limit_task(), "create-20k")
        run_id = response_detail(created).run.run_id
        _ = await product.start(run_id, "start-20k")

    # Then
    detail = persisted_detail(database, run_id)
    assert_terminal(detail, RunState.PASSED, 1)
    assert detail.attempts[0].candidate == candidate
    assert len(detail.attempts[0].candidate or "") == 20_000
    assert scenario.call_count == 1


@pytest.mark.anyio
async def test_twenty_thousand_and_one_character_output_is_never_persisted(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    scenario = FunctionScenario((CandidateStep("x" * 20_001),))

    # When
    async with open_product(database, scenario) as product:
        created = await product.create(output_limit_task(), "create-20001")
        run_id = response_detail(created).run.run_id
        _ = await product.start(run_id, "start-20001")

    # Then
    detail = persisted_detail(database, run_id)
    assert_terminal(detail, RunState.FAILED, 1)
    receipt = detail.attempts[0]
    assert receipt.outcome == "INVALID_OUTPUT"
    assert receipt.candidate is None
    assert receipt.checks == ()
    assert scenario.call_count == 1
