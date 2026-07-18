from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.openapi.models import OpenAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from eval_loop_studio.app import create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.http_errors import install_exception_handlers
from eval_loop_studio.web import build_web_router

PROJECT = Path(__file__).parents[2]
API_PATHS = {
    "/health",
    "/api/runs",
    "/api/runs/{run_id}",
    "/api/runs/{run_id}/start",
    "/api/runs/{run_id}/cancel",
}
WEB_PATHS = {"/", "/tutorial", "/runs/{run_id}"}


def assert_security_headers(response_headers: dict[str, str]) -> None:
    csp = response_headers["content-security-policy"]
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp
    assert "style-src 'self'" in csp
    assert "connect-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert response_headers["x-content-type-options"] == "nosniff"
    assert response_headers["x-frame-options"] == "DENY"
    assert response_headers["cache-control"] == "no-store"


def test_production_app_installs_one_web_surface_without_changing_openapi(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    app = create_app(AppSettings(db_path=tmp_path / "ledger.sqlite3"))
    route_names = [
        route.name for route in build_web_router().routes if isinstance(route, APIRoute)
    ]
    openapi = OpenAPI.model_validate(app.openapi())

    assert route_names.count("_index") == 1
    assert route_names.count("_run") == 1
    assert route_names.count("_tutorial") == 1
    assert (PROJECT / "src" / "eval_loop_studio" / "app.py").read_text().count(
        "install_web(app)"
    ) == 1
    assert openapi.paths is not None
    assert set(openapi.paths) == API_PATHS
    assert WEB_PATHS.isdisjoint(openapi.paths)

    with TestClient(app) as client:
        responses = (
            client.get("/"),
            client.get("/runs/123e4567-e89b-42d3-a456-426614174000"),
            client.get("/static/styles.css"),
            client.get("/static/app.js"),
            client.get("/tutorial"),
        )

    assert all(response.status_code == 200 for response in responses)
    for response in responses:
        assert_security_headers(dict(response.headers))
    tutorial = responses[-1]
    assert tutorial.headers["content-type"] == "text/markdown; charset=utf-8"
    assert tutorial.text == (PROJECT / "docs" / "tutorial.md").read_text()


def test_missing_tutorial_returns_a_sanitized_problem_without_a_path(
    tmp_path: Path,
) -> None:
    missing_path = tmp_path / "private" / "missing-tutorial.md"
    app = FastAPI()
    app.include_router(build_web_router(tutorial_path=missing_path))
    install_exception_handlers(app)

    response = TestClient(app).get("/tutorial")

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json() == {
        "type": "urn:eval-loop-studio:problem:run-not-found",
        "title": "Resource Not Found",
        "status": 404,
        "detail": "The requested resource does not exist",
        "code": "RUN_NOT_FOUND",
    }
    assert str(tmp_path) not in response.text
