from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from eval_loop_studio.app import AppDependencies, create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.http_models import ProblemResponse
from eval_loop_studio.store_models import RunDetail
from tests.integration.store_helpers import (
    create_draft,
    make_store,
    queue_run,
)
from tests.integration.test_api_idempotency import valid_task
from tests.loop_helpers import FixedClock, GatedGenerator, generated


@pytest.mark.anyio
async def test_cancel_queued_run_completes_immediately(tmp_path: Path) -> None:
    # Given
    generator = GatedGenerator([generated("Ada")])
    app = create_app(
        AppSettings(db_path=tmp_path / "ledger.sqlite3"),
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
            headers={"Idempotency-Key": "create-blocker"},
            json=valid_task().model_dump(mode="json"),
        )
        first_id = RunDetail.model_validate_json(first.content).run.run_id
        _ = await client.post(
            f"/api/runs/{first_id}/start",
            headers={"Idempotency-Key": "start-blocker"},
            json={},
        )
        await generator.started.wait()
        queued = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "create-queued"},
            json=valid_task().model_dump(mode="json"),
        )
        queued_id = RunDetail.model_validate_json(queued.content).run.run_id
        _ = await client.post(
            f"/api/runs/{queued_id}/start",
            headers={"Idempotency-Key": "start-queued"},
            json={},
        )

        # When
        response = await client.post(f"/api/runs/{queued_id}/cancel")
        generator.release.set()

    # Then
    detail = RunDetail.model_validate_json(response.content)
    assert response.status_code == 200
    assert detail.run.state == "CANCELLED"
    assert detail.attempts == ()


@pytest.mark.anyio
async def test_cancel_running_run_is_cooperative_then_repeatable(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    generator = GatedGenerator([generated("Ada")])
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
            headers={"Idempotency-Key": "create-running-cancel"},
            json=valid_task().model_dump(mode="json"),
        )
        run_id = RunDetail.model_validate_json(created.content).run.run_id
        _ = await client.post(
            f"/api/runs/{run_id}/start",
            headers={"Idempotency-Key": "start-running-cancel"},
            json={},
        )
        await generator.started.wait()

        # When
        requested = await client.post(f"/api/runs/{run_id}/cancel")
        generator.release.set()

    # Then
    requested_detail = RunDetail.model_validate_json(requested.content)
    assert requested.status_code == 202
    assert requested_detail.run.state == "RUNNING"
    assert requested_detail.run.cancel_requested is True

    restarted = create_app(AppSettings(db_path=database))
    async with (
        restarted.router.lifespan_context(restarted),
        AsyncClient(
            transport=ASGITransport(app=restarted),
            base_url="http://test",
        ) as client,
    ):
        repeated = await client.post(f"/api/runs/{run_id}/cancel")
    repeated_detail = RunDetail.model_validate_json(repeated.content)
    assert repeated.status_code == 200
    assert repeated_detail.run.state == "CANCELLED"
    assert len(repeated_detail.attempts) == 1


@pytest.mark.anyio
async def test_cancel_terminal_run_returns_invalid_state_problem(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    app = create_app(AppSettings(db_path=database))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        created = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "create-terminal"},
            json=valid_task().model_dump(mode="json"),
        )
        run_id = RunDetail.model_validate_json(created.content).run.run_id
        _ = await client.post(
            f"/api/runs/{run_id}/start",
            headers={"Idempotency-Key": "start-terminal"},
            json={},
        )

    restarted = create_app(AppSettings(db_path=database))
    async with (
        restarted.router.lifespan_context(restarted),
        AsyncClient(
            transport=ASGITransport(app=restarted),
            base_url="http://test",
        ) as client,
    ):
        # When
        response = await client.post(f"/api/runs/{run_id}/cancel")

    # Then
    assert response.status_code == 409
    assert ProblemResponse.model_validate_json(response.content).code == "INVALID_STATE"


@pytest.mark.anyio
async def test_cancel_interrupted_run_returns_invalid_state_problem(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    store = make_store(database)
    run_id = create_draft(store, valid_task(), suffix="api-interrupted")
    queue_run(store, run_id, suffix="api-interrupted")
    app = create_app(AppSettings(db_path=database))

    # When
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        response = await client.post(f"/api/runs/{run_id}/cancel")

    # Then
    assert response.status_code == 409
    assert ProblemResponse.model_validate_json(response.content).code == "INVALID_STATE"
