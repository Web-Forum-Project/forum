import abc
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Base class for expected domain failures.

    Never raise this directly: subclasses declare the HTTP status and a
    meaningful machine-readable default code.
    """

    status_code: int
    default_code: str = "error"

    def __init__(
        self,
        detail: str,
        code: str | None = None,
        headers: Mapping[str, str] | None = None,
    ):
        if type(self) is AppError:
            raise TypeError(
                "AppError is abstract and must not be raised directly; "
                "use BadRequestError, AuthenticationError, AuthorizationError, "
                "NotFoundError or ConflictError."
            )
        self.detail = detail
        self.code = code or self.default_code
        self.headers = dict(headers) if headers else None
        super().__init__(detail)


class BadRequestError(AppError):
    status_code = 400
    default_code = "bad_request"


class AuthenticationError(AppError):
    status_code = 401
    default_code = "not_authenticated"
    _BEARER_HEADER = {"WWW-Authenticate": "Bearer"}

    def __init__(
        self,
        detail: str = "Authentication required",
        code: str | None = None,
        headers: Mapping[str, str] | None = None,
    ):
        super().__init__(
            detail=detail,
            code=code,
            headers=headers or self._BEARER_HEADER,
        )


class AuthorizationError(AppError):
    status_code = 403
    default_code = "forbidden"


class NotFoundError(AppError):
    status_code = 404
    default_code = "not_found"


class ConflictError(AppError):
    status_code = 409
    default_code = "conflict"


def _json_safe(value):
    """Make pydantic error details JSON serializable.

    File uploads and other exotic objects can appear in ``input``; converting
    them to placeholders keeps the error response valid instead of failing.
    """
    if isinstance(value, Mapping):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (Decimal, Enum)):
        return _json_safe(value.value) if isinstance(value, Enum) else str(value)
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    if isinstance(value, bytearray):
        return f"<{len(value)} bytes>"
    return f"<{type(value).__name__}>"


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "code": exc.code},
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": _json_safe(exc.errors()), "code": "validation_error"},
        )
