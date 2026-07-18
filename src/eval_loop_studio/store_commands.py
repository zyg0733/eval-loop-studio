"""Idempotent run creation and queueing commands."""

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from eval_loop_studio.canonical import canonical_sha256
from eval_loop_studio.domain import RunState
from eval_loop_studio.store_codec import (
    encode_time,
    load_run,
    parse_run_id,
    require_run,
    start_fingerprint,
    task_fingerprint,
)
from eval_loop_studio.store_idempotency import (
    IdempotencyAddress,
    IdempotencyEndpoint,
    IdempotencyRecord,
    find_replay,
    insert_record,
)
from eval_loop_studio.store_models import (
    IdempotencyKey,
    IdempotentWriteResult,
    InvalidAttemptError,
    InvalidStateError,
    NewRun,
    RequestFingerprint,
    RunId,
    StoredHttpResponse,
    StoredRun,
)
from eval_loop_studio.store_runs import insert_run


@dataclass(frozen=True, slots=True)
class CreateRunCommand:
    """Carry one draft request and its idempotency record."""

    run: NewRun
    key: IdempotencyKey
    fingerprint: RequestFingerprint
    response: StoredHttpResponse


@dataclass(frozen=True, slots=True)
class StartRunCommand:
    """Carry one queue transition and its idempotency record."""

    run_id: RunId
    key: IdempotencyKey
    queued_at: datetime
    response: StoredHttpResponse


def execute_create_run(
    connection: sqlite3.Connection,
    command: CreateRunCommand,
) -> IdempotentWriteResult:
    """Create one draft and its replay record in the caller transaction."""
    run_id = parse_run_id(str(command.run.run_id))
    if command.fingerprint != task_fingerprint(command.run.task):
        raise InvalidAttemptError(
            run_id=run_id,
            reason="non-canonical fingerprint",
        )
    stored = StoredRun(
        run_id=run_id,
        task=command.run.task,
        task_hash=canonical_sha256(command.run.task),
        state=RunState.DRAFT,
        app_version=command.run.app_version,
        model_version=command.run.model_version,
        verifier_version=command.run.verifier_version,
        created_at=command.run.created_at,
        cancel_requested=False,
    )
    address = IdempotencyAddress(IdempotencyEndpoint.CREATE_RUN, "", command.key)
    replay = find_replay(connection, address, command.fingerprint)
    if replay is not None:
        return replay
    if load_run(connection, run_id) is not None:
        raise InvalidStateError(run_id, RunState.DRAFT, "create")
    insert_run(connection, stored)
    insert_record(
        connection,
        IdempotencyRecord(address, command.fingerprint, command.response),
    )
    return IdempotentWriteResult(replayed=False, response=command.response)


def execute_start_run(
    connection: sqlite3.Connection,
    command: StartRunCommand,
) -> IdempotentWriteResult:
    """Queue one draft and its replay record in the caller transaction."""
    run_id = parse_run_id(str(command.run_id))
    fingerprint = start_fingerprint(run_id)
    address = IdempotencyAddress(
        IdempotencyEndpoint.START_RUN,
        run_id,
        command.key,
    )
    replay = find_replay(connection, address, fingerprint)
    if replay is not None:
        return replay
    current = require_run(connection, run_id)
    if current.state is not RunState.DRAFT:
        raise InvalidStateError(run_id, current.state, "start")
    cursor = connection.execute(
        """
        UPDATE runs SET state = 'QUEUED', queued_at = ?
        WHERE run_id = ? AND state = 'DRAFT'
        """,
        (encode_time(command.queued_at), run_id),
    )
    if cursor.rowcount != 1:
        raise InvalidStateError(run_id, current.state, "start")
    insert_record(
        connection,
        IdempotencyRecord(address, fingerprint, command.response),
    )
    return IdempotentWriteResult(replayed=False, response=command.response)
