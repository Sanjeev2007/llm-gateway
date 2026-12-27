"""Flood (task 104): 50 requests at once as Report builder, counted by how they ended. A stand-in answers as the
gateway does."""
import asyncio
import json
from pathlib import Path

import httpx
import pytest

from app.core.errors import too_many_at_once, too_many_requests
from scripts.flood import FloodError, run

KEY = "gw_report-builders-key"


def env_file(tmp_path: Path, text: str) -> Path:
    path = tmp_path / ".env"
    path.write_text(text)
    return path


def answer(error):
    response = error.to_response()
    return httpx.Response(response.status_code, content=response.body)


async def test_fifty_go_out_together_with_report_builders_key_and_the_ends_are_counted(tmp_path):
    sent, all_here = [], asyncio.Event()

    async def gateway(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200)
        sent.append(request)
        number = len(sent)
        if number == 50:
            all_here.set()
        await asyncio.wait_for(all_here.wait(), 5)  # none is answered before all 50 are there
        if number <= 5:
            return httpx.Response(200, json={})
        if number <= 30:
            return answer(too_many_at_once())
        if number <= 49:
            return answer(too_many_requests("requests", 12))
        return httpx.Response(500, text="oops")

    env = env_file(tmp_path, f"GATEWAY_URL=http://gateway.test\nGATEWAY_KEY=gw_other\nREPORT_BUILDER_KEY={KEY}\n")
    lines = await run(env, httpx.MockTransport(gateway))

    assert {request.headers["authorization"] for request in sent} == {f"Bearer {KEY}"}
    assert {json.loads(request.content)["model"] for request in sent} == {"northwind-1"}
    assert str(sent[0].url) == "http://gateway.test/v1/chat/completions"
    assert lines == [
        "Sent 50 requests at once as Report builder.",
        "Answered: 5",
        "Refused: 44",
        "  25 x too many at once, try again",
        "  19 x too many requests: requests per minute",
        "Failed: 1",
        "  1 x status 500",
    ]


@pytest.mark.parametrize("text", [None, "GATEWAY_KEY=gw_other\n", "REPORT_BUILDER_KEY=\n"])
async def test_without_report_builders_key_nothing_is_sent(tmp_path, text):
    env = tmp_path / ".env" if text is None else env_file(tmp_path, text)

    with pytest.raises(FloodError, match="No REPORT_BUILDER_KEY.*scripts.demo_data.*show it in the dashboard"):
        await run(env, httpx.MockTransport(lambda request: pytest.fail("sent")))


async def test_a_gateway_that_is_not_running_is_said_so_without_the_key(tmp_path):
    def refuse(request):
        raise httpx.ConnectError("refused")

    env = env_file(tmp_path, f"REPORT_BUILDER_KEY={KEY}\n")

    with pytest.raises(FloodError, match="isn't running at http://127.0.0.1:8000") as refusal:
        await run(env, httpx.MockTransport(refuse))
    assert KEY not in str(refusal.value)
