"""Attempt receipt to run-state derivation."""

from typing import assert_never

from eval_loop_studio.domain import (
    AttemptReceipt,
    ContentFilterAttemptReceipt,
    GeneratedAttemptReceipt,
    InternalAttemptReceipt,
    InvalidOutputAttemptReceipt,
    ProviderAttemptReceipt,
    RunState,
    TimeoutAttemptReceipt,
    UsageLimitAttemptReceipt,
)
from eval_loop_studio.store_models import StoredRun, TerminalErrorCategory


def resulting_state(
    run: StoredRun,
    receipt: AttemptReceipt,
) -> tuple[RunState, TerminalErrorCategory | None]:
    """Derive state from host evidence while giving cancellation precedence."""
    if run.cancel_requested:
        return RunState.CANCELLED, None
    match receipt:
        case GeneratedAttemptReceipt() as generated:
            if generated.passed:
                return RunState.PASSED, None
            if generated.attempt_no == run.task.max_iterations:
                return RunState.EXHAUSTED, None
            return RunState.RUNNING, None
        case (
            TimeoutAttemptReceipt()
            | ProviderAttemptReceipt()
            | ContentFilterAttemptReceipt()
            | UsageLimitAttemptReceipt()
            | InvalidOutputAttemptReceipt()
            | InternalAttemptReceipt()
        ) as failure:
            return RunState.FAILED, TerminalErrorCategory(failure.outcome)
        case unreachable:
            assert_never(unreachable)
