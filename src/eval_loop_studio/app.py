"""FastAPI application construction and resource lifecycle."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime

import anyio
from fastapi import FastAPI

from eval_loop_studio import __version__
from eval_loop_studio.agent import CandidateGenerator, build_candidate_generator
from eval_loop_studio.api import ApiContext, build_api
from eval_loop_studio.api_commands import build_command_api
from eval_loop_studio.config import AppSettings
from eval_loop_studio.http_errors import install_exception_handlers
from eval_loop_studio.orchestrator import Clock
from eval_loop_studio.store import RunStore
from eval_loop_studio.web import install_web
from eval_loop_studio.worker import LocalWorker, WorkerClosedError


@dataclass(frozen=True, slots=True)
class SystemClock:
    """Provide timezone-aware wall-clock timestamps."""

    def now(self) -> datetime:
        """Return the current UTC instant."""
        return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class AppDependencies:
    """Inject deterministic generator and time behavior in tests."""

    generator: CandidateGenerator
    clock: Clock


def create_app(
    settings: AppSettings | None = None,
    dependencies: AppDependencies | None = None,
) -> FastAPI:
    """Create an isolated application with one structured local worker."""
    runtime_settings = AppSettings() if settings is None else settings
    runtime_dependencies = (
        AppDependencies(
            generator=build_candidate_generator(runtime_settings),
            clock=SystemClock(),
        )
        if dependencies is None
        else dependencies
    )
    store = RunStore(runtime_settings.db_path)
    active_worker: LocalWorker | None = None

    def wake_worker() -> None:
        if active_worker is None:
            raise WorkerClosedError
        active_worker.wake()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        nonlocal active_worker
        worker = LocalWorker(
            store,
            runtime_dependencies.generator,
            runtime_dependencies.clock,
        )
        active_worker = worker
        try:
            async with anyio.create_task_group() as task_group:
                try:
                    await worker.start(task_group)
                    yield
                finally:
                    with anyio.CancelScope(shield=True):
                        await worker.aclose()
        finally:
            active_worker = None

    app = FastAPI(
        title="EvalLoop Studio",
        version=__version__,
        lifespan=lifespan,
        separate_input_output_schemas=False,
    )
    api_context = ApiContext(
        runtime_settings,
        store,
        wake_worker,
        runtime_dependencies.clock,
        runtime_dependencies.generator.model_version,
    )
    app.include_router(build_api(api_context))
    app.include_router(build_command_api(api_context))
    install_web(app)
    install_exception_handlers(app)
    return app
