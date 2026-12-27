"""Refusals by a dashboard address, and fields that break a rule: { "error": { "type", "message" } }.

FastAPI's own answers (unknown address, wrong method, a body that isn't UTF-8) and crashes keep FastAPI's shape.
"""
import math

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class DashboardError(Exception):
    """The dashboard's request is refused. `message` is shown to the person."""

    def __init__(self, type_: str, message: str, http_status: int) -> None:
        super().__init__(message)
        self.type = type_
        self.message = message
        self.http_status = http_status


def bad_request(message: str) -> DashboardError:
    return DashboardError("bad_request", message, 400)


def not_found(message: str = "Nobody has this username") -> DashboardError:
    return DashboardError("not_found", message, 404)


def out_of_date(message: str) -> DashboardError:
    """What's on the page changed meanwhile, so the button that was pressed no longer fits."""
    return DashboardError("out_of_date", message, 409)


def key_unreadable() -> DashboardError:
    # Not why: that's about the secret in .env, and goes in the gateway's own log.
    return DashboardError("key_unreadable", "This key can't be shown", 500)


def last_admin() -> DashboardError:
    return DashboardError("last_admin", "there must always be at least one admin", 409)


def already_taken(message: str = "already taken") -> DashboardError:
    return DashboardError("already_taken", message, 409)


def blocked() -> DashboardError:
    return DashboardError("blocked", "This username or email is blocked", 409)


def wrong_details() -> DashboardError:
    return DashboardError("wrong_details", "wrong username or password", 401)


def whole_minutes(seconds: int) -> int:
    """As a wait is told to a person: never shorter than it is."""
    return math.ceil(seconds / 60)


def too_many_tries(seconds: int) -> DashboardError:
    minutes = whole_minutes(seconds)
    wait = "1 minute" if minutes == 1 else f"{minutes} minutes"
    return DashboardError("too_many_tries", f"Too many tries. Try again in {wait}.", 429)


def still_waiting() -> DashboardError:
    return DashboardError("waiting", "Your account is still waiting for approval", 403)


def not_allowed() -> DashboardError:
    return DashboardError("not_allowed", "Only admins can do this", 403)


def not_from_the_dashboard() -> DashboardError:
    return DashboardError("not_allowed", "Changes can only be made from the dashboard itself", 403)


def not_logged_in() -> DashboardError:
    return DashboardError("not_logged_in", "not logged in", 401)


def logged_out() -> DashboardError:
    return DashboardError("logged_out", "You've been logged out", 401)


async def _answer(_request: Request, error: DashboardError) -> JSONResponse:
    return JSONResponse(
        status_code=error.http_status, content={"error": {"type": error.type, "message": error.message}}
    )


async def _answer_invalid_fields(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Only the field's name and the rule it broke. FastAPI's own answer repeats the input, so also a password.
    first = exc.errors()[0]
    field = [part for part in first["loc"] if isinstance(part, str)][-1]
    message = f"{field}: {first['msg']}"
    if first["type"] == "string_too_short":  # in the dashboard's own words, not the library's
        shortest = first["ctx"]["min_length"]
        message = f"{field} needed" if shortest == 1 else f"{field} must be at least {shortest} characters"
    elif first["type"] == "string_too_long":
        message = f"{field} must be at most {first['ctx']['max_length']} characters"
    elif first["type"] == "missing":
        message = f"{field} needed"
    return await _answer(request, bad_request(message))


def add_error_answers(app: FastAPI) -> None:
    app.add_exception_handler(DashboardError, _answer)
    # Only dashboard addresses let FastAPI check their fields: the apps' address reads its body itself.
    app.add_exception_handler(RequestValidationError, _answer_invalid_fields)
