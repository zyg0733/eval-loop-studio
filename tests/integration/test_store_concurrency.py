from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import pytest

from eval_loop_studio.domain import RunState
from eval_loop_studio.store import (
    InvalidStateError,
    StoredHttpResponse,
    parse_idempotency_key,
)
from eval_loop_studio.store_models import IdempotentWriteResult, StoredRun
from tests.integration.store_helpers import (
    BASE_TIME,
    create_draft,
    generated_receipt,
    make_store,
    make_task,
    queue_run,
)


def test_fifo_claim_blocks_second_run_until_active_run_is_terminal(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    first_id = create_draft(store, make_task(), suffix="fifo-first")
    second_id = create_draft(store, make_task(), suffix="fifo-second")
    first_time = BASE_TIME + timedelta(seconds=1)
    queue_run(store, first_id, suffix="fifo-first", queued_at=first_time)
    queue_run(
        store,
        second_id,
        suffix="fifo-second",
        queued_at=first_time + timedelta(microseconds=1),
    )

    # When
    first = store.claim_next(BASE_TIME + timedelta(seconds=2))
    blocked = store.claim_next(BASE_TIME + timedelta(seconds=3))

    # Then
    assert first is not None
    assert first.run_id == first_id
    assert blocked is None
    _ = store.record_attempt(
        first_id,
        generated_receipt(first, attempt_no=1, passed=True),
        recorded_at=BASE_TIME + timedelta(seconds=4),
    )
    second = store.claim_next(BASE_TIME + timedelta(seconds=5))
    assert second is not None
    assert second.run_id == second_id


@pytest.mark.parametrize("iteration", range(10))
def test_two_concurrent_claimers_produce_one_global_running_transition(
    tmp_path: Path,
    iteration: int,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    first_id = create_draft(store, make_task(), suffix=f"claim-first-{iteration}")
    second_id = create_draft(store, make_task(), suffix=f"claim-second-{iteration}")
    queue_run(store, first_id, suffix=f"claim-first-{iteration}")
    queue_run(
        store,
        second_id,
        suffix=f"claim-second-{iteration}",
        queued_at=BASE_TIME + timedelta(seconds=1, microseconds=1),
    )

    def claim() -> StoredRun | None:
        return store.claim_next(BASE_TIME + timedelta(seconds=2))

    # When
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = tuple(executor.submit(claim) for _index in range(2))
        results = tuple(future.result() for future in futures)

    # Then
    claimed = tuple(result for result in results if result is not None)
    assert len(claimed) == 1
    details = (store.get_run(first_id), store.get_run(second_id))
    assert all(detail is not None for detail in details)
    states = tuple(detail.run.state for detail in details if detail is not None)
    assert states.count(RunState.RUNNING) == 1
    assert states.count(RunState.QUEUED) == 1


def test_concurrent_same_key_start_replays_one_exact_response(tmp_path: Path) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix="same-key")
    key = parse_idempotency_key("concurrent-same-start")
    response = StoredHttpResponse(
        status_code=202,
        body=b'{"state":"QUEUED","exact":true}',
        location=f"/api/runs/{run_id}",
    )

    def start() -> IdempotentWriteResult:
        return store.start_run(
            run_id,
            key=key,
            queued_at=BASE_TIME + timedelta(seconds=1),
            response=response,
        )

    # When
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = tuple(executor.submit(start) for _index in range(2))
        results = tuple(future.result() for future in futures)

    # Then
    assert sorted(result.replayed for result in results) == [False, True]
    assert all(result.response == response for result in results)


@pytest.mark.parametrize("iteration", range(10))
def test_concurrent_different_key_start_allows_exactly_one_transition(
    tmp_path: Path,
    iteration: int,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    run_id = create_draft(store, make_task(), suffix=f"different-key-{iteration}")

    def start(key_value: str) -> str:
        try:
            _ = store.start_run(
                run_id,
                key=parse_idempotency_key(key_value),
                queued_at=BASE_TIME + timedelta(seconds=1),
                response=StoredHttpResponse(status_code=202, body=key_value.encode()),
            )
        except InvalidStateError:
            return "conflict"
        return "started"

    # When
    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = tuple(
            executor.map(
                start,
                (f"different-a-{iteration}", f"different-b-{iteration}"),
            )
        )

    # Then
    assert sorted(outcomes) == ["conflict", "started"]
