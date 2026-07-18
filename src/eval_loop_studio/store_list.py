"""Typed, snapshot-consistent run listing."""

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Final, Literal, NamedTuple, override

from pydantic import Field, StrictBool, StrictInt, StrictStr, TypeAdapter

from eval_loop_studio.domain import FrozenModel, RunState
from eval_loop_studio.store_codec import decode_time
from eval_loop_studio.store_models import StoreError, TerminalErrorCategory

type PageField = Literal["limit", "offset"]
type PageLimit = Annotated[StrictInt, Field(ge=1, le=100)]
type PageOffset = Annotated[StrictInt, Field(ge=0, le=10_000)]
type PageTotal = Annotated[StrictInt, Field(ge=0)]
type AttemptCount = Annotated[StrictInt, Field(ge=0, le=5)]


@dataclass(frozen=True, slots=True)
class _PageBounds:
    minimum: int
    maximum: int


_LIMIT_FIELD: Final[PageField] = "limit"
_OFFSET_FIELD: Final[PageField] = "offset"
_LIMIT_BOUNDS: Final = _PageBounds(minimum=1, maximum=100)
_OFFSET_BOUNDS: Final = _PageBounds(minimum=0, maximum=10_000)


class RunSummary(FrozenModel):
    """Expose bounded run metadata without check or attempt bodies."""

    run_id: StrictStr
    goal: StrictStr
    state: RunState
    created_at: datetime
    queued_at: datetime | None
    started_at: datetime | None
    terminal_at: datetime | None
    max_iterations: Annotated[StrictInt, Field(ge=1, le=5)]
    attempt_count: AttemptCount
    cancel_requested: StrictBool
    terminal_error: TerminalErrorCategory | None


class RunPage(FrozenModel):
    """Return one immutable page and the total from the same snapshot."""

    items: tuple[RunSummary, ...]
    total: PageTotal
    limit: PageLimit
    offset: PageOffset


class InvalidPageBoundsError(StoreError):
    """Report a pagination value outside the repository contract."""

    field: PageField
    value: int
    minimum: int
    maximum: int

    def __init__(self, field: PageField, value: int, bounds: _PageBounds) -> None:
        """Initialize an exception that remains traceback-mutable."""
        self.field = field
        self.value = value
        self.minimum = bounds.minimum
        self.maximum = bounds.maximum
        super().__init__(field, value, bounds.minimum, bounds.maximum)

    @override
    def __str__(self) -> str:
        """Render a stable invalid-page diagnostic."""
        return (
            f"invalid {self.field}: {self.value}; "
            f"expected {self.minimum}..{self.maximum}"
        )


class _SummaryRow(NamedTuple):
    run_id: str
    goal: str
    state: RunState
    created_at: str
    queued_at: str | None
    started_at: str | None
    terminal_at: str | None
    max_iterations: int
    attempt_count: int
    cancel_requested: int
    terminal_error: TerminalErrorCategory | None


_COUNT_ROW: Final[TypeAdapter[tuple[int]]] = TypeAdapter(tuple[int])
_SUMMARY_ROWS: Final[TypeAdapter[tuple[_SummaryRow, ...]]] = TypeAdapter(
    tuple[_SummaryRow, ...]
)


def validate_page_bounds(*, limit: int, offset: int) -> None:
    """Reject page values outside the stable public contract."""
    if limit < _LIMIT_BOUNDS.minimum or limit > _LIMIT_BOUNDS.maximum:
        raise InvalidPageBoundsError(_LIMIT_FIELD, limit, _LIMIT_BOUNDS)
    if offset < _OFFSET_BOUNDS.minimum or offset > _OFFSET_BOUNDS.maximum:
        raise InvalidPageBoundsError(_OFFSET_FIELD, offset, _OFFSET_BOUNDS)


def load_run_page(
    connection: sqlite3.Connection,
    *,
    limit: int,
    offset: int,
) -> RunPage:
    """Load count and summaries inside the caller's read transaction."""
    total = _COUNT_ROW.validate_python(
        connection.execute("SELECT COUNT(*) FROM runs").fetchone()
    )[0]
    rows = _SUMMARY_ROWS.validate_python(
        connection.execute(
            """
            SELECT r.run_id,
                   json_extract(CAST(r.task_json AS TEXT), '$.goal'),
                   r.state, r.created_at, r.queued_at, r.started_at,
                   r.terminal_at,
                   json_extract(CAST(r.task_json AS TEXT), '$.max_iterations'),
                   COUNT(a.attempt_no), r.cancel_requested, r.terminal_error
            FROM runs AS r
            LEFT JOIN attempts AS a ON a.run_id = r.run_id
            GROUP BY r.run_id
            ORDER BY r.created_at DESC, r.run_id DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
    )
    items = tuple(
        RunSummary(
            run_id=row.run_id,
            goal=row.goal,
            state=row.state,
            created_at=decode_time(row.created_at),
            queued_at=decode_time(row.queued_at),
            started_at=decode_time(row.started_at),
            terminal_at=decode_time(row.terminal_at),
            max_iterations=row.max_iterations,
            attempt_count=row.attempt_count,
            cancel_requested=bool(row.cancel_requested),
            terminal_error=row.terminal_error,
        )
        for row in rows
    )
    return RunPage(items=items, total=total, limit=limit, offset=offset)
