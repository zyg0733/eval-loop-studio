from pathlib import Path
from typing import Never

import pytest

import eval_loop_studio.store as store_module
from eval_loop_studio.domain import AttemptReceipt, RunState
from eval_loop_studio.store import RunStore
from eval_loop_studio.store_models import StoredRun
from tests.integration.store_helpers import (
    create_draft,
    generated_receipt,
    make_store,
    queue_run,
)
from tests.system_helpers import SteppingClock, task_for


class SimulatedProcessCrashError(RuntimeError):
    pass


def test_receipt_transaction_rolls_back_every_partial_write(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Given
    database = tmp_path / "ledger.sqlite3"
    store = make_store(database)
    clock = SteppingClock()
    run_id = create_draft(store, task_for("Ada"), suffix="receipt-crash")
    queue_run(store, run_id, suffix="receipt-crash")
    claimed = store.claim_next(clock.now())
    assert claimed is not None
    receipt = generated_receipt(claimed, attempt_no=1, passed=True)

    def crash_after_attempt_insert(
        _run: StoredRun,
        _receipt: AttemptReceipt,
    ) -> Never:
        raise SimulatedProcessCrashError

    monkeypatch.setattr(store_module, "resulting_state", crash_after_attempt_insert)

    # When
    with pytest.raises(SimulatedProcessCrashError):
        _ = store.record_attempt(
            run_id,
            receipt,
            recorded_at=clock.now(),
        )

    # Then
    reopened = RunStore(database)
    detail = reopened.get_run(run_id)
    assert detail is not None
    assert detail.run.state is RunState.RUNNING
    assert detail.attempts == ()
