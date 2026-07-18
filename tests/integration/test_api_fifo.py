from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from eval_loop_studio.app import AppDependencies, create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.store_models import RunDetail
from tests.integration.test_api_idempotency import valid_task
from tests.loop_helpers import FixedClock, GatedGenerator, generated


@pytest.mark.anyio
async def test_two_api_runs_complete_in_single_worker_fifo_order(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    generator = GatedGenerator([generated("first"), generated("second")])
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
        first = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "fifo-create-first"},
            json=valid_task("first").model_dump(mode="json"),
        )
        first_id = RunDetail.model_validate_json(first.content).run.run_id
        _ = await client.post(
            f"/api/runs/{first_id}/start",
            headers={"Idempotency-Key": "fifo-start-first"},
            json={},
        )
        await generator.started.wait()

        second = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "fifo-create-second"},
            json=valid_task("second").model_dump(mode="json"),
        )
        second_id = RunDetail.model_validate_json(second.content).run.run_id

        # When
        _ = await client.post(
            f"/api/runs/{second_id}/start",
            headers={"Idempotency-Key": "fifo-start-second"},
            json={},
        )
        generator.release.set()

    # Then
    assert tuple(context.task.goal for context in generator.contexts) == (
        "Return first",
        "Return second",
    )
    restarted = create_app(AppSettings(db_path=database))
    async with (
        restarted.router.lifespan_context(restarted),
        AsyncClient(
            transport=ASGITransport(app=restarted),
            base_url="http://test",
        ) as client,
    ):
        first_detail = await client.get(f"/api/runs/{first_id}")
        second_detail = await client.get(f"/api/runs/{second_id}")
    assert RunDetail.model_validate_json(first_detail.content).run.state == "PASSED"
    assert RunDetail.model_validate_json(second_detail.content).run.state == "PASSED"
