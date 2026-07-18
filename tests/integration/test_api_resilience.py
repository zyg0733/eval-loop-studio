import gc
import warnings
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from eval_loop_studio.app import AppDependencies, create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.http_models import ProblemResponse
from eval_loop_studio.store import RunPage, RunStore
from tests.loop_helpers import FixedClock, ScriptedGenerator


@pytest.mark.anyio
async def test_unexpected_store_error_is_a_sanitized_secure_problem(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Given
    canary = "runtime-canary-must-not-leak"

    def fail_list(
        _store: RunStore,
        *,
        limit: int,
        offset: int,
    ) -> RunPage:
        _ = (limit, offset)
        raise RuntimeError(canary)

    monkeypatch.setattr(RunStore, "list_runs", fail_list)
    app = create_app(AppSettings(db_path=tmp_path / "ledger.sqlite3"))

    # When
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        response = await client.get("/api/runs")

    # Then
    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.headers["content-security-policy"].startswith("default-src")
    problem = ProblemResponse.model_validate_json(response.content)
    assert problem.code == "INTERNAL_ERROR"
    assert canary not in response.text


class InjectedLifespanError(RuntimeError):
    pass


@pytest.mark.anyio
async def test_exceptional_lifespan_closes_worker_memory_streams(
    tmp_path: Path,
) -> None:
    # Given
    app = create_app(AppSettings(db_path=tmp_path / "ledger.sqlite3"))

    # When
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always", ResourceWarning)
        with pytest.raises(BaseExceptionGroup):
            async with app.router.lifespan_context(app):
                raise InjectedLifespanError
        del app
        _ = gc.collect()

    # Then
    resource_warnings = tuple(
        warning for warning in captured if issubclass(warning.category, ResourceWarning)
    )
    assert resource_warnings == ()


@pytest.mark.anyio
async def test_lifespan_exit_closes_owned_generator(tmp_path: Path) -> None:
    # Given
    generator = ScriptedGenerator([])
    app = create_app(
        AppSettings(db_path=tmp_path / "ledger.sqlite3"),
        AppDependencies(generator=generator, clock=FixedClock()),
    )

    # When
    async with app.router.lifespan_context(app):
        pass

    # Then
    assert generator.closed is True
