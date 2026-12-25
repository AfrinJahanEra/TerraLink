"""One error shape for the whole API.

Every failure answers {"error": {"code": ..., "message": ..., "details": ...}}. `message` is plain language a person can
read; `code` is for the frontend to branch on. Services raise AppError subclasses and never think about HTTP.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic_core import PydanticCustomError
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("terralink")


class AppError(Exception):
    status_code = 400
    code = "bad_request"
    headers: dict[str, str] | None = None

    def __init__(self, message: str, *, details: dict | list | None = None, code: str | None = None):
        super().__init__(message)
        self.message = message
        self.details = details
        if code:
            self.code = code


class Unauthorized(AppError):
    """No valid sign-in. The browser should send the person to the sign-in page."""

    status_code = 401
    code = "unauthorized"
    headers = {"WWW-Authenticate": "Bearer"}


class Forbidden(AppError):
    """Signed in, but not allowed to do this."""

    status_code = 403
    code = "forbidden"


class NotFound(AppError):
    status_code = 404
    code = "not_found"


class Invalid(AppError):
    """The request is well formed but a value breaks a rule (a reason that is too short, a date in the future)."""

    status_code = 422
    code = "invalid"


class Conflict(AppError):
    """The request is fine but the record's state doesn't allow it (a workflow move that isn't permitted)."""

    status_code = 409
    code = "conflict"


class ServiceUnavailable(AppError):
    """Something we depend on (the database) is down. Safe for the caller to retry shortly."""

    status_code = 503
    code = "not_ready"


def error_body(code: str, message: str, details=None) -> dict:
    body = {"code": code, "message": message}
    if details is not None:
        body["details"] = details
    return {"error": body}


def plain_refusal(code: str, message: str) -> PydanticCustomError:
    """For a schema rule that has its own words. Raised in a validator, it reaches the person as this code and message
    instead of "Some fields are not valid."."""
    return PydanticCustomError(code, message, {"plain": True})


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(_: Request, error: AppError):
        return JSONResponse(
            error_body(error.code, error.message, error.details), status_code=error.status_code, headers=error.headers
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, error: RequestValidationError):
        problems = [
            {"field": ".".join(str(part) for part in item["loc"][1:]) or str(item["loc"][0]), "message": item["msg"]}
            for item in error.errors()
        ]
        code, message = "validation_error", "Some fields are not valid."
        only = error.errors()[0] if len(problems) == 1 else {}
        if only.get("ctx", {}).get("plain"):
            code, message = only["type"], only["msg"]
        return JSONResponse(error_body(code, message, problems), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, error: StarletteHTTPException):
        codes = {404: "not_found", 405: "method_not_allowed"}
        message = {404: "That address does not exist.", 405: "That method is not allowed here."}.get(
            error.status_code, str(error.detail)
        )
        return JSONResponse(
            error_body(codes.get(error.status_code, "http_error"), message),
            status_code=error.status_code,
            headers=getattr(error, "headers", None),
        )

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception):
        # The traceback goes to the log; the caller gets nothing that reveals how the server works.
        log.error("Unhandled error on %s %s", request.method, request.url.path, exc_info=error)
        return JSONResponse(
            error_body("internal_error", "Something went wrong on our side. Try again in a moment."), status_code=500
        )
