from datetime import timedelta
from pathlib import Path

from eval_loop_studio.domain import (
    AttemptOutput,
    GeneratedAttemptReceipt,
    ProviderAttemptReceipt,
    TaskSpec,
    TokenUsage,
)
from eval_loop_studio.verifier import verify
from tests.integration.store_helpers import (
    BASE_TIME,
    QUEUED_TIME,
    STARTED_TIME,
    claim_run,
    create_draft,
    generated_receipt,
    make_store,
    make_task,
    queue_run,
)


def test_list_runs_projects_terminal_metadata_without_attempt_or_check_bodies(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    task = make_task(max_iterations=2, value="Ada")
    run_id = create_draft(store, task, suffix="list-terminal")
    queue_run(store, run_id, suffix="list-terminal")
    running = claim_run(store)
    _ = store.record_attempt(
        run_id,
        generated_receipt(running, attempt_no=1, passed=False),
        recorded_at=BASE_TIME + timedelta(seconds=3),
    )
    terminal_at = BASE_TIME + timedelta(seconds=4)
    _ = store.record_attempt(
        run_id,
        generated_receipt(running, attempt_no=2, passed=True),
        recorded_at=terminal_at,
    )

    # When
    summary = store.list_runs(limit=20, offset=0).items[0]

    # Then
    assert summary.run_id == run_id
    assert summary.goal == task.goal
    assert summary.state.value == "PASSED"
    assert summary.created_at == BASE_TIME
    assert summary.queued_at == QUEUED_TIME
    assert summary.started_at == STARTED_TIME
    assert summary.terminal_at == terminal_at
    assert summary.max_iterations == 2
    assert summary.attempt_count == 2
    assert summary.cancel_requested is False
    assert summary.terminal_error is None
    assert {"task", "checks", "attempts", "candidate"}.isdisjoint(summary.model_dump())


def test_list_runs_counts_attempts_without_multiplying_check_rows(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    expected_values = ("Ada", "Byron", "analytical", "engine", "notes")
    task = TaskSpec.model_validate(
        {
            "goal": "Return five required terms",
            "checks": tuple(
                {"kind": "contains", "value": value} for value in expected_values
            ),
            "max_iterations": 1,
        }
    )
    run_id = create_draft(store, task, suffix="list-attempt-count")
    queue_run(store, run_id, suffix="list-attempt-count")
    running = claim_run(store)
    candidate = "Ada Byron analytical engine notes"
    verification = verify(task, AttemptOutput(candidate=candidate))
    _ = store.record_attempt(
        run_id,
        GeneratedAttemptReceipt(
            attempt_no=1,
            task_hash=running.task_hash,
            app_version=running.app_version,
            model_version=running.model_version,
            verifier_version=running.verifier_version,
            candidate=candidate,
            usage=TokenUsage(
                request_count=1,
                input_tokens=5,
                output_tokens=5,
                total_tokens=10,
            ),
            checks=verification.checks,
        ),
        recorded_at=BASE_TIME + timedelta(seconds=3),
    )

    # When
    summary = store.list_runs(limit=20, offset=0).items[0]

    # Then
    assert summary.attempt_count == 1


def test_list_runs_exposes_terminal_failure_category_without_receipt_body(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(
        store,
        make_task(max_iterations=1),
        suffix="list-provider-failure",
    )
    queue_run(store, run_id, suffix="list-provider-failure")
    running = claim_run(store)
    terminal_at = BASE_TIME + timedelta(seconds=3)
    _ = store.record_attempt(
        run_id,
        ProviderAttemptReceipt(
            attempt_no=1,
            task_hash=running.task_hash,
            app_version=running.app_version,
            model_version=running.model_version,
            verifier_version=running.verifier_version,
            message="provider request failed",
        ),
        recorded_at=terminal_at,
    )

    # When
    summary = store.list_runs(limit=20, offset=0).items[0]

    # Then
    assert summary.state.value == "FAILED"
    assert summary.terminal_at == terminal_at
    assert summary.terminal_error is not None
    assert summary.terminal_error.value == "PROVIDER"
    assert summary.attempt_count == 1
    assert "provider request failed" not in summary.model_dump_json()
