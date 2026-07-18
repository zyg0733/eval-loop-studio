from datetime import timedelta
from pathlib import Path

import pytest

from eval_loop_studio.store import InvalidPageBoundsError
from tests.integration.store_helpers import (
    BASE_TIME,
    create_draft,
    make_store,
    make_task,
)


def test_list_runs_returns_an_empty_typed_page_when_ledger_is_empty(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")

    # When
    page = store.list_runs(limit=20, offset=0)

    # Then
    assert (page.items, page.total) == ((), 0)
    assert (page.limit, page.offset) == (20, 0)


def test_list_runs_pages_in_descending_creation_and_run_id_order(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    old_id = create_draft(
        store,
        make_task(value="old"),
        suffix="list-old",
        created_at=BASE_TIME,
    )
    tied_at = BASE_TIME + timedelta(seconds=1)
    tied_ids = (
        create_draft(
            store,
            make_task(value="tie-a"),
            suffix="list-tie-a",
            created_at=tied_at,
        ),
        create_draft(
            store,
            make_task(value="tie-b"),
            suffix="list-tie-b",
            created_at=tied_at,
        ),
    )
    expected = (*sorted(tied_ids, reverse=True), old_id)

    # When
    page = store.list_runs(limit=2, offset=1)

    # Then
    assert tuple(item.run_id for item in page.items) == expected[1:]
    assert (page.total, page.limit, page.offset) == (3, 2, 1)


@pytest.mark.parametrize("limit", [0, 101])
def test_list_runs_rejects_limit_outside_closed_contract(
    tmp_path: Path,
    limit: int,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")

    # When
    with pytest.raises(InvalidPageBoundsError) as captured:
        _ = store.list_runs(limit=limit, offset=0)

    # Then
    assert captured.value.args == ("limit", limit, 1, 100)


@pytest.mark.parametrize("offset", [-1, 10_001])
def test_list_runs_rejects_offset_outside_closed_contract(
    tmp_path: Path,
    offset: int,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")

    # When
    with pytest.raises(InvalidPageBoundsError) as captured:
        _ = store.list_runs(limit=20, offset=offset)

    # Then
    assert captured.value.args == ("offset", offset, 0, 10_000)


@pytest.mark.parametrize(
    ("limit", "offset", "expected_items"),
    [(1, 0, 1), (100, 10_000, 0)],
)
def test_list_runs_accepts_exact_limit_and_offset_boundaries(
    tmp_path: Path,
    limit: int,
    offset: int,
    expected_items: int,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    _ = create_draft(store, make_task(), suffix="list-boundaries")

    # When
    page = store.list_runs(limit=limit, offset=offset)

    # Then
    assert len(page.items) == expected_items
    assert (page.total, page.limit, page.offset) == (1, limit, offset)


def test_list_runs_treats_sql_shaped_goal_as_inert_text(tmp_path: Path) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    sql_shaped = "x'); DROP TABLE runs; --"
    task = make_task(value=sql_shaped)
    run_id = create_draft(store, task, suffix="list-sql-shaped")

    # When
    page = store.list_runs(limit=20, offset=0)

    # Then
    assert page.total == 1
    assert page.items[0].run_id == run_id
    assert page.items[0].goal == task.goal
