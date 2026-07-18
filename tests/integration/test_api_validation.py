from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from eval_loop_studio.app import create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.http_models import ProblemResponse
from eval_loop_studio.store_models import RunDetail
from tests.integration.test_api_idempotency import valid_task


@pytest.mark.anyio
@pytest.mark.parametrize(
    "key",
    [b"", b"has space", b"caf\xc3\xa9", b"x" * 129],
)
async def test_create_rejects_invalid_idempotency_keys(
    tmp_path: Path,
    key: bytes,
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
        response = await client.post(
            "/api/runs",
            headers=[(b"Idempotency-Key", key)],
            json=valid_task().model_dump(mode="json"),
        )

    # Then
    assert response.status_code == 422
    assert ProblemResponse.model_validate_json(response.content).code == (
        "VALIDATION_ERROR"
    )


@pytest.mark.anyio
@pytest.mark.parametrize(
    "run_id",
    [
        "not-a-uuid",
        "550E8400-E29B-41D4-A716-446655440000",
        "550e8400-e29b-11d4-a716-446655440000",
    ],
)
async def test_detail_rejects_noncanonical_uuid4(
    tmp_path: Path,
    run_id: str,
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
        response = await client.get(f"/api/runs/{run_id}")

    # Then
    assert response.status_code == 422
    assert ProblemResponse.model_validate_json(response.content).code == (
        "VALIDATION_ERROR"
    )


@pytest.mark.anyio
async def test_detail_returns_problem_for_unknown_canonical_uuid4(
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
        response = await client.get("/api/runs/550e8400-e29b-41d4-a716-446655440000")

    # Then
    assert response.status_code == 404
    assert ProblemResponse.model_validate_json(response.content).code == "RUN_NOT_FOUND"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("query", "expected_status"),
    [
        ("limit=0", 422),
        ("limit=101", 422),
        ("offset=-1", 422),
        ("offset=10001", 422),
        ("evil=x", 422),
        ("limit=1.0", 422),
        ("limit=01", 422),
        ("offset=00", 422),
        ("limit=1&limit=2", 422),
        ("offset=0&offset=1", 422),
        ("limit=100&offset=10000", 200),
    ],
)
async def test_list_enforces_exact_pagination_bounds(
    tmp_path: Path,
    query: str,
    expected_status: int,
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
        response = await client.get(f"/api/runs?{query}")

    # Then
    assert response.status_code == expected_status
    if expected_status == 422:
        assert ProblemResponse.model_validate_json(response.content).code == (
            "VALIDATION_ERROR"
        )


@pytest.mark.anyio
async def test_start_requires_an_explicit_empty_json_object(tmp_path: Path) -> None:
    # Given
    app = create_app(AppSettings(db_path=tmp_path / "ledger.sqlite3"))
    task = valid_task()
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        created = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "create-empty-body"},
            json=task.model_dump(mode="json"),
        )
        run_id = RunDetail.model_validate_json(created.content).run.run_id

        # When
        response = await client.post(
            f"/api/runs/{run_id}/start",
            headers={"Idempotency-Key": "start-extra-body"},
            json={"model": "forbidden"},
        )

    # Then
    assert response.status_code == 422
    assert ProblemResponse.model_validate_json(response.content).code == (
        "VALIDATION_ERROR"
    )
