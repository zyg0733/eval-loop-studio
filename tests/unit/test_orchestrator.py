from datetime import datetime
from pathlib import Path
from typing import override

import pytest

from eval_loop_studio.agent import (
    GenerationFailure,
    GenerationFailureCode,
)
from eval_loop_studio.domain import AttemptReceipt, RunState, TaskSpec
from eval_loop_studio.orchestrator import RunOrchestrator
from eval_loop_studio.store import RunStore
from eval_loop_studio.store_models import RunId, StoredRun
from tests.integration.store_helpers import (
    claim_run,
    create_draft,
    make_store,
    make_task,
    queue_run,
)
from tests.loop_helpers import FixedClock, ScriptedGenerator, generated


class CancelAfterFirstStore(RunStore):
    @override
    def record_attempt(
        self,
        run_id: RunId,
        receipt: AttemptReceipt,
        *,
        recorded_at: datetime,
    ) -> StoredRun:
        completed = super().record_attempt(
            run_id,
            receipt,
            recorded_at=recorded_at,
        )
        if completed.state is RunState.RUNNING:
            _ = self.cancel_run(run_id, cancelled_at=recorded_at)
        return completed


@pytest.mark.anyio
async def test_run_passes_after_one_generated_candidate(tmp_path: Path) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix="pass-first")
    queue_run(store, run_id, suffix="pass-first")
    running = claim_run(store)
    generator = ScriptedGenerator([generated("Ada")])
    orchestrator = RunOrchestrator(store, generator, FixedClock())

    # When
    completed = await orchestrator.execute(running)

    # Then
    detail = store.get_run(run_id)
    assert completed.state is RunState.PASSED
    assert detail is not None
    assert len(detail.attempts) == 1
    assert detail.attempts[0].candidate == "Ada"
    assert len(generator.contexts) == 1
    assert generator.contexts[0].feedback is None


@pytest.mark.anyio
async def test_run_retries_failed_checks_then_passes_with_two_receipts(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix="fail-then-pass")
    queue_run(store, run_id, suffix="fail-then-pass")
    running = claim_run(store)
    generator = ScriptedGenerator([generated("Grace"), generated("Ada")])
    orchestrator = RunOrchestrator(store, generator, FixedClock())

    # When
    completed = await orchestrator.execute(running)

    # Then
    detail = store.get_run(run_id)
    assert completed.state is RunState.PASSED
    assert detail is not None
    assert len(detail.attempts) == 2
    assert tuple(attempt.candidate for attempt in detail.attempts) == (
        "Grace",
        "Ada",
    )
    assert len(generator.contexts) == 2
    assert generator.contexts[1].feedback is not None


@pytest.mark.anyio
async def test_run_exhausts_exact_outer_iteration_budget(tmp_path: Path) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    task = make_task(max_iterations=5)
    run_id = create_draft(store, task, suffix="exhaust")
    queue_run(store, run_id, suffix="exhaust")
    running = claim_run(store)
    generator = ScriptedGenerator([generated("Grace") for _index in range(5)])
    orchestrator = RunOrchestrator(store, generator, FixedClock())

    # When
    completed = await orchestrator.execute(running)

    # Then
    detail = store.get_run(run_id)
    assert completed.state is RunState.EXHAUSTED
    assert detail is not None
    assert len(detail.attempts) == 5
    assert len(generator.contexts) == 5


@pytest.mark.anyio
@pytest.mark.parametrize("code", list(GenerationFailureCode))
async def test_generation_failure_stops_after_one_call_with_typed_receipt(
    tmp_path: Path,
    code: GenerationFailureCode,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix=code.value.lower())
    queue_run(store, run_id, suffix=code.value.lower())
    running = claim_run(store)
    generator = ScriptedGenerator(
        [GenerationFailure(code=code, message=f"safe {code.value.lower()}")]
    )
    orchestrator = RunOrchestrator(store, generator, FixedClock())

    # When
    completed = await orchestrator.execute(running)

    # Then
    detail = store.get_run(run_id)
    assert completed.state is RunState.FAILED
    assert completed.terminal_error == code.value
    assert detail is not None
    assert len(detail.attempts) == 1
    assert detail.attempts[0].outcome == code.value
    assert detail.attempts[0].candidate is None
    assert detail.attempts[0].checks == ()
    assert len(generator.contexts) == 1


@pytest.mark.anyio
async def test_next_attempt_receives_exactly_two_thousand_failed_fact_chars(
    tmp_path: Path,
) -> None:
    # Given
    task = TaskSpec.model_validate(
        {
            "goal": "Return all required markers",
            "checks": [
                {"kind": "contains", "value": letter * 500}
                for letter in ("a", "b", "c", "d", "e")
            ],
            "max_iterations": 2,
        }
    )
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, task, suffix="feedback-cap")
    queue_run(store, run_id, suffix="feedback-cap")
    running = claim_run(store)
    candidate = "private-candidate-must-not-be-feedback"
    generator = ScriptedGenerator([generated(candidate), generated(candidate)])
    orchestrator = RunOrchestrator(store, generator, FixedClock())

    # When
    completed = await orchestrator.execute(running)

    # Then
    feedback = generator.contexts[1].feedback
    assert completed.state is RunState.EXHAUSTED
    assert feedback is not None
    assert len(feedback) == 2_000
    assert candidate not in feedback
    assert '"passed":false' in feedback


@pytest.mark.anyio
async def test_cancellation_before_next_attempt_prevents_another_model_call(
    tmp_path: Path,
) -> None:
    # Given
    store = CancelAfterFirstStore(tmp_path / "ledger.sqlite3")
    _ = store.startup(FixedClock().now())
    run_id = create_draft(store, make_task(), suffix="cancel-before-next")
    queue_run(store, run_id, suffix="cancel-before-next")
    running = claim_run(store)
    generator = ScriptedGenerator([generated("Grace"), generated("Ada")])
    orchestrator = RunOrchestrator(store, generator, FixedClock())

    # When
    completed = await orchestrator.execute(running)

    # Then
    detail = store.get_run(run_id)
    assert completed.state is RunState.CANCELLED
    assert detail is not None
    assert len(detail.attempts) == 1
    assert len(generator.contexts) == 1
