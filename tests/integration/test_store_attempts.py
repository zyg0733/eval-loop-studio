import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from eval_loop_studio.domain import RunState
from eval_loop_studio.store import DuplicateAttemptError, InvalidAttemptError
from tests.integration.store_helpers import (
    BASE_TIME,
    claim_run,
    create_draft,
    generated_receipt,
    make_store,
    make_task,
    queue_run,
)

_COUNT_ROW: TypeAdapter[tuple[int]] = TypeAdapter(tuple[int])


def test_duplicate_attempt_is_rejected_without_partial_rows(tmp_path: Path) -> None:
    # Given
    database_path = tmp_path / "ledger.sqlite3"
    store = make_store(database_path)
    run_id = create_draft(store, make_task(), suffix="duplicate")
    queue_run(store, run_id, suffix="duplicate")
    running = claim_run(store)
    first = generated_receipt(running, attempt_no=1, passed=False)
    _ = store.record_attempt(
        run_id,
        first,
        recorded_at=BASE_TIME + timedelta(seconds=3),
    )

    # When / Then
    with pytest.raises(DuplicateAttemptError):
        _ = store.record_attempt(
            run_id,
            first,
            recorded_at=BASE_TIME + timedelta(seconds=4),
        )
    detail = store.get_run(run_id)
    assert detail is not None
    assert detail.run.state is RunState.RUNNING
    assert detail.attempts == (first,)
    with closing(sqlite3.connect(database_path)) as connection:
        attempt_count = _COUNT_ROW.validate_python(
            connection.execute(
                "SELECT COUNT(*) FROM attempts WHERE run_id = ?", (run_id,)
            ).fetchone()
        )[0]
        check_count = _COUNT_ROW.validate_python(
            connection.execute(
                "SELECT COUNT(*) FROM attempt_checks WHERE run_id = ?", (run_id,)
            ).fetchone()
        )[0]
    assert (attempt_count, check_count) == (1, 1)


def test_mismatched_receipt_metadata_rolls_back_every_attempt_row(
    tmp_path: Path,
) -> None:
    # Given
    database_path = tmp_path / "ledger.sqlite3"
    store = make_store(database_path)
    run_id = create_draft(store, make_task(), suffix="mismatch")
    queue_run(store, run_id, suffix="mismatch")
    running = claim_run(store)
    invalid = generated_receipt(running, attempt_no=1, passed=True).model_copy(
        update={"task_hash": "f" * 64}
    )

    # When / Then
    with pytest.raises(InvalidAttemptError, match="task hash mismatch"):
        _ = store.record_attempt(
            run_id,
            invalid,
            recorded_at=BASE_TIME + timedelta(seconds=3),
        )
    detail = store.get_run(run_id)
    assert detail is not None
    assert detail.run.state is RunState.RUNNING
    assert detail.attempts == ()
