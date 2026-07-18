"""SQLite connection and short-transaction primitives."""

import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Final, override

from pydantic import TypeAdapter

from eval_loop_studio.schema import SCHEMA_STATEMENTS, SCHEMA_VERSION

_VERSION_ROW: Final[TypeAdapter[tuple[int] | None]] = TypeAdapter(tuple[int] | None)
_TEXT_ROW: Final[TypeAdapter[tuple[str] | None]] = TypeAdapter(tuple[str] | None)


class UnsupportedSchemaVersionError(Exception):
    """Report a database newer or older than the embedded schema."""

    found: int

    def __init__(self, found: int) -> None:
        """Initialize the rejected version."""
        self.found = found
        super().__init__(found)

    @override
    def __str__(self) -> str:
        """Render a stable schema-version diagnostic."""
        return f"unsupported schema version {self.found}; expected {SCHEMA_VERSION}"


class Database:
    """Own connection configuration and transaction lifetime for one file."""

    path: Path

    def __init__(self, path: Path) -> None:
        """Bind the database file without opening a persistent connection."""
        self.path = path

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection]:
        """Yield a configured connection and always close it."""
        connection = sqlite3.connect(
            self.path,
            timeout=5.0,
            isolation_level=None,
            check_same_thread=False,
        )
        try:
            _ = connection.execute("PRAGMA foreign_keys = ON")
            _ = connection.execute("PRAGMA busy_timeout = 5000")
            yield connection
        finally:
            connection.close()

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection]:
        """Yield a write connection under one immediate transaction."""
        with self.connect() as connection, connection:
            _ = connection.execute("BEGIN IMMEDIATE")
            yield connection

    def initialize(self) -> None:
        """Create schema v1 once and reject unsupported on-disk versions."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            _ = _TEXT_ROW.validate_python(
                connection.execute("PRAGMA journal_mode = WAL").fetchone()
            )
        with self.transaction() as connection:
            version_row = _VERSION_ROW.validate_python(
                connection.execute("PRAGMA user_version").fetchone()
            )
            found = 0 if version_row is None else version_row[0]
            if found == 0:
                for statement in SCHEMA_STATEMENTS:
                    _ = connection.execute(statement)
                _ = connection.execute(
                    "INSERT INTO schema_meta(singleton, version) VALUES (1, ?)",
                    (SCHEMA_VERSION,),
                )
                _ = connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            elif found != SCHEMA_VERSION:
                raise UnsupportedSchemaVersionError(found=found)

    def schema_version(self) -> int:
        """Return the explicit embedded schema version from the database."""
        with self.connect() as connection:
            row = _VERSION_ROW.validate_python(
                connection.execute(
                    "SELECT version FROM schema_meta WHERE singleton = 1"
                ).fetchone()
            )
        if row is None:
            return 0
        return row[0]
