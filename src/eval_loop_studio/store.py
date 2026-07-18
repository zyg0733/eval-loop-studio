"""SQLite-backed run repository."""

from datetime import datetime
from pathlib import Path

from eval_loop_studio.db import Database
from eval_loop_studio.domain import AttemptReceipt, RunState
from eval_loop_studio.store_attempts import (
    insert_attempt,
    require_running,
    resulting_state,
    validate_attempt,
)
from eval_loop_studio.store_codec import (
    encode_time,
    load_receipts,
    load_run,
    new_run_id,
    parse_idempotency_key,
    parse_run_id,
    require_run,
    start_fingerprint,
    task_fingerprint,
)
from eval_loop_studio.store_commands import (
    CreateRunCommand,
    StartRunCommand,
    execute_create_run,
    execute_start_run,
)
from eval_loop_studio.store_list import (
    InvalidPageBoundsError,
    RunPage,
    RunSummary,
    load_run_page,
    validate_page_bounds,
)
from eval_loop_studio.store_models import (
    CancellationDisposition,
    CancellationResult,
    DuplicateAttemptError,
    IdempotencyConflictError,
    IdempotencyKey,
    IdempotentWriteResult,
    InvalidAttemptError,
    InvalidIdempotencyKeyError,
    InvalidRunIdError,
    InvalidStateError,
    NewRun,
    RequestFingerprint,
    RunDetail,
    RunId,
    RunNotFoundError,
    StoredHttpResponse,
    StoredRun,
)
from eval_loop_studio.store_runs import (
    cancel,
    claim_next,
    complete_requested_cancellation,
    interrupt_active,
)

__all__ = [
    "CancellationDisposition",
    "CancellationResult",
    "DuplicateAttemptError",
    "IdempotencyConflictError",
    "InvalidAttemptError",
    "InvalidIdempotencyKeyError",
    "InvalidPageBoundsError",
    "InvalidRunIdError",
    "InvalidStateError",
    "NewRun",
    "RunNotFoundError",
    "RunPage",
    "RunStore",
    "RunSummary",
    "StoredHttpResponse",
    "new_run_id",
    "parse_idempotency_key",
    "parse_run_id",
    "start_fingerprint",
    "task_fingerprint",
]


class RunStore:
    """Persist immutable run and attempt facts in short transactions."""

    _db: Database

    def __init__(self, path: Path) -> None:
        """Bind one SQLite file without opening a persistent connection."""
        self._db = Database(path)

    def startup(self, recovered_at: datetime) -> int:
        """Initialize schema and interrupt work left active by a prior process."""
        self._db.initialize()
        with self._db.transaction() as connection:
            return interrupt_active(connection, recovered_at)

    def schema_version(self) -> int:
        """Return the explicit on-disk schema version."""
        return self._db.schema_version()

    def create_run(
        self,
        run: NewRun,
        *,
        key: IdempotencyKey,
        fingerprint: RequestFingerprint,
        response: StoredHttpResponse,
    ) -> IdempotentWriteResult:
        """Create a draft exactly once within the global create endpoint scope."""
        with self._db.transaction() as connection:
            return execute_create_run(
                connection,
                CreateRunCommand(run, key, fingerprint, response),
            )

    def start_run(
        self,
        run_id: RunId,
        *,
        key: IdempotencyKey,
        queued_at: datetime,
        response: StoredHttpResponse,
    ) -> IdempotentWriteResult:
        """Atomically transition a draft to the FIFO queue exactly once."""
        with self._db.transaction() as connection:
            return execute_start_run(
                connection,
                StartRunCommand(
                    run_id,
                    key,
                    queued_at,
                    response,
                ),
            )

    def claim_next(self, started_at: datetime) -> StoredRun | None:
        """Claim the oldest queued run only when no other run is active."""
        with self._db.transaction() as connection:
            return claim_next(connection, started_at)

    def record_attempt(
        self,
        run_id: RunId,
        receipt: AttemptReceipt,
        *,
        recorded_at: datetime,
    ) -> StoredRun:
        """Atomically append one receipt and derive the resulting run state."""
        canonical_id = parse_run_id(str(run_id))
        with self._db.transaction() as connection:
            current = require_run(connection, canonical_id)
            require_running(current)
            validate_attempt(connection, current, receipt)
            insert_attempt(connection, canonical_id, receipt, recorded_at)
            state, terminal_error = resulting_state(current, receipt)
            terminal_at = (
                None if state is RunState.RUNNING else encode_time(recorded_at)
            )
            cursor = connection.execute(
                """
                UPDATE runs SET state = ?, terminal_at = ?, terminal_error = ?
                WHERE run_id = ? AND state = 'RUNNING'
                """,
                (state, terminal_at, terminal_error, canonical_id),
            )
            if cursor.rowcount != 1:
                raise InvalidStateError(canonical_id, current.state, "record attempt")
            return require_run(connection, canonical_id)

    def cancel_run(
        self, run_id: RunId, *, cancelled_at: datetime
    ) -> CancellationResult:
        """Cancel idle work immediately or request cooperative running cancellation."""
        canonical_id = parse_run_id(str(run_id))
        with self._db.transaction() as connection:
            return cancel(connection, canonical_id, cancelled_at)

    def complete_requested_cancellation(
        self,
        run_id: RunId,
        *,
        completed_at: datetime,
    ) -> StoredRun:
        """Complete a requested RUNNING cancellation atomically."""
        canonical_id = parse_run_id(str(run_id))
        with self._db.transaction() as connection:
            return complete_requested_cancellation(
                connection,
                canonical_id,
                completed_at,
            )

    def get_run(self, run_id: RunId) -> RunDetail | None:
        """Load one run and all immutable attempt receipts."""
        canonical_id = parse_run_id(str(run_id))
        with self._db.connect() as connection, connection:
            _ = connection.execute("BEGIN")
            run = load_run(connection, canonical_id)
            if run is None:
                return None
            receipts = load_receipts(connection, canonical_id)
        return RunDetail(run=run, attempts=receipts)

    def list_runs(self, *, limit: int, offset: int) -> RunPage:
        """List summary metadata from one consistent SQLite snapshot."""
        validate_page_bounds(limit=limit, offset=offset)
        with self._db.connect() as connection, connection:
            _ = connection.execute("BEGIN")
            return load_run_page(connection, limit=limit, offset=offset)
