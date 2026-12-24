"""Task 20: Crash recovery on startup (US-06c)."""
import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import make_url, text

from app.services.providers.base import Provider, ProviderChunk
from tests.conftest import TEST_DATABASE_URL
from tests.helpers import make_settings, running_gateway, send


async def _insert_started_request(
    engine, *, request_code: str, reserved_amount: Decimal, sent_at: datetime
) -> None:
    async with engine.begin() as conn:
        key_id = await conn.scalar(text("SELECT id FROM gateway_keys LIMIT 1"))
        month_id = await conn.scalar(text("SELECT id FROM budget_months LIMIT 1"))
        await conn.execute(
            text("UPDATE budget_months SET reserved_amount = reserved_amount + :r WHERE id = :m"),
            {"r": reserved_amount, "m": month_id},
        )
        await conn.execute(
            text(
                "INSERT INTO requests (request_code, gateway_key_id, status, prompt, reserved_amount, budget_month_id,"
                " created_at) VALUES (:id, :k, 'started', '{\"messages\":[]}', :r, :m, :s)"
            ),
            {"id": request_code, "k": key_id, "r": reserved_amount, "m": month_id, "s": sent_at},
        )
        await conn.execute(
            text(
                "INSERT INTO request_attempts (request_id, ai_provider_id, model_name, input_price_per_million,"
                " output_price_per_million, created_at) SELECT r.id, p.id, 'northwind-1', 0.10, 0.40, :s"
                " FROM requests r, ai_providers p WHERE request_code = :id AND name = 'northwind'"
            ),
            {"id": request_code, "s": sent_at},
        )


async def test_startup_fails_started_requests_and_releases_money(engine, app_key):
    old_time = datetime.now(UTC) - timedelta(minutes=5)
    await _insert_started_request(
        engine, request_code="survey-chat_20261222_100000_aaaa", reserved_amount=Decimal("0.05"), sent_at=old_time
    )
    await _insert_started_request(
        engine, request_code="survey-chat_20261222_100000_aaab", reserved_amount=Decimal("0.03"), sent_at=old_time
    )

    async with running_gateway():
        pass

    async with engine.connect() as conn:
        reqs = (await conn.execute(text("SELECT status, status_reason FROM requests ORDER BY request_code"))).all()
        attempts = (
            await conn.execute(
                text(
                    "SELECT is_failed, error_message, ended_at, input_tokens, output_tokens, real_cost"
                    " FROM request_attempts ORDER BY id"
                )
            )
        ).all()
        spent, reserved = (await conn.execute(text("SELECT spent_amount, reserved_amount FROM budget_months"))).one()

    assert reqs == [("failed", "gateway crashed"), ("failed", "gateway crashed")]
    assert len(attempts) == 2
    for attempt in attempts:
        assert attempt.is_failed is True
        assert attempt.error_message == "gateway crashed"
        assert attempt.ended_at is not None
        assert (attempt.input_tokens, attempt.output_tokens, attempt.real_cost) == (None, None, None)
    assert (spent, reserved) == (0, 0)


async def test_running_recovery_twice_changes_nothing(engine, app_key):
    old_time = datetime.now(UTC) - timedelta(minutes=5)
    await _insert_started_request(
        engine, request_code="survey-chat_20261222_100001_bbbb", reserved_amount=Decimal("0.05"), sent_at=old_time
    )

    async with running_gateway():
        pass
    async with engine.connect() as conn:
        first_ended_at = await conn.scalar(text("SELECT ended_at FROM request_attempts"))

    # A second restart must leave the already-recovered row and reserved=0 untouched.
    async with running_gateway():
        pass
    async with engine.connect() as conn:
        second_ended_at = await conn.scalar(text("SELECT ended_at FROM request_attempts"))
        spent, reserved = (await conn.execute(text("SELECT spent_amount, reserved_amount FROM budget_months"))).one()

    assert second_ended_at == first_ended_at
    assert (spent, reserved) == (0, 0)


async def _start_database_door(port: int = 0) -> asyncio.Server:
    """A port forwarding to PostgreSQL; closed, the database looks down."""
    database = make_url(TEST_DATABASE_URL)

    async def copy(reader, writer):
        while block := await reader.read(65536):
            writer.write(block)
        writer.close()

    async def connect(reader, writer):
        to_database = await asyncio.open_connection(database.host, database.port)
        await asyncio.gather(copy(reader, to_database[1]), copy(to_database[0], writer))

    return await asyncio.start_server(connect, "127.0.0.1", port)


async def test_database_down_at_start_recovers_old_and_leaves_current_run_alone(engine, app_key, monkeypatch):
    monkeypatch.setattr("app.services.ai_providers.RETRY_SECONDS", 0.05)
    monkeypatch.setattr("app.services.crash_recovery.RETRY_SECONDS", 0.05)

    # One crashed request from before this gateway starts.
    old_time = datetime.now(UTC) - timedelta(minutes=10)
    await _insert_started_request(
        engine, request_code="survey-chat_20261222_090000_old1", reserved_amount=Decimal("0.05"), sent_at=old_time
    )

    door = await _start_database_door()
    port = door.sockets[0].getsockname()[1]
    door.close()
    url = make_url(TEST_DATABASE_URL).set(host="127.0.0.1", port=port).render_as_string(hide_password=False)

    holding_started = asyncio.Event()
    release_holding = asyncio.Event()

    class HoldCurrent(Provider):
        async def stream_chat(self, model, messages, max_tokens=500):
            holding_started.set()
            await release_holding.wait()
            yield ProviderChunk(text="alive", tokens_in=4, tokens_out=2)

    async with running_gateway(make_settings(database_url=url), providers={"northwind": HoldCurrent()}) as client:
        assert (await client.get("/health")).json()["database"] == "down"

        # Bring the database back AND immediately send a live request in this run.
        door = await _start_database_door(port)
        live_task = asyncio.create_task(send(client, app_key, "Hi"))
        await asyncio.wait_for(holding_started.wait(), timeout=5)

        # Wait for deferred crash recovery to recover the old request while the live one is still running.
        async with asyncio.timeout(5):
            async with engine.connect() as conn:
                while (
                    await conn.scalar(
                        text("SELECT status FROM requests WHERE request_code = 'survey-chat_20261222_090000_old1'")
                    )
                    == "started"
                ):
                    await asyncio.sleep(0.05)

        # The old request is failed; the live request from this run is still 'started' and holds its reserve.
        async with engine.connect() as conn:
            old_row = (
                await conn.execute(
                    text(
                        "SELECT status, status_reason FROM requests"
                        " WHERE request_code = 'survey-chat_20261222_090000_old1'"
                    )
                )
            ).one()
            live_rows = (
                await conn.execute(text("SELECT status, reserved_amount FROM requests WHERE status = 'started'"))
            ).all()
            month_reserved = await conn.scalar(text("SELECT reserved_amount FROM budget_months"))

        assert old_row == ("failed", "gateway crashed")
        assert len(live_rows) == 1
        assert month_reserved == live_rows[0].reserved_amount

        release_holding.set()
        live_response = await live_task
        assert live_response.status_code == 200
    door.close()

    async with engine.connect() as conn:
        assert await conn.scalar(text("SELECT reserved_amount FROM budget_months")) == 0
