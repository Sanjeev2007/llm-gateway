"""Every error an app can get has one shape: the reason and the request ID (US-NF2)."""
from fastapi.responses import JSONResponse

from app.text import clean_text


class GatewayError(Exception):
    """The request can't be answered. `reason` is sent to the app and saved on the request."""

    def __init__(self, type_: str, reason: str, http_status: int) -> None:
        super().__init__(reason)
        self.type = type_
        self.reason = clean_text(reason)
        self.http_status = http_status

    def to_response(self, request_id: str) -> JSONResponse:
        return JSONResponse(
            status_code=self.http_status,
            content={"error": {"type": self.type, "message": self.reason, "request_id": request_id}},
        )


def invalid_key() -> GatewayError:
    return GatewayError("invalid_key", "invalid key", 401)


def key_cancelled() -> GatewayError:
    return GatewayError("key_cancelled", "key cancelled", 401)


def bad_request(detail: str) -> GatewayError:
    return GatewayError("bad_request", f"bad request: {detail}", 400)


def provider_failed() -> GatewayError:
    # Which company failed and how is on the part, not in the reason: the app can't do anything with it.
    return GatewayError("provider_failed", "provider failed", 502)


def not_implemented(company: str) -> GatewayError:
    return GatewayError("not_implemented", f"provider '{company}' is not implemented yet", 501)
