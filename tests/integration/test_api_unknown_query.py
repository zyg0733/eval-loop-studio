from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest
from httpx import ASGITransport, AsyncClient

from eval_loop_studio.app import create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.http_models import ProblemResponse


@dataclass(frozen=True, slots=True)
class UnknownQueryCase:
    method: str
    path: str
    headers: tuple[tuple[str, str], ...]
    body: bytes


_UNKNOWN_QUERY_CASES: Final = (
    UnknownQueryCase("GET", "/health", (), b""),
    UnknownQueryCase(
        "POST",
        "/api/runs",
        (("Idempotency-Key", "unknown-query-create"),),
        b'{"goal":"A","checks":[{"kind":"contains","value":"A"}],"max_iterations":1}',
    ),
    UnknownQueryCase(
        "GET",
        "/api/runs/550e8400-e29b-41d4-a716-446655440000",
        (),
        b"",
    ),
    UnknownQueryCase(
        "POST",
        "/api/runs/550e8400-e29b-41d4-a716-446655440000/start",
        (("Idempotency-Key", "unknown-query-start"),),
        b"{}",
    ),
    UnknownQueryCase(
        "POST",
        "/api/runs/550e8400-e29b-41d4-a716-446655440000/cancel",
        (),
        b"",
    ),
)


@pytest.mark.anyio
@pytest.mark.parametrize("case", _UNKNOWN_QUERY_CASES)
async def test_endpoint_without_query_contract_rejects_unknown_query(
    tmp_path: Path,
    case: UnknownQueryCase,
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
        response = await client.request(
            case.method,
            f"{case.path}?evil=x",
            headers=headers,
            content=case.body,
        )

    # Then
    assert response.status_code == 422
    assert ProblemResponse.model_validate_json(response.content).code == (
        "VALIDATION_ERROR"
    )
