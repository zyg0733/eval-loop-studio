from datetime import UTC, datetime
from typing import override

import anyio

from eval_loop_studio.agent import (
    GeneratedCandidate,
    GenerationContext,
    GenerationResult,
)
from eval_loop_studio.domain import AttemptOutput, TokenUsage


class FixedClock:
    current: datetime

    def __init__(self) -> None:
        self.current = datetime(2026, 1, 2, tzinfo=UTC)

    def now(self) -> datetime:
        return self.current


class ScriptedGenerator:
    model_version: str = "demo-v1"
    results: list[GenerationResult]
    contexts: list[GenerationContext]
    closed: bool

    def __init__(self, results: list[GenerationResult]) -> None:
        self.results = results
        self.contexts = []
        self.closed = False

    async def generate(self, context: GenerationContext) -> GenerationResult:
        self.contexts.append(context)
        return self.results.pop(0)

    async def aclose(self) -> None:
        self.closed = True


class GatedGenerator(ScriptedGenerator):
    started: anyio.Event
    release: anyio.Event

    def __init__(self, results: list[GenerationResult]) -> None:
        super().__init__(results)
        self.started = anyio.Event()
        self.release = anyio.Event()

    @override
    async def generate(self, context: GenerationContext) -> GenerationResult:
        self.contexts.append(context)
        self.started.set()
        await self.release.wait()
        return self.results.pop(0)


def generated(candidate: str) -> GeneratedCandidate:
    return GeneratedCandidate(
        output=AttemptOutput(candidate=candidate),
        usage=TokenUsage(
            request_count=1,
            input_tokens=10,
            output_tokens=3,
            total_tokens=13,
        ),
    )
