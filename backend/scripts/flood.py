"""Flood (task 104): 50 requests at once as Report builder, to see its limits refuse them while other apps go on.

They go to Northwind AI, the made-up provider, so nothing costs real money. It needs a running gateway, and Report
builder's key in Survey chat's .env (scripts/demo_data.py puts it there). The key is never printed.

Run from backend/:  uv run python -m scripts.flood
"""
import asyncio
from collections import Counter
from pathlib import Path
import sys

from dotenv import dotenv_values
import httpx

from scripts.demo_data import DEMO_APPS, SURVEY_ENV

REQUESTS = 50
MODEL = "northwind-1"
KEY_NAME = DEMO_APPS["Report builder"]["key_name"]
DEFAULT_GATEWAY_URL = "http://127.0.0.1:8000"
TIMEOUT_SECONDS = 75.0  # longer than the gateway gives a reply, so its own error wins


class FloodError(Exception):
    """The flood can't be sent."""


async def _send_one(client: httpx.AsyncClient, key: str) -> tuple[str, str]:
    """One request. Gives ("Answered" | "Refused" | "Failed", why)."""
    body = {"model": MODEL, "messages": [{"role": "user", "content": "Summarise this week's report."}]}
    try:
        answer = await client.post("/v1/chat/completions", json=body, headers={"Authorization": f"Bearer {key}"})
    except httpx.HTTPError as exc:
        return "Failed", f"no answer from the gateway ({type(exc).__name__})"
    if answer.status_code == 200:
        return "Answered", ""
    try:
        why = answer.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        why = f"status {answer.status_code}"
    return "Refused" if answer.status_code < 500 else "Failed", why


async def flood(client: httpx.AsyncClient, key: str) -> list[str]:
    """Send them all at once. Gives the lines to print: how many ended each way, and why."""
    ends = Counter(await asyncio.gather(*(_send_one(client, key) for _ in range(REQUESTS))))
    lines = [f"Sent {REQUESTS} requests at once as Report builder."]
    for end in ("Answered", "Refused", "Failed"):
        reasons = [(why, count) for (ended, why), count in ends.most_common() if ended == end]
        if end == "Failed" and not reasons:
            continue
        lines.append(f"{end}: {sum(count for _, count in reasons)}")
        lines += [f"  {count} x {why}" for why, count in reasons if why]
    return lines


async def run(env_path: Path, transport: httpx.AsyncBaseTransport | None = None) -> list[str]:
    """Flood the gateway named in this .env with the key in it."""
    saved = dotenv_values(env_path) if env_path.exists() else {}
    key = saved.get(KEY_NAME)
    if not key:
        raise FloodError(
            f"No {KEY_NAME} in {env_path}. Run `uv run python -m scripts.demo_data` first. If Report builder already "
            f"has a key, show it in the dashboard and paste it as {KEY_NAME} in that file."
        )
    url = saved.get("GATEWAY_URL") or DEFAULT_GATEWAY_URL
    # trust_env=False: a proxy set on this computer must not get the requests and their key.
    async with httpx.AsyncClient(
        base_url=url, timeout=TIMEOUT_SECONDS, transport=transport, trust_env=False
    ) as client:
        try:
            await client.get("/health")
        except httpx.HTTPError:
            raise FloodError(f"The gateway isn't running at {url}. Start it, then run this again.") from None
        return await flood(client, key)


async def main() -> int:
    try:
        lines = await run(SURVEY_ENV)
    except FloodError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
