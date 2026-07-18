import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import pytest

from eval_loop_studio.domain import RunState
from tests.integration.store_helpers import (
    BASE_TIME,
    claim_run,
    create_draft,
    generated_receipt,
    make_store,
    make_task,
    queue_run,
)


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE attempts SET candidate = 'tampered' WHERE run_id = ?",
        "DELETE FROM attempts WHERE run_id = ?",
        "UPDATE attempt_checks SET observed = 'tampered' WHERE run_id = ?",
        "DELETE FROM attempt_checks WHERE run_id = ?",
    ],
)
def test_sqlite_triggers_reject_receipt_mutation_or_deletion(
    tmp_path: Path,
    sql: str,
) -> None:
    # Given
    database_path = tmp_path / "ledger.sqlite3"
    store = make_store(database_path)
    run_id = create_draft(store, make_task(), suffix="immutable-receipt")
    queue_run(store, run_id, suffix="immutable-receipt")
    running = claim_run(store)
    receipt = generated_receipt(running, attempt_no=1, passed=True)
    _ = store.record_attempt(
        run_id,
        receipt,
        recorded_at=BASE_TIME + timedelta(seconds=3),
    )

    # When / Then
    with (
        closing(sqlite3.connect(database_path)) as connection,
        pytest.raises(sqlite3.IntegrityError, match="immutable"),
    ):
        _ = connection.execute(sql, (run_id,))
    detail = store.get_run(run_id)
    assert detail is not None
    assert detail.attempts == (receipt,)


def test_sqlite_trigger_rejects_terminal_passed_to_running_transition(
    tmp_path: Path,
) -> None:
    # Given
    database_path = tmp_path / "ledger.sqlite3"
    store = make_store(database_path)
    run_id = create_draft(store, make_task(), suffix="immutable-terminal")
    queue_run(store, run_id, suffix="immutable-terminal")
    running = claim_run(store)
    _ = store.record_attempt(
        run_id,
        generated_receipt(running, attempt_no=1, passed=True),
        recorded_at=BASE_TIME + timedelta(seconds=3),
    )

    # When / Then
    with (
        closing(sqlite3.connect(database_path)) as connection,
        pytest.raises(sqlite3.IntegrityError, match="terminal run state"),
    ):
        _ = connection.execute(
            "UPDATE runs SET state = 'RUNNING' WHERE run_id = ?",
            (run_id,),
        )
    detail = store.get_run(run_id)
    assert detail is not None
    assert detail.run.state is RunState.PASSED
