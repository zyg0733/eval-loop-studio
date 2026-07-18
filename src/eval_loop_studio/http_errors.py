"""Sanitized HTTP error translation."""

from typing import Final, Literal, override

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from eval_loop_studio.http_models import ProblemResponse
from eval_loop_studio.store import InvalidPageBoundsError
from eval_loop_studio.store_models import (
    IdempotencyConflictError,
    InvalidIdempotencyKeyError,
    InvalidRunIdError,
    InvalidStateError,
    RunNotFoundError,
)

type ProblemCode = Literal[
    "VALIDATION_ERROR",
    "RUN_NOT_FOUND",
    "IDEMPOTENCY_CONFLICT",
    "INVALID_STATE",
    "INTERNAL_ERROR",
]

_CONTENT_SECURITY_POLICY: Final = str.join(
    "; ",
    (
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self'",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'none'",
        "frame-ancestors 'none'",
        "form-action 'self'",
    ),
)

_SECURITY_HEADERS: Final = (
    (
        "Content-Security-Policy",
        _CONTENT_SECURITY_POLICY,
    ),
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
    ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
    ("Cache-Control", "no-store"),
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Apply the same local-only browser policy to every response."""

    @override
    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        response = await call_next(request)
        content_type = response.headers.get("content-type", "")
        if (
            response.status_code >= status.HTTP_400_BAD_REQUEST
            and not content_type.startswith("application/problem+json")
        ):
            if response.status_code == status.HTTP_404_NOT_FOUND:
                response = _problem(
                    status_code=status.HTTP_404_NOT_FOUND,
                    code="RUN_NOT_FOUND",
                    title="Resource Not Found",
                    detail="The requested resource does not exist",
                )
            else:
                response = _problem(
                    status_code=response.status_code,
                    code="VALIDATION_ERROR",
                    title="Invalid Request",
                    detail="The request method or resource is not available",
                )
        for name, value in _SECURITY_HEADERS:
            response.headers[name] = value
        return response


def _problem(
    *,
    status_code: int,
    code: ProblemCode,
    title: str,
    detail: str,
) -> JSONResponse:
    problem = ProblemResponse(
        type=f"urn:eval-loop-studio:problem:{code.lower().replace('_', '-')}",
        title=title,
        status=status_code,
        detail=detail,
        code=code,
    )
    response = JSONResponse(
        status_code=status_code,
        content=problem.model_dump(mode="json"),
        media_type="application/problem+json",
    )
    for name, value in _SECURITY_HEADERS:
        response.headers[name] = value
    return response


async def _validation_error(
    _request: Request,
    _error: Exception,
) -> JSONResponse:
    return _problem(
        status_code=422,
        code="VALIDATION_ERROR",
        title="Validation Error",
        detail="Request validation failed",
    )


async def _run_not_found(
    _request: Request,
    _error: Exception,
) -> JSONResponse:
    return _problem(
        status_code=404,
        code="RUN_NOT_FOUND",
        title="Run Not Found",
        detail="The requested run does not exist",
    )


async def _idempotency_conflict(
    _request: Request,
    _error: Exception,
) -> JSONResponse:
    return _problem(
        status_code=409,
        code="IDEMPOTENCY_CONFLICT",
        title="Idempotency Conflict",
        detail="The idempotency key was already used for another request",
    )


async def _invalid_state(
    _request: Request,
    _error: Exception,
) -> JSONResponse:
    return _problem(
        status_code=409,
        code="INVALID_STATE",
        title="Invalid Run State",
        detail="The requested transition is not allowed",
    )


async def _internal_error(
    _request: Request,
    _error: Exception,
) -> JSONResponse:
    return _problem(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        code="INTERNAL_ERROR",
        title="Internal Server Error",
        detail="The server could not complete the request",
    )


def install_exception_handlers(app: FastAPI) -> None:
    """Install one fixed, secret-free representation for expected failures."""
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(InvalidIdempotencyKeyError, _validation_error)
    app.add_exception_handler(InvalidRunIdError, _validation_error)
    app.add_exception_handler(InvalidPageBoundsError, _validation_error)
    app.add_exception_handler(RunNotFoundError, _run_not_found)
    app.add_exception_handler(IdempotencyConflictError, _idempotency_conflict)
    app.add_exception_handler(InvalidStateError, _invalid_state)
    app.add_exception_handler(Exception, _internal_error)
    app.add_middleware(SecurityHeadersMiddleware)
