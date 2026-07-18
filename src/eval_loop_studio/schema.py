"""Embedded SQLite schema v1."""

from typing import Final

SCHEMA_VERSION: Final[int] = 1

SCHEMA_STATEMENTS: Final[tuple[str, ...]] = (
    """
    CREATE TABLE schema_meta (
        singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
        version INTEGER NOT NULL CHECK (version >= 1)
    ) STRICT
    """,
    """
    CREATE TABLE runs (
        run_id TEXT PRIMARY KEY,
        task_json BLOB NOT NULL,
        task_hash TEXT NOT NULL CHECK (
            length(task_hash) = 64 AND task_hash NOT GLOB '*[^0-9a-f]*'
        ),
        state TEXT NOT NULL CHECK (state IN (
            'DRAFT','QUEUED','RUNNING','PASSED','EXHAUSTED','FAILED',
            'CANCELLED','INTERRUPTED'
        )),
        app_version TEXT NOT NULL,
        model_version TEXT NOT NULL,
        verifier_version TEXT NOT NULL,
        created_at TEXT NOT NULL,
        queued_at TEXT,
        started_at TEXT,
        terminal_at TEXT,
        cancel_requested INTEGER NOT NULL DEFAULT 0
            CHECK (cancel_requested IN (0, 1)),
        terminal_error TEXT CHECK (terminal_error IN (
            'TIMEOUT','PROVIDER','CONTENT_FILTER','USAGE_LIMIT',
            'INVALID_OUTPUT','INTERNAL'
        )),
        CHECK (
            (state = 'FAILED' AND terminal_error IS NOT NULL) OR
            (state <> 'FAILED' AND terminal_error IS NULL)
        )
    ) STRICT
    """,
    """
    CREATE TABLE run_checks (
        run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE RESTRICT,
        position INTEGER NOT NULL CHECK (position BETWEEN 1 AND 5),
        kind TEXT NOT NULL CHECK (kind IN (
            'contains','not_contains','min_chars','max_chars',
            'valid_json','json_has_keys'
        )),
        check_json BLOB NOT NULL,
        PRIMARY KEY (run_id, position)
    ) STRICT
    """,
    """
    CREATE TABLE attempts (
        run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE RESTRICT,
        attempt_no INTEGER NOT NULL CHECK (attempt_no BETWEEN 1 AND 5),
        outcome TEXT NOT NULL CHECK (outcome IN (
            'GENERATED','TIMEOUT','PROVIDER','CONTENT_FILTER','USAGE_LIMIT',
            'INVALID_OUTPUT','INTERNAL'
        )),
        receipt_json BLOB NOT NULL,
        task_hash TEXT NOT NULL,
        app_version TEXT NOT NULL,
        model_version TEXT NOT NULL,
        verifier_version TEXT NOT NULL,
        candidate TEXT,
        message TEXT,
        usage_request_count INTEGER,
        usage_input_tokens INTEGER,
        usage_output_tokens INTEGER,
        usage_total_tokens INTEGER,
        recorded_at TEXT NOT NULL,
        PRIMARY KEY (run_id, attempt_no),
        CHECK (
            (outcome = 'GENERATED' AND candidate IS NOT NULL AND
             message IS NULL AND usage_request_count = 1 AND
             usage_input_tokens IS NOT NULL AND usage_output_tokens IS NOT NULL AND
             usage_total_tokens IS NOT NULL) OR
            (outcome <> 'GENERATED' AND candidate IS NULL AND message IS NOT NULL AND
             ((usage_request_count IS NULL AND usage_input_tokens IS NULL AND
               usage_output_tokens IS NULL AND usage_total_tokens IS NULL) OR
              (usage_request_count = 1 AND usage_input_tokens IS NOT NULL AND
               usage_output_tokens IS NOT NULL AND usage_total_tokens IS NOT NULL)))
        )
    ) STRICT
    """,
    """
    CREATE TABLE attempt_checks (
        run_id TEXT NOT NULL,
        attempt_no INTEGER NOT NULL,
        position INTEGER NOT NULL CHECK (position BETWEEN 1 AND 5),
        kind TEXT NOT NULL CHECK (kind IN (
            'contains','not_contains','min_chars','max_chars',
            'valid_json','json_has_keys'
        )),
        passed INTEGER NOT NULL CHECK (passed IN (0, 1)),
        expected TEXT NOT NULL,
        observed TEXT NOT NULL,
        PRIMARY KEY (run_id, attempt_no, position),
        FOREIGN KEY (run_id, attempt_no)
            REFERENCES attempts(run_id, attempt_no) ON DELETE RESTRICT
    ) STRICT
    """,
    """
    CREATE TABLE idempotency (
        endpoint TEXT NOT NULL CHECK (endpoint IN ('create_run','start_run')),
        run_scope TEXT NOT NULL,
        idempotency_key TEXT NOT NULL CHECK (
            length(idempotency_key) BETWEEN 1 AND 128 AND
            idempotency_key NOT GLOB '*[^!-~]*'
        ),
        request_fingerprint BLOB NOT NULL,
        response_status INTEGER NOT NULL CHECK (response_status BETWEEN 100 AND 599),
        response_body BLOB NOT NULL,
        response_location TEXT,
        PRIMARY KEY (endpoint, run_scope, idempotency_key)
    ) STRICT
    """,
    "CREATE INDEX runs_fifo_queue ON runs(state, queued_at, run_id)",
    """
    CREATE TRIGGER terminal_runs_are_immutable BEFORE UPDATE OF state ON runs
    WHEN OLD.state IN (
        'PASSED','EXHAUSTED','FAILED','CANCELLED','INTERRUPTED'
    ) AND NEW.state <> OLD.state
    BEGIN SELECT RAISE(ABORT, 'terminal run state is immutable'); END
    """,
    """
    CREATE TRIGGER attempts_are_immutable BEFORE UPDATE ON attempts
    BEGIN SELECT RAISE(ABORT, 'attempt receipts are immutable'); END
    """,
    """
    CREATE TRIGGER attempts_cannot_be_deleted BEFORE DELETE ON attempts
    BEGIN SELECT RAISE(ABORT, 'attempt receipts are immutable'); END
    """,
    """
    CREATE TRIGGER attempt_checks_are_immutable BEFORE UPDATE ON attempt_checks
    BEGIN SELECT RAISE(ABORT, 'attempt check receipts are immutable'); END
    """,
    """
    CREATE TRIGGER attempt_checks_cannot_be_deleted BEFORE DELETE ON attempt_checks
    BEGIN SELECT RAISE(ABORT, 'attempt check receipts are immutable'); END
    """,
    """
    CREATE TRIGGER canonical_run_checks_are_immutable BEFORE UPDATE ON run_checks
    BEGIN SELECT RAISE(ABORT, 'canonical run checks are immutable'); END
    """,
    """
    CREATE TRIGGER canonical_run_checks_cannot_be_deleted BEFORE DELETE ON run_checks
    BEGIN SELECT RAISE(ABORT, 'canonical run checks are immutable'); END
    """,
    """
    CREATE TRIGGER idempotency_records_are_immutable BEFORE UPDATE ON idempotency
    BEGIN SELECT RAISE(ABORT, 'idempotency records are immutable'); END
    """,
    """
    CREATE TRIGGER idempotency_records_cannot_be_deleted BEFORE DELETE ON idempotency
    BEGIN SELECT RAISE(ABORT, 'idempotency records are immutable'); END
    """,
)
