from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from eval_loop_studio.app import create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.store_models import RunDetail
from tests.integration.test_api_idempotency import valid_task


@pytest.mark.anyio
@pytest.mark.parametrize("key", ["x", "x" * 128])
async def test_create_accepts_exact_key_length_boundaries(
    tmp_path: Path,
    key: str,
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
            headers={"Idempotency-Key": key},
            json=valid_task().model_dump(mode="json"),
        )

    # Then
    assert response.status_code == 201
    assert RunDetail.model_validate_json(response.content).run.state == "DRAFT"


@pytest.mark.anyio
async def test_idempotency_keys_are_case_sensitive(tmp_path: Path) -> None:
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
        upper = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "CaseKey"},
            json=valid_task().model_dump(mode="json"),
        )
        lower = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "casekey"},
            json=valid_task().model_dump(mode="json"),
        )

    # Then
    upper_id = RunDetail.model_validate_json(upper.content).run.run_id
    lower_id = RunDetail.model_validate_json(lower.content).run.run_id
    assert upper.status_code == lower.status_code == 201
    assert upper_id != lower_id
