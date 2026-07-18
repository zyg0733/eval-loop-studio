from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest
from httpx import ASGITransport, AsyncClient

from eval_loop_studio.agent import (
    GenerationFailure,
    GenerationFailureCode,
    GenerationResult,
)
from eval_loop_studio.app import AppDependencies, create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.domain import RunState
from eval_loop_studio.http_models import ProblemResponse
from eval_loop_studio.store_models import RunDetail
from tests.integration.test_api_idempotency import valid_task
from tests.loop_helpers import FixedClock, ScriptedGenerator, generated


@dataclass(frozen=True, slots=True)
class TerminalCancelCase:
    result: GenerationResult
    state: RunState


_TERMINAL_CASES: Final = (
    TerminalCancelCase(generated("wrong"), RunState.EXHAUSTED),
    TerminalCancelCase(
        GenerationFailure(
            code=GenerationFailureCode.PROVIDER,
            message="The model provider request failed",
        ),
        RunState.FAILED,
    ),
)


async def _complete_run(database: Path, result: GenerationResult) -> str:
    generator = ScriptedGenerator([result])
    app = create_app(
        AppSettings(db_path=database),
        AppDependencies(generator=generator, clock=FixedClock()),
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        created = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": f"terminal-{result.__class__.__name__}"},
            json=valid_task().model_dump(mode="json"),
        )
        run_id = RunDetail.model_validate_json(created.content).run.run_id
        _ = await client.post(
            f"/api/runs/{run_id}/start",
            headers={"Idempotency-Key": "terminal-start"},
            json={},
        )
    return run_id


@pytest.mark.anyio
@pytest.mark.parametrize("case", _TERMINAL_CASES)
async def test_cancel_rejects_exhausted_and_failed_runs(
    tmp_path: Path,
    case: TerminalCancelCase,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    run_id = await _complete_run(database, case.result)
    app = create_app(AppSettings(db_path=database))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        detail_response = await client.get(f"/api/runs/{run_id}")
        assert RunDetail.model_validate_json(detail_response.content).run.state == (
            case.state
        )

        # When
        response = await client.post(f"/api/runs/{run_id}/cancel")

    # Then
    assert response.status_code == 409
    assert ProblemResponse.model_validate_json(response.content).code == "INVALID_STATE"
