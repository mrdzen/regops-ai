"""One error shape for every failed request: `{"error": {"code", "message"}}` (SPEC-005).

- `ApiError` is an HTTP error raised by the API layer itself (the rate limit, a missing file).
- A service failure (`ServiceError`) is mapped to its status here, in `SERVICE_ERRORS`, so routes carry no
  `try`/`except` and the services know nothing of HTTP.
- Request validation errors and any unexpected exception get the same shape. An unexpected one is answered 500
  without details; Starlette re-raises it after the response, so the server logs its traceback.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..services import investigations as svc

CODES = {
    400: "bad_request",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    422: "validation_error",
    429: "rate_limited",
    500: "internal_error",
    503: "unavailable",
}

# Each service failure as (status, code); a subclass not listed here is a bug, answered 500.
SERVICE_ERRORS: dict[type[svc.ServiceError], tuple[int, str]] = {
    svc.RunNotFound: (404, "not_found"),
    svc.UnknownCatalogCase: (422, "validation_error"),
    svc.IdempotencyKeyReused: (422, "idempotency_key_reused"),
    svc.NotCancellable: (409, "conflict"),
    svc.ReportNotReady: (409, "conflict"),
    svc.QueueUnavailable: (503, "unavailable"),
}


class ApiError(StarletteHTTPException):
    def __init__(
        self, status_code: int, message: str, *, code: str | None = None, headers: dict[str, str] | None = None
    ):
        super().__init__(status_code=status_code, detail=message, headers=headers)
        self.code = code or CODES.get(status_code, "error")


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorOut(BaseModel):
    error: ErrorBody


def responses(*codes: int) -> dict[int | str, dict[str, Any]]:
    """The error responses a route can give, for its OpenAPI entry (`responses=responses(404, 409)`)."""
    return {code: {"model": ErrorOut, "description": CODES[code].replace("_", " ").capitalize()} for code in codes}


def _error(status: int, code: str, message: str, headers: Mapping[str, str] | None = None) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status, headers=headers)


def install(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = exc.code if isinstance(exc, ApiError) else CODES.get(exc.status_code, "error")
        return _error(exc.status_code, code, str(exc.detail), exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        parts = [f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors()]
        return _error(422, "validation_error", "; ".join(parts))

    @app.exception_handler(svc.ServiceError)
    async def service_error(request: Request, exc: svc.ServiceError) -> JSONResponse:
        if type(exc) not in SERVICE_ERRORS:
            raise exc  # a bug: answered 500 by the handler below
        status, code = SERVICE_ERRORS[type(exc)]
        return _error(status, code, str(exc))

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        return _error(500, "internal_error", "internal server error")
