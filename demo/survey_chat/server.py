"""Survey chat's small server: serves the page and forwards the survey to the gateway."""
from contextlib import asynccontextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sys

from dotenv import dotenv_values
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
import httpx
import uvicorn

HERE = Path(__file__).resolve().parent
DEFAULT_ENV_PATH = HERE / ".env"
INDEX_HTML = (HERE / "index.html").read_text(encoding="utf-8")

PORT = 8101
MAX_ANSWERS = 4
MAX_ANSWER_LENGTH = 2000
# Slightly longer than the gateway's own 60-second ceiling in Phase 2, so the gateway's error wins first.
GATEWAY_TIMEOUT_SECONDS = 75.0
REQUIRED_SETTINGS = ("GATEWAY_URL", "GATEWAY_KEY", "MODEL")

UNAVAILABLE_MESSAGE = "AI is unavailable, try again"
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
        question = item.get("question")
        answer = item.get("answer")
        if not isinstance(question, str) or not question.strip():
            raise BadRequestError("question must not be empty")
        if not isinstance(answer, str) or not answer.strip():
            raise BadRequestError("answer must not be empty")
        if len(answer) > MAX_ANSWER_LENGTH:
            raise BadRequestError(f"answer must be at most {MAX_ANSWER_LENGTH} characters")
        turns.append(SurveyTurn(question=question.strip(), answer=answer.strip()))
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
        if content_type.startswith("text/plain") and 0 < len(text) <= 120:
            return (text, None)
        return (None, None)

    if not isinstance(payload, dict):
        return (None, None)

    err = payload.get("error")
    if isinstance(err, dict):
        raw_reason = err.get("message") or err.get("reason")
        raw_id = err.get("request_id")
        reason = raw_reason.strip() if isinstance(raw_reason, str) and raw_reason.strip() else None
        request_id = raw_id.strip() if isinstance(raw_id, str) and raw_id.strip() else None
        return (reason, request_id)

    detail = payload.get("detail")
    if isinstance(detail, str) and detail.strip():
        return (detail.strip(), None)
    return (None, None)


def _parse_gateway_question(response: httpx.Response) -> str | None:
    try:
        payload = response.json()
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return None
    message = choices[0].get("message")
    if not isinstance(message, dict):
        return None
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        return None
    return content.strip()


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
    async def next_question(request: Request) -> JSONResponse:
        try:
            turns = parse_turns(await request.body())
        except BadRequestError as exc:
            return JSONResponse(status_code=400, content={"error": {"message": str(exc)}})

        cfg: Settings = app.state.settings
        client: httpx.AsyncClient = app.state.gateway_client
        try:
            response = await client.post(
                f"{cfg.gateway_url}/v1/chat/completions",
                headers={"Authorization": f"Bearer {cfg.gateway_key}"},
                json=build_gateway_payload(cfg.model, turns),
            )
        except httpx.HTTPError:
            return _unavailable_response(503, cfg.gateway_key)

        if response.status_code != 200:
            reason, request_id = _parse_gateway_error(response)
            return _unavailable_response(502, cfg.gateway_key, reason=reason, request_id=request_id)

        question = _parse_gateway_question(response)
        if question is None:
            return _unavailable_response(502, cfg.gateway_key)
        return JSONResponse({"question": _scrub_key(question, cfg.gateway_key)})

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
