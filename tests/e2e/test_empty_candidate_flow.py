from pathlib import Path

import pytest

from eval_loop_studio.domain import RunState, TaskSpec
from tests.system_helpers import (
    CandidateStep,
    FunctionScenario,
    assert_terminal,
    open_product,
    response_detail,
)


@pytest.mark.anyio
async def test_empty_generated_candidate_remains_present_across_api_and_web_shell(
    tmp_path: Path,
) -> None:
    database = tmp_path / "ledger.sqlite3"
    task = TaskSpec.model_validate(
        {
            "goal": "Return an empty candidate",
            "checks": [{"kind": "max_chars", "value": 0}],
            "max_iterations": 1,
        }
    )

    async with open_product(
        database, FunctionScenario((CandidateStep(""),))
    ) as product:
        created = await product.create(task, "create-empty-candidate")
        run_id = response_detail(created).run.run_id
        _ = await product.start(run_id, "start-empty-candidate")

    async with open_product(database, FunctionScenario(())) as reader:
        api_response = await reader.detail(run_id)
        run_page = await reader.client.get(f"/runs/{run_id}")

    detail = response_detail(api_response)
    assert_terminal(detail, RunState.PASSED, 1)
    assert detail.attempts[0].outcome == "GENERATED"
    assert detail.attempts[0].candidate == ""
    assert 'data-candidate-state="absent"' in run_page.text
    assert ">尚无候选</pre>" in run_page.text
    assert "候选为空字符串" not in run_page.text
