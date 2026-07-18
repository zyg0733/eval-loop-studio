from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from eval_loop_studio.domain import (
    CheckKind,
    CheckReceipt,
    GeneratedAttemptReceipt,
    RunState,
    TaskSpec,
    TokenUsage,
)
from eval_loop_studio.store import (
    IdempotencyConflictError,
    NewRun,
    RunStore,
    StoredHttpResponse,
    new_run_id,
    parse_idempotency_key,
    task_fingerprint,
)


def _task(*, max_iterations: int = 2) -> TaskSpec:
    return TaskSpec.model_validate(
        {
            "goal": "Return Ada",
            "checks": [{"kind": "contains", "value": "Ada"}],
            "max_iterations": max_iterations,
        }
    )


def _response(body: bytes, *, status_code: int) -> StoredHttpResponse:
    return StoredHttpResponse(
        status_code=status_code,
        body=body,
        location="/api/runs/example" if status_code == 201 else None,
    )


def test_generated_pass_round_trips_as_an_atomic_immutable_receipt(
    tmp_path: Path,
) -> None:
    # Given
    store = RunStore(tmp_path / "ledger.sqlite3")
    _ = store.startup(datetime(2026, 1, 1, tzinfo=UTC))
    run_id = new_run_id()
    task = _task()
    created_at = datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC)
    created = store.create_run(
        NewRun(
            run_id=run_id,
            task=task,
            app_version="0.1.0",
            model_version="demo-v1",
            verifier_version="1",
            created_at=created_at,
        ),
        key=parse_idempotency_key("create-pass"),
        fingerprint=task_fingerprint(task),
        response=_response(b'{"state":"DRAFT"}', status_code=201),
    )
    queued_at = created_at + timedelta(seconds=1)
    _ = store.start_run(
        run_id,
        key=parse_idempotency_key("start-pass"),
        queued_at=queued_at,
        response=_response(b'{"state":"QUEUED"}', status_code=202),
    )
    claimed = store.claim_next(queued_at + timedelta(seconds=1))
    assert claimed is not None
    receipt = GeneratedAttemptReceipt(
        attempt_no=1,
        task_hash=claimed.task_hash,
        app_version=claimed.app_version,
        model_version=claimed.model_version,
        verifier_version=claimed.verifier_version,
        candidate="Ada",
        usage=TokenUsage(
            request_count=1,
            input_tokens=4,
            output_tokens=1,
            total_tokens=5,
        ),
        checks=(
            CheckReceipt(
                position=1,
                kind=CheckKind.CONTAINS,
                passed=True,
                expected="Ada",
                observed="present",
            ),
        ),
    )

    # When
    completed = store.record_attempt(
        run_id,
        receipt,
        recorded_at=queued_at + timedelta(seconds=2),
    )

    # Then
    detail = store.get_run(run_id)
    assert created.replayed is False
    assert completed.state is RunState.PASSED
    assert detail is not None
    assert detail.run.state is RunState.PASSED
    assert detail.run.task == task
    assert detail.attempts == (receipt,)


def test_same_create_key_and_fingerprint_replays_exact_original_response(
    tmp_path: Path,
) -> None:
    # Given
    store = RunStore(tmp_path / "ledger.sqlite3")
    _ = store.startup(datetime(2026, 1, 1, tzinfo=UTC))
    task = _task()
    key = parse_idempotency_key("Case-Sensitive-Key")
    original_response = StoredHttpResponse(
        status_code=201,
        body=b'{"run_id":"original","state":"DRAFT"}',
        location="/api/runs/original",
    )
    original_id = new_run_id()
    _ = store.create_run(
        NewRun(
            run_id=original_id,
            task=task,
            app_version="0.1.0",
            model_version="demo-v1",
            verifier_version="1",
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
        key=key,
        fingerprint=task_fingerprint(task),
        response=original_response,
    )
    unused_id = new_run_id()

    # When
    replay = store.create_run(
        NewRun(
            run_id=unused_id,
            task=task,
            app_version="different-but-never-written",
            model_version="different-but-never-written",
            verifier_version="different-but-never-written",
            created_at=datetime(2027, 1, 1, tzinfo=UTC),
        ),
        key=key,
        fingerprint=task_fingerprint(task),
        response=StoredHttpResponse(status_code=299, body=b"not returned"),
    )

    # Then
    assert replay.replayed is True
    assert replay.response == original_response
    assert store.get_run(unused_id) is None


def test_same_create_key_with_different_canonical_task_is_a_conflict(
    tmp_path: Path,
) -> None:
    # Given
    store = RunStore(tmp_path / "ledger.sqlite3")
    _ = store.startup(datetime(2026, 1, 1, tzinfo=UTC))
    key = parse_idempotency_key("conflict-key")
    original = _task()
    _ = store.create_run(
        NewRun(
            run_id=new_run_id(),
            task=original,
            app_version="0.1.0",
            model_version="demo-v1",
            verifier_version="1",
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
        key=key,
        fingerprint=task_fingerprint(original),
        response=_response(b"original", status_code=201),
    )
    different = TaskSpec.model_validate(
        {
            "goal": "Return Grace",
            "checks": [{"kind": "contains", "value": "Grace"}],
            "max_iterations": 2,
        }
    )

    # When / Then
    with pytest.raises(IdempotencyConflictError):
        _ = store.create_run(
            NewRun(
                run_id=new_run_id(),
                task=different,
                app_version="0.1.0",
                model_version="demo-v1",
                verifier_version="1",
                created_at=datetime(2026, 1, 2, tzinfo=UTC),
            ),
            key=key,
            fingerprint=task_fingerprint(different),
            response=_response(b"different", status_code=201),
        )
