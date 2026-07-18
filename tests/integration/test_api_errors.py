from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from eval_loop_studio.app import create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.http_models import ProblemResponse


@pytest.mark.anyio
async def test_validation_error_is_a_sanitized_problem(tmp_path: Path) -> None:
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
            json={
                "goal": "secret-canary <script>alert(1)</script>",
                "checks": [{"kind": "shell", "value": "id"}],
                "max_iterations": 1,
                "model": "attacker-controlled",
            },
        )

    # Then
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json() == {
        "type": "urn:eval-loop-studio:problem:validation-error",
        "title": "Validation Error",
        "status": 422,
        "detail": "Request validation failed",
        "code": "VALIDATION_ERROR",
    }
    assert "secret-canary" not in response.text
    assert "attacker-controlled" not in response.text


@pytest.mark.anyio
async def test_every_response_has_restrictive_security_headers(tmp_path: Path) -> None:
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
    assert response.headers["content-security-policy"] == (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self'; connect-src 'self'; object-src 'none'; "
        "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    )
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["permissions-policy"] == (
        "camera=(), microphone=(), geolocation=()"
    )
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("method", "path", "status_code", "code"),
    [
        ("GET", "/missing-resource", 404, "RUN_NOT_FOUND"),
        ("DELETE", "/health", 405, "VALIDATION_ERROR"),
    ],
)
async def test_framework_errors_are_sanitized_problems(
    tmp_path: Path,
    method: str,
    path: str,
    status_code: int,
    code: str,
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
        response = await client.request(method, path)

    # Then
    problem = ProblemResponse.model_validate_json(response.content)
    assert response.status_code == status_code
    assert response.headers["content-type"].startswith("application/problem+json")
    assert problem.code == code
