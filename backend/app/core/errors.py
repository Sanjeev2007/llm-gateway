"""Every error an app can get has one shape: the reason, and the request ID if the request was saved (US-NF2)."""
from typing import Literal

from fastapi.responses import JSONResponse

from app.core.text import clean_text

PROVIDER_LABELS = {
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "northwind": "Northwind AI",
}


def provider_label(provider: str) -> str:
    return PROVIDER_LABELS.get(provider, provider)


class GatewayError(Exception):
    """The request can't be answered. `reason` is sent to the app and saved on the request."""

    def __init__(
        self,
        type_: str,
        reason: str,
        http_status: int,
        *,
        hint: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(reason)
        self.type = type_
        self.reason = clean_text(reason)
        self.http_status = http_status
        self.hint = hint
        self.headers = headers

    def to_body(self, request_code: str | None = None) -> dict:
        error: dict[str, str] = {"type": self.type, "message": self.reason}
        if request_code is not None:
            error["request_id"] = request_code
        if self.hint is not None:
            error["hint"] = self.hint
        return {"error": error}

    def to_response(self, request_code: str | None = None) -> JSONResponse:
        return JSONResponse(status_code=self.http_status, content=self.to_body(request_code), headers=self.headers)


def invalid_key() -> GatewayError:
    return GatewayError("invalid_key", "invalid key", 401)


def key_cancelled() -> GatewayError:
    return GatewayError("key_cancelled", "key cancelled", 401)


def app_deleted() -> GatewayError:
    return GatewayError("app_deleted", "app deleted", 401)


def too_many_requests(which: Literal["requests", "tokens"], seconds: int) -> GatewayError:
    """The app is at one of its limits for a minute, and may try again in `seconds`."""
    wait = "1 second" if seconds == 1 else f"{seconds} seconds"
    return GatewayError(
        "too_many_requests",
        f"too many requests: {which} per minute",
        429,
        hint=f"Try again in {wait}.",
        headers={"Retry-After": str(seconds)},
    )


def too_many_at_once() -> GatewayError:
    return GatewayError("too_many_at_once", "too many at once, try again", 429)


def too_many_wrong_keys() -> GatewayError:
    return GatewayError("too_many_wrong_keys", "too many wrong keys, try again later", 429)


def database_down() -> GatewayError:
    return GatewayError("database_down", "the gateway's database is down, try again", 503)


def both_providers_down() -> GatewayError:
    return GatewayError("providers_down", "both providers are down", 503)


def bad_request(detail: str) -> GatewayError:
    return GatewayError("bad_request", f"bad request: {detail}", 400)


def provider_failed() -> GatewayError:
    # Which provider failed and how is on the attempt, not in the reason: the app can't do anything with it.
    return GatewayError("provider_failed", "provider failed", 502)


def internal_error() -> GatewayError:
    return GatewayError("internal_error", "something went wrong in the gateway", 500)


def cut_off(why: str) -> GatewayError:
    # Only a gateway that's being stopped tells it: after a hang-up nobody listens.
    return GatewayError("cut_off", why, 503)


def over_budget(provider: str, other_providers: list[str]) -> GatewayError:
    hint = None
    if other_providers:
        names = " or ".join(provider_label(name) for name in other_providers)
        hint = f"You can choose another provider: {names}."
    return GatewayError("over_budget", f"over budget for {provider_label(provider)}", 402, hint=hint)


def no_budget(provider: str) -> GatewayError:
    return GatewayError("no_budget", f"no budget for {provider_label(provider)}", 402)


# The reasons that say an app is blocked, as they're saved on its request. Built from the errors themselves, so that
# they can't differ from what an app gets.
LIMIT_REASONS = tuple(
    error.reason
    for error in (too_many_requests("requests", 1), too_many_requests("tokens", 1), too_many_at_once())
)


def budget_reasons(provider: str) -> tuple[str, ...]:
    """Why an app's budget at this provider refuses a request."""
    return over_budget(provider, []).reason, no_budget(provider).reason
