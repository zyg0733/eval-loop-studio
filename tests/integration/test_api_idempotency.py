from pathlib import Path

import anyio
import pytest
from httpx import ASGITransport, AsyncClient, Response

from eval_loop_studio.app import AppDependencies, create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.domain import TaskSpec
from eval_loop_studio.http_models import ProblemResponse
from eval_loop_studio.store_models import RunDetail
from tests.loop_helpers import FixedClock, GatedGenerator, generated


def valid_task(value: str = "Ada") -> TaskSpec:
    return TaskSpec.model_validate(
        {
            "goal": f"Return {value}",
            "checks": [{"kind": "contains", "value": value}],
            "max_iterations": 1,
        }
    )


@pytest.mark.anyio
async def test_create_replays_exact_original_response_after_advance(
    tmp_path: Path,
) -> None:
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
        original = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "stable-create"},
            json=task.model_dump(mode="json"),
        )
        run_id = RunDetail.model_validate_json(original.content).run.run_id
        _started = await client.post(
            f"/api/runs/{run_id}/start",
            headers={"Idempotency-Key": "advance-run"},
            json={},
        )

        # When
        replay = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "stable-create"},
            json=task.model_dump(mode="json"),
        )

    # Then
    assert replay.status_code == original.status_code == 201
    assert replay.content == original.content
    assert replay.headers["location"] == original.headers["location"]


@pytest.mark.anyio
async def test_create_rejects_key_reuse_for_another_task(tmp_path: Path) -> None:
    # Given
    app = create_app(AppSettings(db_path=tmp_path / "ledger.sqlite3"))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        _original = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "conflicting-create"},
            json=valid_task("Ada").model_dump(mode="json"),
        )

        # When
        conflict = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "conflicting-create"},
            json=valid_task("Grace").model_dump(mode="json"),
        )

    # Then
    assert conflict.status_code == 409
    assert conflict.headers["content-type"].startswith("application/problem+json")
    problem = ProblemResponse.model_validate_json(conflict.content)
    assert problem.code == "IDEMPOTENCY_CONFLICT"


@pytest.mark.anyio
async def test_concurrent_same_key_starts_replay_one_queued_response(
    tmp_path: Path,
) -> None:
    # Given
    generator = GatedGenerator([generated("Ada")])
    app = create_app(
        AppSettings(db_path=tmp_path / "ledger.sqlite3"),
        AppDependencies(generator=generator, clock=FixedClock()),
    )
    responses: list[Response] = []

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        created = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "create-race-same"},
            json=valid_task().model_dump(mode="json"),
        )
        run_id = RunDetail.model_validate_json(created.content).run.run_id

        async def submit() -> None:
            responses.append(
                await client.post(
                    f"/api/runs/{run_id}/start",
                    headers={"Idempotency-Key": "same-start"},
                    json={},
                )
            )

        # When
        async with anyio.create_task_group() as task_group:
            _ = task_group.start_soon(submit)
            _ = task_group.start_soon(submit)
        await generator.started.wait()

        # Then
        assert [response.status_code for response in responses] == [202, 202]
        assert responses[0].content == responses[1].content
        assert len(generator.contexts) == 1
        generator.release.set()


@pytest.mark.anyio
async def test_concurrent_different_key_starts_yield_accept_and_conflict(
    tmp_path: Path,
) -> None:
    # Given
    generator = GatedGenerator([generated("Ada")])
    app = create_app(
        AppSettings(db_path=tmp_path / "ledger.sqlite3"),
        AppDependencies(generator=generator, clock=FixedClock()),
    )
    responses: list[Response] = []

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        created = await client.post(
            "/api/runs",
            headers={"Idempotency-Key": "create-race-different"},
            json=valid_task().model_dump(mode="json"),
        )
        run_id = RunDetail.model_validate_json(created.content).run.run_id

        async def submit(key: str) -> None:
            responses.append(
                await client.post(
                    f"/api/runs/{run_id}/start",
                    headers={"Idempotency-Key": key},
                    json={},
                )
            )

        # When
        async with anyio.create_task_group() as task_group:
            _ = task_group.start_soon(submit, "start-a")
            _ = task_group.start_soon(submit, "start-b")
        await generator.started.wait()

        # Then
        assert sorted(response.status_code for response in responses) == [202, 409]
        conflict = next(
            response for response in responses if response.status_code == 409
        )
        problem = ProblemResponse.model_validate_json(conflict.content)
        assert problem.code == "INVALID_STATE"
        assert len(generator.contexts) == 1
        generator.release.set()
