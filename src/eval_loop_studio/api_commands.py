"""State-changing local JSON API routes."""

from functools import partial
from typing import Annotated, Final, assert_never

from anyio.to_thread import run_sync as run_sync_in_worker_thread
from fastapi import APIRouter, Header, Query, Response, status

from eval_loop_studio import __version__
from eval_loop_studio.api import (
    ApiContext,
    detail_bytes,
    load_detail,
    stored_response,
)
from eval_loop_studio.canonical import canonical_sha256
from eval_loop_studio.domain import RunState, TaskSpec
from eval_loop_studio.http_models import EmptyBody, NoQuery
from eval_loop_studio.store import (
    NewRun,
    StoredHttpResponse,
    new_run_id,
    parse_idempotency_key,
    parse_run_id,
    task_fingerprint,
)
from eval_loop_studio.store_models import (
    CancellationDisposition,
    RunDetail,
    StoredRun,
)

type IdempotencyHeader = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=1,
        max_length=128,
        pattern=r"^[!-~]+$",
        strict=True,
    ),
]

_VERIFIER_VERSION: Final = "1"


def build_command_api(context: ApiContext) -> APIRouter:
    """Construct create, start, and cancel routes."""
    router = APIRouter()

    @router.post(
        "/api/runs",
        status_code=status.HTTP_201_CREATED,
        response_model=RunDetail,
    )
    async def _create_run(
        task: TaskSpec,
        key: IdempotencyHeader,
        _query: Annotated[NoQuery, Query()],
    ) -> Response:
        run_id = new_run_id()
        created_at = context.clock.now()
        stored_run = StoredRun(
            run_id=run_id,
            task=task,
            task_hash=canonical_sha256(task),
            state=RunState.DRAFT,
            app_version=__version__,
            model_version=context.model_version,
            verifier_version=_VERIFIER_VERSION,
            created_at=created_at,
            cancel_requested=False,
        )
        body = detail_bytes(RunDetail(run=stored_run, attempts=()))
        response = StoredHttpResponse(
            status_code=status.HTTP_201_CREATED,
            body=body,
            location=f"/api/runs/{run_id}",
        )
        result = await run_sync_in_worker_thread(
            partial(
                context.store.create_run,
                NewRun(
                    run_id=run_id,
                    task=task,
                    app_version=__version__,
                    model_version=context.model_version,
                    verifier_version=_VERIFIER_VERSION,
                    created_at=created_at,
                ),
                key=parse_idempotency_key(key),
                fingerprint=task_fingerprint(task),
                response=response,
            )
        )
        return stored_response(result.response)

    _ = _create_run

    @router.post(
        "/api/runs/{run_id}/start",
        status_code=status.HTTP_202_ACCEPTED,
        response_model=RunDetail,
    )
    async def _start_run(
        run_id: str,
        _body: EmptyBody,
        key: IdempotencyHeader,
        _query: Annotated[NoQuery, Query()],
    ) -> Response:
        canonical_id = parse_run_id(run_id)
        detail = await load_detail(context.store, canonical_id)
        queued_at = context.clock.now()
        queued_detail = RunDetail(
            run=detail.run.model_copy(
                update={"state": RunState.QUEUED, "queued_at": queued_at}
            ),
            attempts=detail.attempts,
        )
        response = StoredHttpResponse(
            status_code=status.HTTP_202_ACCEPTED,
            body=detail_bytes(queued_detail),
        )
        result = await run_sync_in_worker_thread(
            partial(
                context.store.start_run,
                canonical_id,
                key=parse_idempotency_key(key),
                queued_at=queued_at,
                response=response,
            )
        )
        context.wake_worker()
        return stored_response(result.response)

    _ = _start_run

    @router.post(
        "/api/runs/{run_id}/cancel",
        response_model=RunDetail,
        responses={status.HTTP_202_ACCEPTED: {"model": RunDetail}},
    )
    async def _cancel_run(
        run_id: str,
        _query: Annotated[NoQuery, Query()],
    ) -> Response:
        canonical_id = parse_run_id(run_id)
        result = await run_sync_in_worker_thread(
            partial(
                context.store.cancel_run,
                canonical_id,
                cancelled_at=context.clock.now(),
            )
        )
        match result.disposition:
            case (
                CancellationDisposition.CANCELLED
                | CancellationDisposition.ALREADY_CANCELLED
            ):
                status_code = status.HTTP_200_OK
            case CancellationDisposition.REQUESTED:
                status_code = status.HTTP_202_ACCEPTED
            case unreachable:
                assert_never(unreachable)
        detail = RunDetail(run=result.run, attempts=result.attempts)
        return stored_response(
            StoredHttpResponse(
                status_code=status_code,
                body=detail_bytes(detail),
            )
        )

    _ = _cancel_run
    return router
