"""Endpoint-scoped idempotency persistence."""

import sqlite3
from dataclasses import dataclass
from enum import StrEnum, unique
from typing import Final, NamedTuple

from pydantic import TypeAdapter

from eval_loop_studio.store_models import (
    IdempotencyConflictError,
    IdempotencyKey,
    IdempotentWriteResult,
    RequestFingerprint,
    StoredHttpResponse,
)


@unique
class IdempotencyEndpoint(StrEnum):
    """Identify each independently scoped idempotent mutation."""

    CREATE_RUN = "create_run"
    START_RUN = "start_run"


@dataclass(frozen=True, slots=True)
class IdempotencyAddress:
    """Identify one case-sensitive endpoint, run scope, and key tuple."""

    endpoint: IdempotencyEndpoint
    scope: str
    key: IdempotencyKey


@dataclass(frozen=True, slots=True)
class IdempotencyRecord:
    """Carry one canonical request and its exact stored response."""

    address: IdempotencyAddress
    fingerprint: RequestFingerprint
    response: StoredHttpResponse


class _IdempotencyRow(NamedTuple):
    fingerprint: bytes
    status_code: int
    body: bytes
    location: str | None


_ROW: Final[TypeAdapter[_IdempotencyRow | None]] = TypeAdapter(_IdempotencyRow | None)


def find_replay(
    connection: sqlite3.Connection,
    address: IdempotencyAddress,
    fingerprint: RequestFingerprint,
) -> IdempotentWriteResult | None:
    """Return an exact replay, absence, or typed fingerprint conflict."""
    row = _ROW.validate_python(
        connection.execute(
            """
            SELECT request_fingerprint, response_status, response_body,
                   response_location
            FROM idempotency
            WHERE endpoint = ? AND run_scope = ? AND idempotency_key = ?
            """,
            (address.endpoint, address.scope, address.key),
        ).fetchone()
    )
    if row is None:
        return None
    if row.fingerprint != fingerprint:
        raise IdempotencyConflictError(
            address.endpoint,
            address.scope,
            address.key,
        )
    return IdempotentWriteResult(
        replayed=True,
        response=StoredHttpResponse(
            status_code=row.status_code,
            body=row.body,
            location=row.location,
        ),
    )


def insert_record(
    connection: sqlite3.Connection,
    record: IdempotencyRecord,
) -> None:
    """Insert one immutable request/response record inside the caller transaction."""
    _ = connection.execute(
        """
        INSERT INTO idempotency(
            endpoint, run_scope, idempotency_key, request_fingerprint,
            response_status, response_body, response_location
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            record.address.endpoint,
            record.address.scope,
            record.address.key,
            record.fingerprint,
            record.response.status_code,
            record.response.body,
            record.response.location,
        ),
    )
