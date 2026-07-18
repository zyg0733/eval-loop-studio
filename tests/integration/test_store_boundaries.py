import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from eval_loop_studio.db import UnsupportedSchemaVersionError
from eval_loop_studio.store import (
    InvalidAttemptError,
    InvalidIdempotencyKeyError,
    InvalidRunIdError,
    NewRun,
    StoredHttpResponse,
    new_run_id,
    parse_idempotency_key,
    parse_run_id,
    start_fingerprint,
    task_fingerprint,
)
from eval_loop_studio.store_models import RequestFingerprint
from tests.integration.store_helpers import (
    BASE_TIME,
    create_draft,
    make_store,
    make_task,
)

_BLOB_ROW: TypeAdapter[tuple[bytes]] = TypeAdapter(tuple[bytes])
_VERSION_ROW: TypeAdapter[tuple[int]] = TypeAdapter(tuple[int])


@pytest.mark.parametrize(
    "value",
    ["", "x" * 129, "contains space", "line\nfeed", "tab\tkey", "é", "\x7f"],
)
def test_idempotency_key_rejects_non_visible_or_out_of_bound_values(
    value: str,
) -> None:
    # Given / When / Then
    with pytest.raises(InvalidIdempotencyKeyError):
        _ = parse_idempotency_key(value)


@pytest.mark.parametrize("value", ["x", "!" * 128, "x');DROP-TABLE-runs;--"])
def test_idempotency_key_preserves_every_valid_byte_without_normalization(
    value: str,
) -> None:
    # Given / When
    parsed = parse_idempotency_key(value)

    # Then
    assert parsed == value


def test_sql_shaped_idempotency_key_is_stored_as_data_and_schema_survives(
    tmp_path: Path,
) -> None:
    # Given
    database_path = tmp_path / "ledger.sqlite3"
    store = make_store(database_path)
    task = make_task()
    key = parse_idempotency_key("x');DROP_TABLE_runs;--")

    # When
    result = store.create_run(
        NewRun(
            run_id=new_run_id(),
            task=task,
            app_version="0.1.0",
            model_version="demo-v1",
            verifier_version="1",
            created_at=BASE_TIME,
        ),
        key=key,
        fingerprint=task_fingerprint(task),
        response=StoredHttpResponse(status_code=201, body=b"safe"),
    )

    # Then
    assert result.replayed is False
    assert store.schema_version() == 1


def test_request_fingerprints_are_exact_canonical_utf8_bytes(tmp_path: Path) -> None:
    # Given
    database_path = tmp_path / "ledger.sqlite3"
    store = make_store(database_path)
    task = make_task(value="Café")
    run_id = new_run_id()

    # When
    _ = store.create_run(
        NewRun(
            run_id=run_id,
            task=task,
            app_version="0.1.0",
            model_version="demo-v1",
            verifier_version="1",
            created_at=BASE_TIME,
        ),
        key=parse_idempotency_key("fingerprint"),
        fingerprint=task_fingerprint(task),
        response=StoredHttpResponse(status_code=201, body=b"created"),
    )

    # Then
    with closing(sqlite3.connect(database_path)) as connection:
        stored = _BLOB_ROW.validate_python(
            connection.execute(
                """
                SELECT request_fingerprint FROM idempotency
                WHERE endpoint = 'create_run' AND idempotency_key = ?
                """,
                ("fingerprint",),
            ).fetchone()
        )[0]
    assert stored == task_fingerprint(task)
    assert start_fingerprint(run_id) == f'{{"run_id":"{run_id}"}}'.encode()


def test_noncanonical_create_fingerprint_is_rejected_before_any_write(
    tmp_path: Path,
) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    task = make_task()
    run_id = new_run_id()

    # When / Then
    with pytest.raises(InvalidAttemptError, match="non-canonical fingerprint"):
        _ = store.create_run(
            NewRun(
                run_id=run_id,
                task=task,
                app_version="0.1.0",
                model_version="demo-v1",
                verifier_version="1",
                created_at=BASE_TIME,
            ),
            key=parse_idempotency_key("bad-fingerprint"),
            fingerprint=RequestFingerprint(b"not-canonical"),
            response=StoredHttpResponse(status_code=201, body=b"must-not-write"),
        )
    assert store.get_run(run_id) is None


@pytest.mark.parametrize(
    "value",
    [
        "not-a-uuid",
        "AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA",
        "00000000-0000-1000-8000-000000000000",
        "00000000000040008000000000000000",
    ],
)
def test_run_id_parser_rejects_malformed_noncanonical_or_non_v4(value: str) -> None:
    # Given / When / Then
    with pytest.raises(InvalidRunIdError):
        _ = parse_run_id(value)


def test_same_key_is_independent_across_start_run_scopes(tmp_path: Path) -> None:
    # Given
    store = make_store(tmp_path / "ledger.sqlite3")
    task = make_task()
    first_id = create_draft(store, task, suffix="scope-first")
    second_id = create_draft(store, task, suffix="scope-second")
    key = parse_idempotency_key("shared-across-runs")

    # When
    first = store.start_run(
        first_id,
        key=key,
        queued_at=BASE_TIME,
        response=StoredHttpResponse(status_code=202, body=b"first"),
    )
    second = store.start_run(
        second_id,
        key=key,
        queued_at=BASE_TIME,
        response=StoredHttpResponse(status_code=202, body=b"second"),
    )

    # Then
    assert first.replayed is False
    assert second.replayed is False


def test_startup_rejects_unknown_schema_version_without_mutating_database(
    tmp_path: Path,
) -> None:
    # Given
    database_path = tmp_path / "future.sqlite3"
    with closing(sqlite3.connect(database_path)) as connection:
        _ = connection.execute("PRAGMA user_version = 2")

    # When / Then
    with pytest.raises(UnsupportedSchemaVersionError, match="version 2"):
        _ = make_store(database_path)
    with closing(sqlite3.connect(database_path)) as connection:
        version = _VERSION_ROW.validate_python(
            connection.execute("PRAGMA user_version").fetchone()
        )
    assert version == (2,)
