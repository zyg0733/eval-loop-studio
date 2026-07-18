from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from eval_loop_studio.app import create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.http_models import ProblemResponse
from eval_loop_studio.store import RunPage
from eval_loop_studio.store_models import RunDetail
from tests.integration.test_api_idempotency import valid_task


@pytest.mark.anyio
async def test_create_requires_idempotency_header(tmp_path: Path) -> None:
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
            json=valid_task().model_dump(mode="json"),
        )

    # Then
    assert response.status_code == 422
    assert ProblemResponse.model_validate_json(response.content).code == (
        "VALIDATION_ERROR"
    )


@pytest.mark.anyio
async def test_start_requires_idempotency_header(tmp_path: Path) -> None:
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
            headers={"Idempotency-Key": "create-required-start"},
            json=valid_task().model_dump(mode="json"),
        )
        run_id = RunDetail.model_validate_json(created.content).run.run_id

        # When
        response = await client.post(f"/api/runs/{run_id}/start", json={})

    # Then
    assert response.status_code == 422
    assert ProblemResponse.model_validate_json(response.content).code == (
        "VALIDATION_ERROR"
    )


@pytest.mark.anyio
async def test_start_requires_json_body(tmp_path: Path) -> None:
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
            headers={"Idempotency-Key": "create-required-body"},
            json=valid_task().model_dump(mode="json"),
        )
        run_id = RunDetail.model_validate_json(created.content).run.run_id

        # When
        response = await client.post(
            f"/api/runs/{run_id}/start",
            headers={"Idempotency-Key": "start-without-body"},
        )

    # Then
    assert response.status_code == 422
    assert ProblemResponse.model_validate_json(response.content).code == (
        "VALIDATION_ERROR"
    )


@pytest.mark.anyio
async def test_list_uses_documented_pagination_defaults(tmp_path: Path) -> None:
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
        response = await client.get("/api/runs")

    # Then
    page = RunPage.model_validate_json(response.content)
    assert response.status_code == 200
    assert page.limit == 20
    assert page.offset == 0


@pytest.mark.anyio
async def test_create_rejects_unknown_task_field_by_itself(tmp_path: Path) -> None:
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
            headers={
                "Idempotency-Key": "unknown-task-field",
                "Content-Type": "application/json",
            },
            content=(
                b'{"goal":"A","checks":[{"kind":"contains","value":"A"}],'
                b'"max_iterations":1,"model":"forbidden"}'
            ),
        )

    # Then
    assert response.status_code == 422
    assert ProblemResponse.model_validate_json(response.content).code == (
        "VALIDATION_ERROR"
    )


@pytest.mark.anyio
@pytest.mark.parametrize("body", [b"null", b"[]", b'"text"', b"1"])
async def test_start_rejects_non_object_json_body(
    tmp_path: Path,
    body: bytes,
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
        created = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "create-start-body-shape"},
            json=valid_task().model_dump(mode="json"),
        )
        run_id = RunDetail.model_validate_json(created.content).run.run_id

        # When
        response = await client.post(
            f"/api/runs/{run_id}/start",
            headers={
                "Idempotency-Key": "start-body-shape",
                "Content-Type": "application/json",
            },
            content=body,
        )

    # Then
    assert response.status_code == 422
    assert ProblemResponse.model_validate_json(response.content).code == (
        "VALIDATION_ERROR"
    )
