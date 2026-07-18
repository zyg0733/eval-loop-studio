from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final

from eval_loop_studio.domain import (
    CheckKind,
    CheckReceipt,
    GeneratedAttemptReceipt,
    TaskSpec,
    TokenUsage,
)
from eval_loop_studio.store import (
    NewRun,
    RunStore,
    StoredHttpResponse,
    new_run_id,
    parse_idempotency_key,
    task_fingerprint,
)
from eval_loop_studio.store_models import RunId, StoredRun

BASE_TIME: Final = datetime(2026, 1, 1, tzinfo=UTC)
QUEUED_TIME: Final = BASE_TIME + timedelta(seconds=1)
STARTED_TIME: Final = BASE_TIME + timedelta(seconds=2)


def make_task(*, max_iterations: int = 2, value: str = "Ada") -> TaskSpec:
    return TaskSpec.model_validate(
        {
            "goal": f"Return {value}",
            "checks": [{"kind": "contains", "value": value}],
            "max_iterations": max_iterations,
        }
    )


def make_store(path: Path) -> RunStore:
    store = RunStore(path)
    _ = store.startup(BASE_TIME)
    return store


def create_draft(
    store: RunStore,
    task: TaskSpec,
    *,
    suffix: str,
    created_at: datetime = BASE_TIME,
) -> RunId:
    run_id = new_run_id()
    _ = store.create_run(
        NewRun(
            run_id=run_id,
            task=task,
            app_version="0.1.0",
            model_version="demo-v1",
            verifier_version="1",
            created_at=created_at,
        ),
        key=parse_idempotency_key(f"create-{suffix}"),
        fingerprint=task_fingerprint(task),
        response=StoredHttpResponse(
            status_code=201,
            body=f'{{"run_id":"{run_id}"}}'.encode(),
            location=f"/api/runs/{run_id}",
        ),
    )
    return run_id


def queue_run(
    store: RunStore,
    run_id: RunId,
    *,
    suffix: str,
    queued_at: datetime = QUEUED_TIME,
) -> None:
    _ = store.start_run(
        run_id,
        key=parse_idempotency_key(f"start-{suffix}"),
        queued_at=queued_at,
        response=StoredHttpResponse(status_code=202, body=b'{"state":"QUEUED"}'),
    )


def claim_run(
    store: RunStore,
    *,
    started_at: datetime = STARTED_TIME,
) -> StoredRun:
    run = store.claim_next(started_at)
    assert run is not None
    return run


def generated_receipt(
    run: StoredRun,
    *,
    attempt_no: int,
    passed: bool,
    expected: str = "Ada",
) -> GeneratedAttemptReceipt:
    candidate = expected if passed else "not-the-required-value"
    return GeneratedAttemptReceipt(
        attempt_no=attempt_no,
        task_hash=run.task_hash,
        app_version=run.app_version,
        model_version=run.model_version,
        verifier_version=run.verifier_version,
        candidate=candidate,
        usage=TokenUsage(
            request_count=1,
            input_tokens=10,
            output_tokens=3,
            total_tokens=13,
        ),
        checks=(
            CheckReceipt(
                position=1,
                kind=CheckKind.CONTAINS,
                passed=passed,
                expected=expected,
                observed="present" if passed else "absent",
            ),
        ),
    )
