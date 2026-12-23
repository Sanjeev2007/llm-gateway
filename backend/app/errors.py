"""Every error an app can get has one shape: the reason and the request ID (US-NF2)."""
from fastapi.responses import JSONResponse

from app.text import clean_text

COMPANY_LABELS = {
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "northwind": "Northwind AI",
}


def company_label(company: str) -> str:
    return COMPANY_LABELS.get(company, company)


class GatewayError(Exception):
    """The request can't be answered. `reason` is sent to the app and saved on the request."""

    def __init__(self, type_: str, reason: str, http_status: int, *, hint: str | None = None) -> None:
        super().__init__(reason)
        self.type = type_
        self.reason = clean_text(reason)
        self.http_status = http_status
        self.hint = hint

    def to_response(self, request_id: str) -> JSONResponse:
        error: dict[str, str] = {"type": self.type, "message": self.reason, "request_id": request_id}
        if self.hint is not None:
            error["hint"] = self.hint
        return JSONResponse(status_code=self.http_status, content={"error": error})


def invalid_key() -> GatewayError:
    return GatewayError("invalid_key", "invalid key", 401)


def key_cancelled() -> GatewayError:
    return GatewayError("key_cancelled", "key cancelled", 401)


def app_deleted() -> GatewayError:
    return GatewayError("app_deleted", "app deleted", 401)


def both_companies_down() -> GatewayError:
    return GatewayError("companies_down", "both companies are down", 503)


def bad_request(detail: str) -> GatewayError:
    return GatewayError("bad_request", f"bad request: {detail}", 400)


def provider_failed() -> GatewayError:
    # Which company failed and how is on the part, not in the reason: the app can't do anything with it.
    return GatewayError("provider_failed", "provider failed", 502)


def over_budget(company: str, other_companies: list[str]) -> GatewayError:
    if other_companies:
        names = " or ".join(company_label(name) for name in other_companies)
        hint = f"You can choose another company: {names}."
    else:
        hint = "You can choose another company."
    return GatewayError("over_budget", f"over budget for {company_label(company)}", 402, hint=hint)


def no_budget(company: str) -> GatewayError:
    return GatewayError("no_budget", f"no budget for {company_label(company)}", 402)
