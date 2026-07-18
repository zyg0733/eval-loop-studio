from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Lock
from typing import assert_never

import anyio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from pydantic_ai import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    RequestUsage,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from eval_loop_studio.agent import (
    CandidateGenerator,
    GenerationContext,
    GenerationResult,
    PydanticCandidateGenerator,
)
from eval_loop_studio.app import AppDependencies, create_app
from eval_loop_studio.config import AppSettings
from eval_loop_studio.domain import RunState, TaskSpec
from eval_loop_studio.store import RunStore, parse_run_id
from eval_loop_studio.store_models import RunDetail


@dataclass(frozen=True, slots=True)
class CandidateStep:
    candidate: str


@dataclass(frozen=True, slots=True)
class ErrorStep:
    error: Exception


type FunctionStep = CandidateStep | ErrorStep


class FunctionScenario:
    steps: tuple[FunctionStep, ...]
    messages: list[tuple[ModelMessage, ...]]
    agent_infos: list[AgentInfo]
    started: anyio.Event
    release: anyio.Event
    gate_call: int | None
    _next_step: int

    def __init__(
        self,
        steps: tuple[FunctionStep, ...],
        *,
        gate_call: int | None = None,
    ) -> None:
        self.steps = steps
        self.messages = []
        self.agent_infos = []
        self.started = anyio.Event()
        self.release = anyio.Event()
        self.gate_call = gate_call
        self._next_step = 0

    @property
    def call_count(self) -> int:
        return len(self.messages)

    async def respond(
        self,
        messages: list[ModelMessage],
        agent_info: AgentInfo,
    ) -> ModelResponse:
        self.messages.append(tuple(messages))
        self.agent_infos.append(agent_info)
        call_number = len(self.messages)
        if self.gate_call == call_number:
            self.started.set()
            await self.release.wait()
        step = self.steps[self._next_step]
        self._next_step += 1
        match step:
            case CandidateStep(candidate=candidate):
                output_tool = agent_info.output_tools[0]
                return ModelResponse(
                    parts=[
                        ToolCallPart(
                            tool_name=output_tool.name,
                            args={"candidate": candidate},
                        )
                    ],
                    usage=RequestUsage(input_tokens=1, output_tokens=1),
                )
            case ErrorStep(error=error):
                raise error
            case unreachable:
                assert_never(unreachable)


class SteppingClock:
    _current: datetime
    _lock: Lock

    def __init__(self) -> None:
        self._current = datetime(2026, 7, 13, tzinfo=UTC)
        self._lock = Lock()

    def now(self) -> datetime:
        with self._lock:
            self._current += timedelta(microseconds=1)
            return self._current


class TrackingGenerator:
    delegate: CandidateGenerator
    closed: bool

    def __init__(self, delegate: CandidateGenerator) -> None:
        self.delegate = delegate
        self.closed = False

    @property
    def model_version(self) -> str:
        return self.delegate.model_version

    async def generate(self, context: GenerationContext) -> GenerationResult:
        return await self.delegate.generate(context)

    async def aclose(self) -> None:
        await self.delegate.aclose()
        self.closed = True


@dataclass(frozen=True, slots=True)
class ProductHarness:
    app: FastAPI
    client: AsyncClient
    db_path: Path
    scenario: FunctionScenario
    generator: TrackingGenerator

    async def create(self, task: TaskSpec, key: str) -> Response:
        return await self.client.post(
            "/api/runs",
            headers={
                "Content-Type": "application/json",
                "Idempotency-Key": key,
            },
            content=task.model_dump_json(),
        )

    async def start(self, run_id: str, key: str) -> Response:
        return await self.client.post(
            f"/api/runs/{run_id}/start",
            headers={"Idempotency-Key": key},
            json={},
        )

    async def cancel(self, run_id: str) -> Response:
        return await self.client.post(f"/api/runs/{run_id}/cancel")

    async def detail(self, run_id: str) -> Response:
        return await self.client.get(f"/api/runs/{run_id}")


def task_for(
    expected: str,
    *,
    max_iterations: int = 1,
    goal: str | None = None,
) -> TaskSpec:
    return TaskSpec.model_validate(
        {
            "goal": f"Return {expected}" if goal is None else goal,
            "checks": [{"kind": "contains", "value": expected}],
            "max_iterations": max_iterations,
        }
    )


def persisted_detail(db_path: Path, run_id: str) -> RunDetail:
    detail = RunStore(db_path).get_run(parse_run_id(run_id))
    assert detail is not None
    return detail


def response_detail(response: Response) -> RunDetail:
    return RunDetail.model_validate_json(response.content)


def captured_contexts(scenario: FunctionScenario) -> tuple[GenerationContext, ...]:
    contexts: list[GenerationContext] = []
    for messages in scenario.messages:
        assert len(messages) == 1
        request = messages[0]
        assert isinstance(request, ModelRequest)
        assert len(request.parts) >= 1
        prompt = request.parts[0]
        assert isinstance(prompt, UserPromptPart)
        assert isinstance(prompt.content, str)
        contexts.append(GenerationContext.model_validate_json(prompt.content))
    return tuple(contexts)


@asynccontextmanager
async def open_product(
    db_path: Path,
    scenario: FunctionScenario,
) -> AsyncGenerator[ProductHarness]:
    delegate = PydanticCandidateGenerator.from_model(
        FunctionModel(scenario.respond, model_name="system-function-v1")
    )
    generator = TrackingGenerator(delegate)
    app = create_app(
        AppSettings(db_path=db_path),
        AppDependencies(generator=generator, clock=SteppingClock()),
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client,
    ):
        yield ProductHarness(app, client, db_path, scenario, generator)
    assert generator.closed is True


def assert_terminal(detail: RunDetail, state: RunState, attempts: int) -> None:
    assert detail.run.state is state
    assert len(detail.attempts) == attempts
