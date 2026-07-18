"""Host-owned bounded candidate iteration."""

import json
from datetime import datetime
from functools import partial
from typing import Final, Protocol, TypedDict, assert_never

from anyio.to_thread import run_sync as run_sync_in_worker_thread

from eval_loop_studio.agent import (
    CandidateGenerator,
    GeneratedCandidate,
    GenerationContext,
    GenerationFailure,
    GenerationFailureCode,
)
from eval_loop_studio.canonical import normalize_text
from eval_loop_studio.domain import (
    AttemptReceipt,
    CheckReceipt,
    ContentFilterAttemptReceipt,
    GeneratedAttemptReceipt,
    GenerationFailureReceipt,
    InternalAttemptReceipt,
    InvalidOutputAttemptReceipt,
    ProviderAttemptReceipt,
    RunState,
    TimeoutAttemptReceipt,
    TokenUsage,
    UsageLimitAttemptReceipt,
)
from eval_loop_studio.store import InvalidStateError, RunNotFoundError, RunStore
from eval_loop_studio.store_models import RunId, StoredRun
from eval_loop_studio.verifier import verify

_FEEDBACK_LIMIT: Final = 2_000


class _FailureFields(TypedDict):
    attempt_no: int
    task_hash: str
    app_version: str
    model_version: str
    verifier_version: str
    message: str
    usage: TokenUsage | None


def _failed_facts(checks: tuple[CheckReceipt, ...]) -> str:
    failed = tuple(check for check in checks if not check.passed)
    rendered = json.dumps(
        [check.model_dump(mode="json") for check in failed],
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return normalize_text(rendered)[:_FEEDBACK_LIMIT]


def _failure_receipt(
    run: StoredRun,
    attempt_no: int,
    failure: GenerationFailure,
) -> GenerationFailureReceipt:
    fields = _FailureFields(
        attempt_no=attempt_no,
        task_hash=run.task_hash,
        app_version=run.app_version,
        model_version=run.model_version,
        verifier_version=run.verifier_version,
        message=failure.message,
        usage=failure.usage,
    )
    match failure.code:
        case GenerationFailureCode.TIMEOUT:
            return TimeoutAttemptReceipt(**fields)
        case GenerationFailureCode.USAGE_LIMIT:
            return UsageLimitAttemptReceipt(**fields)
        case GenerationFailureCode.CONTENT_FILTER:
            return ContentFilterAttemptReceipt(**fields)
        case GenerationFailureCode.INVALID_OUTPUT:
            return InvalidOutputAttemptReceipt(**fields)
        case GenerationFailureCode.PROVIDER:
            return ProviderAttemptReceipt(**fields)
        case GenerationFailureCode.INTERNAL:
            return InternalAttemptReceipt(**fields)
        case unreachable:
            assert_never(unreachable)


def _attempt_receipt(
    run: StoredRun,
    attempt_no: int,
    result: GeneratedCandidate | GenerationFailure,
) -> AttemptReceipt:
    match result:
        case GeneratedCandidate(output=output, usage=usage):
            verification = verify(run.task, output)
            return GeneratedAttemptReceipt(
                attempt_no=attempt_no,
                task_hash=run.task_hash,
                app_version=run.app_version,
                model_version=run.model_version,
                verifier_version=run.verifier_version,
                candidate=output.candidate,
                usage=usage,
                checks=verification.checks,
            )
        case GenerationFailure() as failure:
            return _failure_receipt(run, attempt_no, failure)
        case unreachable:
            assert_never(unreachable)


class Clock(Protocol):
    """Provide timezone-aware persistence timestamps."""

    def now(self) -> datetime:
        """Return the current instant."""
        ...


class RunOrchestrator:
    """Execute one already-claimed run within its outer iteration budget."""

    _store: RunStore
    _generator: CandidateGenerator
    _clock: Clock

    def __init__(
        self,
        store: RunStore,
        generator: CandidateGenerator,
        clock: Clock,
    ) -> None:
        """Bind the ledger, stateless generator, and timestamp source."""
        self._store = store
        self._generator = generator
        self._clock = clock

    async def _terminal_before_request(self, run_id: RunId) -> StoredRun | None:
        detail = await run_sync_in_worker_thread(self._store.get_run, run_id)
        if detail is None:
            raise RunNotFoundError(run_id)
        current = detail.run
        match current.state:
            case RunState.RUNNING:
                if current.cancel_requested:
                    return await run_sync_in_worker_thread(
                        partial(
                            self._store.complete_requested_cancellation,
                            run_id,
                            completed_at=self._clock.now(),
                        )
                    )
                return None
            case (
                RunState.PASSED
                | RunState.EXHAUSTED
                | RunState.FAILED
                | RunState.CANCELLED
            ):
                return current
            case RunState.DRAFT | RunState.QUEUED | RunState.INTERRUPTED:
                raise InvalidStateError(run_id, current.state, "execute")
            case unreachable:
                assert_never(unreachable)

    async def execute(self, run: StoredRun) -> StoredRun:
        """Execute one claimed run to a terminal state."""
        feedback: str | None = None
        run_id = RunId(run.run_id)
        for attempt_no in range(1, run.task.max_iterations + 1):
            terminal = await self._terminal_before_request(run_id)
            if terminal is not None:
                return terminal
            result = await self._generator.generate(
                GenerationContext(task=run.task, feedback=feedback)
            )
            receipt = _attempt_receipt(run, attempt_no, result)
            completed = await run_sync_in_worker_thread(
                partial(
                    self._store.record_attempt,
                    run_id,
                    receipt,
                    recorded_at=self._clock.now(),
                )
            )
            match completed.state:
                case RunState.RUNNING:
                    feedback = _failed_facts(receipt.checks)
                case (
                    RunState.PASSED
                    | RunState.EXHAUSTED
                    | RunState.FAILED
                    | RunState.CANCELLED
                ):
                    return completed
                case RunState.DRAFT | RunState.QUEUED | RunState.INTERRUPTED:
                    raise InvalidStateError(run_id, completed.state, "continue")
                case unreachable:
                    assert_never(unreachable)
        raise InvalidStateError(run_id, run.state, "finish")
