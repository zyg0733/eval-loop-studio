"""Typed local JSON API routes."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Annotated

from anyio.to_thread import run_sync as run_sync_in_worker_thread
from fastapi import APIRouter, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError

from eval_loop_studio.config import AppSettings
from eval_loop_studio.http_models import (
    HealthResponse,
    NoQuery,
    RunListQuery,
)
from eval_loop_studio.orchestrator import Clock
from eval_loop_studio.store import (
    RunPage,
    RunStore,
    StoredHttpResponse,
    parse_run_id,
)
from eval_loop_studio.store_models import RunDetail, RunId, RunNotFoundError


@dataclass(frozen=True, slots=True)
class ApiContext:
    """Bind initialized local services to route handlers."""

    settings: AppSettings
    store: RunStore
    wake_worker: Callable[[], None]
    clock: Clock
    model_version: str


def stored_response(stored: StoredHttpResponse) -> Response:
    """Render an exactly persisted idempotent JSON response."""
    response = Response(
        content=stored.body,
        status_code=stored.status_code,
        media_type="application/json",
    )
    if stored.location is not None:
        response.headers["Location"] = stored.location
    return response


def detail_bytes(detail: RunDetail) -> bytes:
    """Serialize only persisted RunDetail facts."""
    return detail.model_dump_json(exclude_computed_fields=True).encode()


async def load_detail(store: RunStore, run_id: RunId) -> RunDetail:
    """Load one typed detail or raise the public absence error."""
    detail = await run_sync_in_worker_thread(store.get_run, run_id)
    if detail is None:
        raise RunNotFoundError(run_id)
    return detail


def build_api(context: ApiContext) -> APIRouter:
    """Construct routes around one application-owned service context."""
    router = APIRouter()

    @router.get("/health")
    async def _health(_query: Annotated[NoQuery, Query()]) -> HealthResponse:
        return HealthResponse(runtime=context.settings.mode)

    _ = _health

    @router.get("/api/runs", response_model=RunPage)
    async def _list_runs(
        request: Request,
        query: Annotated[RunListQuery, Query()],
    ) -> Response:
        duplicate_limit = len(request.query_params.getlist("limit")) > 1
        duplicate_offset = len(request.query_params.getlist("offset")) > 1
        if duplicate_limit or duplicate_offset:
            raise RequestValidationError([])
        page = await run_sync_in_worker_thread(
            partial(
                context.store.list_runs,
                limit=query.limit,
                offset=query.offset,
            )
        )
        return Response(content=page.model_dump_json(), media_type="application/json")

    _ = _list_runs

    @router.get("/api/runs/{run_id}", response_model=RunDetail)
    async def _get_run(
        run_id: str,
        _query: Annotated[NoQuery, Query()],
    ) -> Response:
        canonical_id = parse_run_id(run_id)
        detail = await load_detail(context.store, canonical_id)
        return stored_response(
            StoredHttpResponse(
                status_code=status.HTTP_200_OK, body=detail_bytes(detail)
            )
        )

    _ = _get_run

    return router
