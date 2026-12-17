"""Turns exceptions into HTTP responses."""

import time
import uuid

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout

from ..exceptions import Conflict, DomainError, Invalid, NotFound
from ..logger import log

STATUS = {NotFound: 404, Conflict: 409, Invalid: 422}


def error(status: int, code: str, message: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message}}, status_code=status, headers=headers
    )


async def access_log(request: Request, call_next):
    request.state.request_id = uuid.uuid4().hex[:12]
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        log.error(
            "unhandled_error request_id=%s type=%s",
            request.state.request_id, type(exc).__name__,
        )
        response = error(500, "internal_error", "Unexpected error.")
    response.headers["X-Request-ID"] = request.state.request_id
    log.info(
        "request request_id=%s method=%s path=%s status=%s duration_ms=%.1f",
        request.state.request_id, request.method, request.url.path,
        response.status_code, (time.perf_counter() - started) * 1000,
    )
    return response


async def on_domain_error(request: Request, exc: DomainError):
    log.info("rejected request_id=%s code=%s", request.state.request_id, exc.code)
    status = next(code for kind, code in STATUS.items() if isinstance(exc, kind))
    return error(status, exc.code, exc.message)


async def on_validation_error(request: Request, exc: RequestValidationError):
    # Name the bad fields without echoing the submitted values back.
    fields = "; ".join(
        f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
    )
    log.info("rejected request_id=%s code=invalid_input", request.state.request_id)
    return error(422, "invalid_input", fields)


async def on_database_unavailable(request: Request, exc: Exception):
    # Lost connection, lock/statement timeout, deadlock, serialisation failure.
    log.error(
        "database_error request_id=%s type=%s sqlstate=%s",
        request.state.request_id, type(exc).__name__, getattr(exc, "sqlstate", None),
    )
    return error(
        503, "temporarily_unavailable",
        "Please retry. For reservations, reuse the same Idempotency-Key.",
        {"Retry-After": "1"},
    )


def register_error_handling(app: FastAPI) -> None:
    app.middleware("http")(access_log)
    app.add_exception_handler(DomainError, on_domain_error)
    app.add_exception_handler(RequestValidationError, on_validation_error)
    app.add_exception_handler(psycopg.OperationalError, on_database_unavailable)
    app.add_exception_handler(PoolTimeout, on_database_unavailable)
