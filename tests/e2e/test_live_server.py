import socket
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

import anyio
import pytest
import uvicorn
from fastapi import FastAPI
from httpx import AsyncClient, AsyncHTTPTransport, Limits, Response, Timeout
from pydantic import TypeAdapter
from pydantic_ai.models.function import FunctionModel

from eval_loop_studio.agent import PydanticCandidateGenerator
from eval_loop_studio.app import AppDependencies, create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.domain import RunState
from tests.system_helpers import (
    CandidateStep,
    FunctionScenario,
    SteppingClock,
    TrackingGenerator,
    persisted_detail,
    response_detail,
    task_for,
)

SOCKET_ADDRESS = TypeAdapter(tuple[str, int])


@dataclass(frozen=True, slots=True)
class LiveResponses:
    index: Response
    created: Response
    started: Response
    run_id: str


def live_app(
    database: Path,
    scenario: FunctionScenario,
) -> tuple[FastAPI, TrackingGenerator]:
    delegate = PydanticCandidateGenerator.from_model(
        FunctionModel(scenario.respond, model_name="live-function-v1")
    )
    generator = TrackingGenerator(delegate)
    app = create_app(
        AppSettings(db_path=database),
        AppDependencies(generator=generator, clock=SteppingClock()),
    )
    return app, generator


async def submit_live_flow(client: AsyncClient) -> LiveResponses:
    index = await client.get("/")
    created = await client.post(
        "/api/runs",
        headers={"Idempotency-Key": "live-create"},
        json=task_for("Ada").model_dump(mode="json"),
    )
    run_id = response_detail(created).run.run_id
    started = await client.post(
        f"/api/runs/{run_id}/start",
        headers={"Idempotency-Key": "live-start"},
        json={},
    )
    return LiveResponses(index, created, started, run_id)


@pytest.mark.anyio
async def test_random_port_live_server_closes_every_owned_resource() -> None:
    # Given
    scenario = FunctionScenario((CandidateStep("Ada"),))
    temporary_root: Path
    listener: socket.socket
    with TemporaryDirectory(prefix="eval-loop-live-") as directory:
        temporary_root = Path(directory)
        database = temporary_root / "ledger.sqlite3"
        app, generator = live_app(database, scenario)
        responses: LiveResponses | None = None
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(("127.0.0.1", 0))
            listener.listen(128)
            listener.settimeout(0.0)
            _, port = SOCKET_ADDRESS.validate_python(listener.getsockname())
            server = uvicorn.Server(
                uvicorn.Config(
                    app,
                    host="127.0.0.1",
                    port=port,
                    access_log=False,
                    log_level="warning",
                    lifespan="on",
                )
            )
            transport = AsyncHTTPTransport(
                retries=3,
                limits=Limits(
                    max_connections=20,
                    max_keepalive_connections=10,
                    keepalive_expiry=5.0,
                ),
            )

            # When
            try:
                with anyio.fail_after(10):
                    async with anyio.create_task_group() as task_group:
                        _ = task_group.start_soon(
                            partial(server.serve, sockets=[listener])
                        )
                        async with AsyncClient(
                            transport=transport,
                            base_url=f"http://127.0.0.1:{port}",
                            timeout=Timeout(
                                connect=2.0,
                                read=5.0,
                                write=5.0,
                                pool=2.0,
                            ),
                        ) as client:
                            responses = await submit_live_flow(client)
                        server.should_exit = True
            finally:
                server.should_exit = True

            # Then
            assert responses is not None
            assert port != 0
            assert responses.index.status_code == 200
            assert responses.created.status_code == 201
            assert responses.started.status_code == 202
            detail = persisted_detail(database, responses.run_id)
            assert detail.run.state is RunState.PASSED
            assert scenario.call_count == 1
            assert generator.closed is True
        finally:
            listener.close()
        assert listener.fileno() == -1
    assert not temporary_root.exists()
