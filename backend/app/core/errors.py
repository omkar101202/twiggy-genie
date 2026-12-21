"""One error format for the whole app: {"error": {"code", "message", "next_step"}}.

Services raise AppError. The handlers below turn every error into that format,
including unexpected crashes, so no response ever contains a stack trace, SQL
or connection details. Full details of unexpected errors go only to the server log.
"""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

log = logging.getLogger("twiggy")


class AppError(Exception):
    def __init__(self, code: str, message: str, next_step: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.next_step = next_step
        self.status = status


def error_body(code: str, message: str, next_step: str) -> dict:
    return {"error": {"code": code, "message": message, "next_step": next_step}}


def _json(status: int, code: str, message: str, next_step: str) -> JSONResponse:
    return JSONResponse(status_code=status, content=error_body(code, message, next_step))


async def _app_error(request: Request, exc: AppError) -> JSONResponse:
    return _json(exc.status, exc.code, exc.message, exc.next_step)


async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Name the fields that are wrong, but never echo the submitted values back.
    fields = sorted({".".join(str(p) for p in e.get("loc", ())[1:]) or "body" for e in exc.errors()})
    return _json(422, "INVALID_INPUT", f"Some fields are missing or invalid: {', '.join(fields)}.",
                 "Check those fields and try again.")


async def _http_error(request: Request, exc: HTTPException) -> JSONResponse:
    if exc.status_code == 404:
        return _json(404, "NOT_FOUND", "There is nothing at this address.", "Check the URL.")
    if exc.status_code == 405:
        return _json(405, "METHOD_NOT_ALLOWED", "This address does not accept that method.",
                     "Check the API docs at /docs.")
    return _json(exc.status_code, "HTTP_ERROR", "The request could not be handled.", "Try again.")


async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
    log.error("Unexpected error on %s %s: %s", request.method, request.url.path, type(exc).__name__)
    return _json(500, "INTERNAL_ERROR", "Something went wrong on our side.", "Try again in a moment.")


def install(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected)
