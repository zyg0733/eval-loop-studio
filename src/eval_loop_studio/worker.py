"""Single-consumer local run worker."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final, override

import anyio
from anyio import TASK_STATUS_IGNORED
from anyio.to_thread import run_sync as run_sync_in_worker_thread

from eval_loop_studio.orchestrator import RunOrchestrator

if TYPE_CHECKING:
    from anyio.abc import TaskGroup, TaskStatus
    from anyio.streams.memory import (
        MemoryObjectReceiveStream,
        MemoryObjectSendStream,
    )

    from eval_loop_studio.agent import CandidateGenerator
    from eval_loop_studio.orchestrator import Clock
    from eval_loop_studio.store import RunStore

POLL_INTERVAL_SECONDS: Final = 0.25


class WorkerClosedError(RuntimeError):
    """Report a wakeup submitted after lifecycle shutdown."""

    @override
    def __str__(self) -> str:
        """Return a stable lifecycle diagnostic."""
        return "worker is closed"


class WorkerAlreadyRunningError(RuntimeError):
    """Report an attempt to create a second consumer."""

    @override
    def __str__(self) -> str:
        """Return a stable single-consumer diagnostic."""
        return "worker is already running"


class LocalWorker:
    """Claim queued runs serially and execute each to a terminal state."""

    _store: RunStore
    _generator: CandidateGenerator
    _clock: Clock
    _orchestrator: RunOrchestrator
    _closed: bool
    _running: bool

    def __init__(
        self,
        store: RunStore,
        generator: CandidateGenerator,
        clock: Clock,
    ) -> None:
        """Bind one ledger, generator, and clock to one consumer lifecycle."""
        self._store = store
        self._generator = generator
        self._clock = clock
        self._orchestrator = RunOrchestrator(store, generator, clock)
        self._send: MemoryObjectSendStream[None]
        self._receive: MemoryObjectReceiveStream[None]
        self._send, self._receive = anyio.create_memory_object_stream[None](1)
        self._closed = False
        self._running = False

    async def start(self, task_group: TaskGroup) -> None:
        """Start inside a caller-owned task group and wait until recovery finishes."""
        _worker_task = await task_group.start(self.run, return_handle=True)

    def wake(self) -> None:
        """Request an immediate queue scan without blocking a producer."""
        if self._closed:
            raise WorkerClosedError
        try:
            self._send.send_nowait(None)
        except anyio.WouldBlock:
            return
        except anyio.ClosedResourceError:
            raise WorkerClosedError from None

    async def aclose(self) -> None:
        """Stop accepting wakeups and drain any in-flight run cleanly."""
        if self._closed:
            return
        self._closed = True
        await self._send.aclose()

    async def _drain(self) -> None:
        while True:
            claimed = await run_sync_in_worker_thread(
                self._store.claim_next,
                self._clock.now(),
            )
            if claimed is None:
                return
            _ = await self._orchestrator.execute(claimed)

    async def run(
        self,
        *,
        task_status: TaskStatus[None] = TASK_STATUS_IGNORED,
    ) -> None:
        """Recover stale work, signal readiness, and consume until closed."""
        if self._running:
            raise WorkerAlreadyRunningError
        self._running = True
        try:
            _ = await run_sync_in_worker_thread(
                self._store.startup,
                self._clock.now(),
            )
            task_status.started()
            async with self._receive:
                while True:
                    try:
                        with anyio.move_on_after(POLL_INTERVAL_SECONDS):
                            await self._receive.receive()
                    except anyio.EndOfStream:
                        break
                    await self._drain()
        finally:
            with anyio.CancelScope(shield=True):
                await self._generator.aclose()
            self._running = False
