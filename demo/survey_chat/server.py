"""Survey chat's small server: serves the page and forwards the survey to the gateway."""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sys

from dotenv import dotenv_values
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
import httpx
from starlette.background import BackgroundTask
import uvicorn

HERE = Path(__file__).resolve().parent
DEFAULT_ENV_PATH = HERE / ".env"
INDEX_HTML = (HERE / "index.html").read_text(encoding="utf-8")

PORT = 8101
MAX_ANSWERS = 4
MAX_ANSWER_LENGTH = 2000
# Without a new piece of the reply. Longer than the gateway can be silent, so that its own error comes first: it gives
# each of its 3 tries 10 seconds for the first words, and ends a reply that stops for 10 seconds.
GATEWAY_TIMEOUT_SECONDS = 75.0
REQUIRED_SETTINGS = ("GATEWAY_URL", "GATEWAY_KEY", "MODEL")

UNAVAILABLE_MESSAGE = "AI is unavailable, try again"
BROKE_OFF_MESSAGE = "The question broke off, try again"
START_MESSAGE = "Start the survey."
SYSTEM_PROMPT = (
    "You run a short survey with a doctor for Veridian Insights, a pharma research company. "
    "Ask one short, clear question that follows from the last answer. Reply with the question only. "
    "Don't give medical advice, and don't ask for patients' names or details."
)


class SettingsError(Exception):
    """Raised when a required setting is missing or empty."""


class BadRequestError(Exception):
    """Raised when the browser sends an invalid survey payload."""


@dataclass(frozen=True)
class Settings:
    gateway_url: str
    gateway_key: str
    model: str


@dataclass(frozen=True)
class SurveyTurn:
    question: str
    answer: str


def load_settings(env_file: Path | None = DEFAULT_ENV_PATH) -> Settings:
    file_values = dotenv_values(env_file) if env_file and env_file.exists() else {}
    values: dict[str, str] = {}
    missing: list[str] = []
    for name in REQUIRED_SETTINGS:
        raw = os.environ[name] if name in os.environ else (file_values.get(name) or "")
        cleaned = raw.strip()
        if not cleaned:
            missing.append(name)
        else:
            values[name] = cleaned

    if missing:
        raise SettingsError(f"Missing required setting(s): {', '.join(missing)}")

    return Settings(
        gateway_url=values["GATEWAY_URL"].rstrip("/"),
        gateway_key=values["GATEWAY_KEY"],
        model=values["MODEL"],
    )


def _text_in(value: object) -> str | None:
    """The text without the spaces around it. None if it isn't text, or nothing but spaces."""
    return (value.strip() or None) if isinstance(value, str) else None


def parse_turns(raw_body: bytes) -> list[SurveyTurn]:
    try:
        body = json.loads(raw_body)
    except (ValueError, RecursionError):
        raise BadRequestError("request body must be valid JSON") from None
    if not isinstance(body, dict):
        raise BadRequestError("request body must be a JSON object")

    raw_turns = body.get("turns")
    if not isinstance(raw_turns, list) or len(raw_turns) == 0:
        raise BadRequestError("turns must be a non-empty list")
    if len(raw_turns) > MAX_ANSWERS:
        raise BadRequestError(f"at most {MAX_ANSWERS} answers can be sent")

    turns: list[SurveyTurn] = []
    for item in raw_turns:
        if not isinstance(item, dict):
            raise BadRequestError("each turn must be an object with question and answer")
        question = _text_in(item.get("question"))
        answer = item.get("answer")
        if question is None:
            raise BadRequestError("question must not be empty")
        if _text_in(answer) is None:
            raise BadRequestError("answer must not be empty")
        if len(answer) > MAX_ANSWER_LENGTH:
            raise BadRequestError(f"answer must be at most {MAX_ANSWER_LENGTH} characters")
        turns.append(SurveyTurn(question=question, answer=answer.strip()))
    return turns


def build_gateway_payload(model: str, turns: list[SurveyTurn]) -> dict[str, object]:
    # Starting with a user message ensures Anthropic accepts the conversation when OpenAI is down.
    messages: list[dict[str, str]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": START_MESSAGE},
    ]
    for turn in turns:
        messages.append({"role": "assistant", "content": turn.question})
        messages.append({"role": "user", "content": turn.answer})
    return {"model": model, "messages": messages}


def _scrub_key(text: str, gateway_key: str) -> str:
    return text.replace(gateway_key, "[redacted]") if gateway_key else text


def _unavailable_response(
    status_code: int,
    gateway_key: str,
    reason: str | None = None,
    request_id: str | None = None,
) -> JSONResponse:
    error: dict[str, str] = {"message": UNAVAILABLE_MESSAGE}
    if reason:
        error["reason"] = _scrub_key(reason, gateway_key)
    if request_id:
        error["request_id"] = _scrub_key(request_id, gateway_key)
    return JSONResponse(status_code=status_code, content={"error": error})


def _parse_gateway_error(response: httpx.Response) -> tuple[str | None, str | None]:
    try:
        payload = response.json()
    except ValueError:
        content_type = response.headers.get("content-type", "")
        text = response.text.strip()
        if content_type.lower().startswith("text/plain") and 0 < len(text) <= 120:
            return (text, None)
        return (None, None)

    if not isinstance(payload, dict):
        return (None, None)

    err = payload.get("error")
    if isinstance(err, dict):
        return (_text_in(err.get("message")), _text_in(err.get("request_id")))
    return (_text_in(payload.get("detail")), None)


async def _question_lines(response: httpx.Response, gateway_key: str) -> AsyncIterator[str]:
    """The gateway's pieces as lines for the page: {"words"} for each, then {"done"} or {"error"}."""

    def line(**content: object) -> str:
        return _scrub_key(json.dumps(content), gateway_key) + "\n"

    has_words, reason, request_id = False, None, None
    try:
        async for event in response.aiter_lines():
            data = event.removeprefix("data: ")
            if data == "[DONE]" and has_words:
                yield line(done=True)
                return
            if not data.startswith("{"):
                continue
            piece = json.loads(data)
            if error := piece.get("error"):
                reason, request_id = _text_in(error.get("message")), _text_in(error.get("request_id"))
                break
            for choice in piece["choices"]:
                if words := choice["delta"].get("content"):
                    has_words = has_words or not words.isspace()
                    yield line(words=words)
    except (httpx.HTTPError, ValueError, KeyError):
        pass  # the page is told below, as after an end without [DONE]
    message = BROKE_OFF_MESSAGE if has_words else UNAVAILABLE_MESSAGE
    yield line(error={"message": message, "reason": reason, "request_id": request_id})


def create_app(
    settings: Settings | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    loaded_settings = settings if settings is not None else load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with httpx.AsyncClient(timeout=GATEWAY_TIMEOUT_SECONDS, transport=transport) as client:
            app.state.gateway_client = client
            yield

    app = FastAPI(title="Doctor survey — Veridian Insights", lifespan=lifespan)
    app.state.settings = loaded_settings

    @app.get("/", response_class=HTMLResponse)
    async def survey_page() -> HTMLResponse:
        return HTMLResponse(INDEX_HTML)

    @app.post("/next-question")
    async def next_question(request: Request) -> Response:
        try:
            turns = parse_turns(await request.body())
        except BadRequestError as exc:
            return JSONResponse(status_code=400, content={"error": {"message": str(exc)}})

        cfg: Settings = app.state.settings
        client: httpx.AsyncClient = app.state.gateway_client
        try:
            asked = client.build_request(
                "POST",
                f"{cfg.gateway_url}/v1/chat/completions",
                headers={"Authorization": f"Bearer {cfg.gateway_key}"},
                json=build_gateway_payload(cfg.model, turns) | {"stream": True},
            )
            response = await client.send(asked, stream=True)
            if response.status_code != 200:
                await response.aread()
        except httpx.HTTPError:
            return _unavailable_response(503, cfg.gateway_key)

        if response.status_code != 200:
            reason, request_id = _parse_gateway_error(response)
            return _unavailable_response(502, cfg.gateway_key, reason=reason, request_id=request_id)

        # Closed at the end, also when the page is closed halfway: that's how the gateway notices.
        return StreamingResponse(
            _question_lines(response, cfg.gateway_key),
            media_type="application/x-ndjson",
            background=BackgroundTask(response.aclose),
        )

    return app


def main() -> None:
    try:
        settings = load_settings()
    except SettingsError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    app = create_app(settings)
    uvicorn.run(app, host="127.0.0.1", port=PORT, timeout_graceful_shutdown=5)


if __name__ == "__main__":
    main()
