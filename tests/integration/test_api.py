from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from eval_loop_studio.app import create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.domain import TaskSpec
from eval_loop_studio.store import RunPage
from eval_loop_studio.store_models import RunDetail


def task_spec() -> TaskSpec:
    return TaskSpec.model_validate(
        {
            "goal": "Return Ada",
            "checks": [{"kind": "contains", "value": "Ada"}],
            "max_iterations": 1,
        }
    )


@pytest.mark.anyio
async def test_health_reports_ready_local_services_without_model_details(
    tmp_path: Path,
) -> None:
    # Given
    app = create_app(AppSettings(db_path=tmp_path / "ledger.sqlite3"))

    # When
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        response = await client.get("/health")

    # Then
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "runtime": "demo",
        "database": "ok",
        "worker": "ready",
    }
    assert "model" not in response.text.lower()
    assert "key" not in response.text.lower()


@pytest.mark.anyio
async def test_create_returns_draft_detail_and_location(tmp_path: Path) -> None:
    # Given
    app = create_app(AppSettings(db_path=tmp_path / "ledger.sqlite3"))

    # When
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        response = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "create-one"},
            json=task_spec().model_dump(mode="json"),
        )

    # Then
    detail = RunDetail.model_validate_json(response.content)
    assert response.status_code == 201
    assert response.headers["location"] == f"/api/runs/{detail.run.run_id}"
    assert detail.run.state == "DRAFT"
    assert detail.run.task == task_spec()
    assert detail.attempts == ()


@pytest.mark.anyio
async def test_detail_returns_persisted_run_and_receipts(tmp_path: Path) -> None:
    # Given
    app = create_app(AppSettings(db_path=tmp_path / "ledger.sqlite3"))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        created = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "create-detail"},
            json=task_spec().model_dump(mode="json"),
        )
        run_id = RunDetail.model_validate_json(created.content).run.run_id

        # When
        response = await client.get(f"/api/runs/{run_id}")

    # Then
    assert response.status_code == 200
    assert response.content == created.content


@pytest.mark.anyio
async def test_start_returns_the_stored_queued_detail(tmp_path: Path) -> None:
    # Given
    app = create_app(AppSettings(db_path=tmp_path / "ledger.sqlite3"))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        created = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "create-start"},
            json=task_spec().model_dump(mode="json"),
        )
        run_id = RunDetail.model_validate_json(created.content).run.run_id

        # When
        response = await client.post(
            f"/api/runs/{run_id}/start",
            headers={"Idempotency-Key": "start-one"},
            json={},
        )

    # Then
    assert response.status_code == 202
    detail = RunDetail.model_validate_json(response.content)
    assert detail.run.state == "QUEUED"
    assert detail.attempts == ()


@pytest.mark.anyio
async def test_list_returns_descending_summaries_without_attempt_bodies(
    tmp_path: Path,
) -> None:
    # Given
    app = create_app(AppSettings(db_path=tmp_path / "ledger.sqlite3"))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        first = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "create-list-one"},
            json=task_spec().model_dump(mode="json"),
        )
        second = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "create-list-two"},
            json=task_spec().model_dump(mode="json"),
        )

        # When
        response = await client.get("/api/runs?limit=1&offset=0")

    # Then
    page = RunPage.model_validate_json(response.content)
    first_detail = RunDetail.model_validate_json(first.content)
    second_detail = RunDetail.model_validate_json(second.content)
    assert response.status_code == 200
    assert page.total == 2
    assert page.limit == 1
    assert page.offset == 0
    assert page.items[0].run_id == second_detail.run.run_id
    assert page.items[0].run_id != first_detail.run.run_id
    assert '"attempts"' not in response.text
    assert '"checks"' not in response.text
    assert '"candidate"' not in response.text


@pytest.mark.anyio
async def test_cancel_draft_returns_cancelled_detail(tmp_path: Path) -> None:
    # Given
    app = create_app(AppSettings(db_path=tmp_path / "ledger.sqlite3"))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        created = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "create-cancel"},
            json=task_spec().model_dump(mode="json"),
        )
        run_id = RunDetail.model_validate_json(created.content).run.run_id

        # When
        response = await client.post(f"/api/runs/{run_id}/cancel")

    # Then
    assert response.status_code == 200
    detail = RunDetail.model_validate_json(response.content)
    assert detail.run.state == "CANCELLED"
    assert detail.run.cancel_requested is True
