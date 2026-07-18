from pathlib import Path
from typing import Final
from uuid import UUID

import pytest
from pydantic_ai import ModelAPIError

from tests.system_helpers import (
    CandidateStep,
    ErrorStep,
    FunctionScenario,
    open_product,
    response_detail,
    task_for,
)

SECRET_CANARY: Final = f"sk-{UUID('7d0c2a00-0000-4000-8000-000000000000').hex}"


@pytest.mark.anyio
async def test_environment_secret_never_crosses_product_boundaries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Given
    monkeypatch.setenv("OPENAI_API_KEY", SECRET_CANARY)
    database = tmp_path / "ledger.sqlite3"
    scenario = FunctionScenario((CandidateStep("Ada"),))
    response_bodies: list[bytes] = []

    # When
    async with open_product(database, scenario) as product:
        created = await product.create(task_for("Ada"), "create-canary")
        response_bodies.append(created.content)
        run_id = response_detail(created).run.run_id
        started = await product.start(run_id, "start-canary")
        response_bodies.append(started.content)
    async with open_product(database, FunctionScenario(())) as reader:
        responses = (
            await reader.client.get("/health"),
            await reader.client.get("/api/runs"),
            await reader.detail(run_id),
            await reader.client.get("/"),
            await reader.client.get(f"/runs/{run_id}"),
            await reader.client.get("/tutorial"),
            await reader.client.get("/static/app.js"),
            await reader.client.get("/static/styles.css"),
            await reader.client.get("/api/runs/00000000-0000-4000-8000-000000000000"),
        )
        response_bodies.extend(response.content for response in responses)

    # Then
    captured_model_boundary = repr((scenario.messages, scenario.agent_infos))
    assert SECRET_CANARY not in captured_model_boundary
    assert all(SECRET_CANARY.encode() not in body for body in response_bodies)
    assert SECRET_CANARY not in caplog.text
    for ledger_file in database.parent.glob(f"{database.name}*"):
        assert SECRET_CANARY.encode() not in ledger_file.read_bytes()


@pytest.mark.anyio
async def test_provider_error_body_secret_is_sanitized_before_receipt(
    tmp_path: Path,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    scenario = FunctionScenario(
        (ErrorStep(ModelAPIError("private-model", SECRET_CANARY)),)
    )

    # When
    async with open_product(database, scenario) as product:
        created = await product.create(task_for("Ada"), "create-secret-error")
        run_id = response_detail(created).run.run_id
        _ = await product.start(run_id, "start-secret-error")
    ledger_bytes = b"".join(
        path.read_bytes() for path in database.parent.glob(f"{database.name}*")
    )

    # Then
    assert SECRET_CANARY.encode() not in ledger_bytes
