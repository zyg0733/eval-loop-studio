import sqlite3
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Event
from typing import override

import pytest

from eval_loop_studio.db import Database
from eval_loop_studio.store import RunStore
from tests.integration.store_helpers import create_draft, make_store, make_task


@pytest.mark.parametrize("repeat", range(5))
def test_list_runs_keeps_count_and_rows_on_one_snapshot_during_insert(
    tmp_path: Path,
    repeat: int,
) -> None:
    # Given
    database_path = tmp_path / "ledger.sqlite3"
    reader = make_store(database_path)
    writer_store = RunStore(database_path)
    seed_id = create_draft(reader, make_task(value="seed"), suffix=f"seed-{repeat}")
    page_select_ready = Event()
    insert_committed = Event()

    class InstrumentedReaderDatabase(Database):
        @contextmanager
        @override
        def connect(self) -> Generator[sqlite3.Connection]:
            with super().connect() as connection:

                def trace(statement: str) -> None:
                    if "FROM runs AS r" in statement:
                        page_select_ready.set()
                        _ = insert_committed.wait(timeout=5.0)

                connection.set_trace_callback(trace)
                yield connection

    database_attribute = "_db"
    setattr(reader, database_attribute, InstrumentedReaderDatabase(database_path))

    def insert_after_count() -> None:
        assert page_select_ready.wait(timeout=5.0)
        _ = create_draft(
            writer_store,
            make_task(value="committed-after-count"),
            suffix=f"after-count-{repeat}",
        )
        insert_committed.set()

    # When
    with ThreadPoolExecutor(max_workers=1) as executor:
        writer = executor.submit(insert_after_count)
        page = reader.list_runs(limit=100, offset=0)
        writer.result()

    # Then
    assert (page.total, len(page.items)) == (1, 1)
    assert tuple(item.run_id for item in page.items) == (seed_id,)
