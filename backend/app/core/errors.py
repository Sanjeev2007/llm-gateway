"""Every error an app can get has one shape: the reason and the request ID (US-NF2)."""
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

    def __init__(self, type_: str, reason: str, http_status: int, *, hint: str | None = None) -> None:
        super().__init__(reason)
        self.type = type_
        self.reason = clean_text(reason)
        self.http_status = http_status
        self.hint = hint

    def to_response(self, request_code: str) -> JSONResponse:
        error: dict[str, str] = {"type": self.type, "message": self.reason, "request_id": request_code}
        if self.hint is not None:
            error["hint"] = self.hint
        return JSONResponse(status_code=self.http_status, content={"error": error})


def invalid_key() -> GatewayError:
    return GatewayError("invalid_key", "invalid key", 401)


def key_cancelled() -> GatewayError:
    return GatewayError("key_cancelled", "key cancelled", 401)


def app_deleted() -> GatewayError:
    return GatewayError("app_deleted", "app deleted", 401)


def both_providers_down() -> GatewayError:
    return GatewayError("providers_down", "both providers are down", 503)


def bad_request(detail: str) -> GatewayError:
    return GatewayError("bad_request", f"bad request: {detail}", 400)


def provider_failed() -> GatewayError:
    # Which provider failed and how is on the attempt, not in the reason: the app can't do anything with it.
    return GatewayError("provider_failed", "provider failed", 502)


def over_budget(provider: str, other_providers: list[str]) -> GatewayError:
    hint = None
    if other_providers:
        names = " or ".join(provider_label(name) for name in other_providers)
        hint = f"You can choose another provider: {names}."
    return GatewayError("over_budget", f"over budget for {provider_label(provider)}", 402, hint=hint)


def no_budget(provider: str) -> GatewayError:
    return GatewayError("no_budget", f"no budget for {provider_label(provider)}", 402)
