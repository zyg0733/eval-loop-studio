from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest
from httpx import ASGITransport, AsyncClient

from eval_loop_studio.app import create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.http_models import ProblemResponse


@dataclass(frozen=True, slots=True)
class RouteIdCase:
    path: str
    headers: tuple[tuple[str, str], ...]
    body: bytes
    status_code: int
    code: str


_ROUTE_ID_CASES: Final = (
    RouteIdCase(
        "/api/runs/not-a-uuid/start",
        (("Idempotency-Key", "invalid-start-id"),),
        b"{}",
        422,
        "VALIDATION_ERROR",
    ),
    RouteIdCase(
        "/api/runs/550e8400-e29b-41d4-a716-446655440000/start",
        (("Idempotency-Key", "unknown-start-id"),),
        b"{}",
        404,
        "RUN_NOT_FOUND",
    ),
    RouteIdCase(
        "/api/runs/not-a-uuid/cancel",
        (),
        b"",
        422,
        "VALIDATION_ERROR",
    ),
    RouteIdCase(
        "/api/runs/550e8400-e29b-41d4-a716-446655440000/cancel",
        (),
        b"",
        404,
        "RUN_NOT_FOUND",
    ),
)


@pytest.mark.anyio
@pytest.mark.parametrize("case", _ROUTE_ID_CASES)
async def test_start_and_cancel_apply_route_specific_uuid_contract(
    tmp_path: Path,
    case: RouteIdCase,
) -> None:
    # Given
    app = create_app(AppSettings(db_path=tmp_path / "ledger.sqlite3"))
    headers = (*case.headers, ("Content-Type", "application/json"))

    # When
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        response = await client.post(case.path, headers=headers, content=case.body)

    # Then
    assert response.status_code == case.status_code
    assert ProblemResponse.model_validate_json(response.content).code == case.code
