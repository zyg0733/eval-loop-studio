from pathlib import Path
from typing import assert_never

import anyio
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic_ai import models

from eval_loop_studio.app import create_app
from eval_loop_studio.domain import GeneratedAttemptReceipt, RunState
from eval_loop_studio.store_models import RunDetail


@pytest.mark.anyio
async def test_default_demo_reaches_passed_through_the_real_app_wiring(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    monkeypatch.setenv("EVAL_LOOP_DB_PATH", str(database))
    for variable in (
        "EVAL_LOOP_MODE",
        "EVAL_LOOP_OPENAI_MODEL",
        "EVAL_LOOP_OPENAI_API_KEY",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(variable, raising=False)
    assert models.ALLOW_MODEL_REQUESTS is False
    app = create_app()
    terminal_detail: RunDetail | None = None

    # When
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        health = await client.get("/health")
        created = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "default-demo-create"},
            json={
                "goal": "Return a JSON object with the name Ada",
                "checks": [
                    {"kind": "valid_json"},
                    {"kind": "json_has_keys", "keys": ["name"]},
                    {"kind": "contains", "value": '"Ada"'},
                ],
                "max_iterations": 1,
            },
        )
        created_detail = RunDetail.model_validate_json(created.content)
        started = await client.post(
            f"/api/runs/{created_detail.run.run_id}/start",
            headers={"Idempotency-Key": "default-demo-start"},
            json={},
        )
        tutorial = await client.get("/tutorial")

        with anyio.fail_after(2):
            while True:
                response = await client.get(f"/api/runs/{created_detail.run.run_id}")
                assert response.status_code == 200
                current = RunDetail.model_validate_json(response.content)
                match current.run.state:
                    case (
                        RunState.PASSED
                        | RunState.EXHAUSTED
                        | RunState.FAILED
                        | RunState.CANCELLED
                        | RunState.INTERRUPTED
                    ):
                        terminal_detail = current
                        break
                    case RunState.DRAFT | RunState.QUEUED | RunState.RUNNING:
                        continue
                    case unreachable:
                        assert_never(unreachable)

    # Then
    assert health.json()["runtime"] == "demo"
    assert created.status_code == 201
    assert started.status_code == 202
    assert tutorial.status_code == 200
    assert terminal_detail is not None
    assert terminal_detail.run.state is RunState.PASSED
    assert len(terminal_detail.attempts) == 1
    receipt = terminal_detail.attempts[0]
    assert isinstance(receipt, GeneratedAttemptReceipt)
    assert receipt.candidate == '{"name":"Ada"}'
    assert receipt.passed is True

    for suffix in ("", "-wal", "-shm"):
        artifact = anyio.Path(f"{database}{suffix}")
        await artifact.unlink(missing_ok=True)
        assert not await artifact.exists()
