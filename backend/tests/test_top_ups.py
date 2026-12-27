"""Tasks 22-24: Monthly top-ups with carry-over, stopping after 3 unused months, and restarting."""
import asyncio
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select, text

from app.core.clock import Clock
from app.core.db import create_session_factory
from app.core.request_ids import make_request_code
from app.core.settings import DEMO_PRICE_LIST, SettingsError, load_settings
from app.models import Budget
from app.services.budgets import max_request_cost, month_left
from app.services.providers.base import Provider, ProviderChunk, ProviderError
from app.services.top_ups import bring_budget_up_to_date, bring_due_budgets_up_to_date
from tests.helpers import FakeProvider, make_settings, running_gateway, send, write_settings_file


async def _set_single_month(
    engine,
    *,
    starts_on: date,
    added: Decimal = Decimal(50),
    carried_over: Decimal = Decimal(0),
    spent: Decimal = Decimal(0),
    reserved: Decimal = Decimal(0),
    monthly_amount: Decimal = Decimal(50),
) -> int:
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE budgets SET monthly_amount = :m"), {"m": monthly_amount})
        month_id = await conn.scalar(
            text(
                "UPDATE budget_months SET month_starts_on = :d, added_amount = :a, carried_over_amount = :c,"
                " spent_amount = :s, reserved_amount = :r RETURNING id"
            ),
            {"d": starts_on, "a": added, "c": carried_over, "s": spent, "r": reserved},
        )
    return month_id


async def _all_months(engine):
    async with engine.connect() as conn:
        return (
            await conn.execute(
                text(
                    "SELECT id, month_starts_on, carried_over_amount, added_amount, spent_amount, reserved_amount,"
                    " created_at FROM budget_months ORDER BY month_starts_on ASC, id ASC"
                )
            )
        ).all()


# --- Task 22: test_today setting and Clock ---


def test_settings_test_today_omitted_string_yaml_date_and_invalid(tmp_path: Path):
    default_loaded = load_settings(write_settings_file(tmp_path))
    assert default_loaded.test_today is None

    string_loaded = load_settings(write_settings_file(tmp_path, test_today="2027-01-15"))
    assert string_loaded.test_today == date(2027, 1, 15)

    yaml_date_loaded = load_settings(write_settings_file(tmp_path, test_today=date(2027, 2, 28)))
    assert yaml_date_loaded.test_today == date(2027, 2, 28)

    for bad_value in ("2027-02-30", "20270115", "not-a-date", 123, True):
        with pytest.raises(SettingsError, match="test_today"):
            load_settings(write_settings_file(tmp_path, test_today=bad_value))


def test_clock_uses_test_today_when_set():
    clock = Clock(today=date(2027, 1, 15))
    now = clock.now()
    assert clock.today() == date(2027, 1, 15)
    assert now.date() == date(2027, 1, 15)
    assert now.tzinfo is not None
    # Local-aware test_today must stamp the same date on request IDs regardless of laptop timezone.
    assert make_request_code("Survey chat", now).startswith("survey-chat_20270115_")


# --- Task 22: Monthly top-up with carry-over ---


async def test_monthly_top_up_carries_over_unspent_and_keeps_old_month(engine, app_key):
    # $50 added, $30 spent -> $20 left at end of month; $50 monthly -> $20 carried over + $50 added = $70.
    await _set_single_month(
        engine,
        starts_on=date(2026, 12, 15),
        added=Decimal(50),
        spent=Decimal(30),
        monthly_amount=Decimal(50),
    )

    async with running_gateway(make_settings(test_today=date(2027, 1, 15))):
        pass

    months = await _all_months(engine)
    assert len(months) == 2

    dec_month, jan_month = months
    assert (dec_month.month_starts_on, jan_month.month_starts_on) == (date(2026, 12, 15), date(2027, 1, 15))
    assert (dec_month.carried_over_amount, dec_month.added_amount, dec_month.spent_amount) == (0, 50, 30)
    assert (jan_month.carried_over_amount, jan_month.added_amount, jan_month.spent_amount) == (20, 50, 0)
    assert jan_month.reserved_amount == 0
    assert jan_month.created_at == datetime(2027, 1, 15).astimezone()  # when its first day began here
    assert month_left(jan_month) == Decimal(70)


async def test_budget_set_on_15_dec_tops_up_on_15_jan_not_1_jan(engine, app_key):
    await _set_single_month(engine, starts_on=date(2026, 12, 15), added=Decimal(50), monthly_amount=Decimal(50))

    # On 1 Jan (and 14 Jan), no top-up yet.
    for before_due in (date(2027, 1, 1), date(2027, 1, 14)):
        async with running_gateway(make_settings(test_today=before_due)):
            pass
        assert len(await _all_months(engine)) == 1

    # On 15 Jan, the new month starts on 15 Jan.
    async with running_gateway(make_settings(test_today=date(2027, 1, 15))):
        pass
    months = await _all_months(engine)
    assert [m.month_starts_on for m in months] == [date(2026, 12, 15), date(2027, 1, 15)]


async def test_top_up_on_the_31st_clamps_short_months_and_returns_to_31st(engine, app_key):
    await _set_single_month(engine, starts_on=date(2026, 1, 31), added=Decimal(50), monthly_amount=Decimal(50))

    # Advance one month at a time, using the budget so later tasks' 3-month rule doesn't stop it.
    fake = FakeProvider(ProviderChunk(text="ok", tokens_in=1, tokens_out=1))
    for check_date in (date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30), date(2026, 5, 31)):
        async with running_gateway(make_settings(test_today=check_date), providers={"northwind": fake}) as client:
            assert (await send(client, app_key, "Hi")).status_code == 200

    months = await _all_months(engine)
    assert [m.month_starts_on for m in months] == [
        date(2026, 1, 31),
        date(2026, 2, 28),
        date(2026, 3, 31),
        date(2026, 4, 30),
        date(2026, 5, 31),
    ]


async def test_top_up_on_the_31st_uses_feb_29_in_leap_year(engine, app_key):
    await _set_single_month(engine, starts_on=date(2024, 1, 31), added=Decimal(50), monthly_amount=Decimal(50))

    async with running_gateway(make_settings(test_today=date(2024, 3, 31))):
        pass

    months = await _all_months(engine)
    assert [m.month_starts_on for m in months] == [date(2024, 1, 31), date(2024, 2, 29), date(2024, 3, 31)]


async def test_two_missed_months_are_both_added_with_carry_over(engine, app_key):
    await _set_single_month(
        engine,
        starts_on=date(2026, 1, 10),
        added=Decimal(50),
        spent=Decimal(15),
        monthly_amount=Decimal(20),
    )

    # Gateway comes back after two top-up dates (10 Feb and 10 Mar) with monthly_amount changed to $20.
    async with running_gateway(make_settings(test_today=date(2026, 3, 12))):
        pass

    months = await _all_months(engine)
    assert [(m.month_starts_on, m.carried_over_amount, m.added_amount) for m in months] == [
        (date(2026, 1, 10), Decimal(0), Decimal(50)),
        (date(2026, 2, 10), Decimal(35), Decimal(20)),
        (date(2026, 3, 10), Decimal(55), Decimal(20)),
    ]


async def test_the_start_of_the_gateway_leaves_budgets_alone_that_are_not_due(engine, app_key, capsys):
    """Going through 3,000 of them one by one took 2 seconds at every start, on a busy computer 40."""
    async with engine.begin() as conn:
        await conn.execute(text("SELECT 1 FROM budgets FOR UPDATE"))  # whoever wants to change one has to wait
        async with running_gateway():
            pass
    assert "could not run" not in capsys.readouterr().err


async def test_deleted_app_and_zero_monthly_budget_get_no_top_up(engine, app_key):
    await _set_single_month(engine, starts_on=date(2026, 1, 1), added=Decimal(50), monthly_amount=Decimal(50))
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE apps SET is_deleted = true"))

    async with running_gateway(make_settings(test_today=date(2026, 2, 5))):
        pass
    assert len(await _all_months(engine)) == 1

    # Restore app but set monthly_amount to $0: still no top-up.
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE apps SET is_deleted = false"))
        await conn.execute(text("UPDATE budgets SET monthly_amount = 0"))

    async with running_gateway(make_settings(test_today=date(2026, 2, 5))):
        pass
    assert len(await _all_months(engine)) == 1


async def test_waiting_request_across_top_up_succeeds_old_month_pays_and_unused_moves_to_new(engine, app_key):
    # Demo prices make tokens cost visible dollars: Northwind demo is $50/1M in, $200/1M out.
    settings = make_settings(price_list=DEMO_PRICE_LIST, test_today=date(2027, 1, 14))
    reserved_expected = max_request_cost(
        settings.models["northwind-1"], [{"role": "user", "content": "Hi"}], 500, DEMO_PRICE_LIST
    )
    # Start Jan 14 with $20 left ($50 added, $30 spent) and $50 monthly.
    await _set_single_month(
        engine,
        starts_on=date(2026, 12, 15),
        added=Decimal(50),
        spent=Decimal(30),
        monthly_amount=Decimal(50),
    )

    first_waiting = asyncio.Event()
    release_first = asyncio.Event()

    class HoldFirst(Provider):
        def __init__(self) -> None:
            self.calls = 0

        async def stream_chat(self, model, messages, max_tokens=500):
            self.calls += 1
            if self.calls == 1:
                first_waiting.set()
                await release_first.wait()
                # Charge 100 in + 100 out = $0.005 + $0.02 = $0.025 (below the ~$0.1037 demo reserve).
                yield ProviderChunk(text="first", tokens_in=100, tokens_out=100)
            else:
                yield ProviderChunk(text="second", tokens_in=20, tokens_out=10)

    provider = HoldFirst()
    async with running_gateway(settings, providers={"northwind": provider}) as client:
        first_task = asyncio.create_task(send(client, app_key, "Hi"))
        await asyncio.wait_for(first_waiting.wait(), timeout=5)

        # Clock crosses the top-up date (15 Jan) while the first request is still waiting.
        client.app.state.clock = Clock(today=date(2027, 1, 15))
        second_resp = await send(client, app_key, "Hi")
        assert second_resp.status_code == 200

        # Before first finishes: only free money ($20 - reserved) carried over to Jan 15.
        months_mid = await _all_months(engine)
        assert len(months_mid) == 2
        assert months_mid[0].reserved_amount == reserved_expected
        assert months_mid[1].carried_over_amount == Decimal(20) - reserved_expected
        assert months_mid[1].added_amount == Decimal(50)

        # Now the first request completes and settles on the old month.
        release_first.set()
        first_resp = await first_task
        assert first_resp.status_code == 200

    first_cost = Decimal("0.025")
    second_cost = Decimal("0.003")
    dec_month, jan_month = await _all_months(engine)

    # Old month paid the first request and released all reserved money.
    assert dec_month.spent_amount == Decimal(30) + first_cost
    assert dec_month.reserved_amount == Decimal(0)
    # New month received the unused reserve: carried_over is now exact final left of Dec ($20 - first_cost).
    assert jan_month.carried_over_amount == Decimal(20) - first_cost
    assert jan_month.added_amount == Decimal(50)
    assert jan_month.spent_amount == second_cost
    assert jan_month.reserved_amount == Decimal(0)
    # Total conservation check: $50 + $50 - ($30 + first_cost + second_cost) == month_left(jan_month).
    assert month_left(jan_month) == Decimal(100) - (Decimal(30) + first_cost + second_cost)


async def test_waiting_request_across_top_up_fails_and_moves_all_reserved_to_new_month(engine, app_key):
    settings = make_settings(price_list=DEMO_PRICE_LIST, test_today=date(2027, 1, 14))
    reserved_expected = max_request_cost(
        settings.models["northwind-1"], [{"role": "user", "content": "Hi"}], 500, DEMO_PRICE_LIST
    )
    await _set_single_month(
        engine,
        starts_on=date(2026, 12, 15),
        added=Decimal(50),
        spent=Decimal(30),
        monthly_amount=Decimal(50),
    )

    first_waiting = asyncio.Event()
    release_first = asyncio.Event()

    class FailFirstThenSucceed(Provider):
        def __init__(self) -> None:
            self.calls = 0

        async def stream_chat(self, model, messages, max_tokens=500):
            self.calls += 1
            if self.calls == 1:
                first_waiting.set()
                await release_first.wait()
                raise ProviderError("upstream 400", "written_wrong")  # not tried again
            yield ProviderChunk(text="ok", tokens_in=20, tokens_out=10)

    async with running_gateway(settings, providers={"northwind": FailFirstThenSucceed()}) as client:
        first_task = asyncio.create_task(send(client, app_key, "Hi"))
        await asyncio.wait_for(first_waiting.wait(), timeout=5)

        client.app.state.clock = Clock(today=date(2027, 1, 15))
        assert (await send(client, app_key, "Hi")).status_code == 200

        months_mid = await _all_months(engine)
        assert months_mid[1].carried_over_amount == Decimal(20) - reserved_expected

        release_first.set()
        assert (await first_task).status_code == 400

    dec_month, jan_month = await _all_months(engine)
    assert dec_month.spent_amount == Decimal(30)
    assert dec_month.reserved_amount == Decimal(0)
    assert jan_month.carried_over_amount == Decimal(20)
    assert jan_month.added_amount == Decimal(50)
    assert jan_month.reserved_amount == Decimal(0)


async def test_waiting_request_cannot_be_double_spent_by_new_month_before_it_settles(engine, app_key):
    # Give old month just enough for ONE request ($one_reserve), monthly_amount ($0.005) above the tiny real cost
    # ($0.0025) so retry passes after settle, yet far below $one_reserve so a second request cannot double-spend.
    settings = make_settings(price_list=DEMO_PRICE_LIST, test_today=date(2027, 1, 14))
    one_reserve = max_request_cost(
        settings.models["northwind-1"], [{"role": "user", "content": "Hi"}], 500, DEMO_PRICE_LIST
    )
    await _set_single_month(
        engine,
        starts_on=date(2026, 12, 15),
        added=one_reserve,
        monthly_amount=Decimal("0.005"),
    )

    first_waiting = asyncio.Event()
    release_first = asyncio.Event()

    class HoldFirst(Provider):
        def __init__(self) -> None:
            self.calls = 0

        async def stream_chat(self, model, messages, max_tokens=500):
            self.calls += 1
            if self.calls == 1:
                first_waiting.set()
                await release_first.wait()
            yield ProviderChunk(text="ok", tokens_in=10, tokens_out=10)

    async with running_gateway(settings, providers={"northwind": HoldFirst()}) as client:
        first_task = asyncio.create_task(send(client, app_key, "Hi"))
        await asyncio.wait_for(first_waiting.wait(), timeout=5)

        # Cross top-up date: commit Jan 15 top-up while first is waiting.
        # Free money in Dec is $0, so Jan only gets $0 + $0.005 — second request MUST be refused.
        client.app.state.clock = Clock(today=date(2027, 1, 15))
        await bring_due_budgets_up_to_date(client.app.state.session_factory, date(2027, 1, 15))
        months_mid = await _all_months(engine)
        assert len(months_mid) == 2
        assert months_mid[1].carried_over_amount == Decimal(0)

        refused = await send(client, app_key, "Hi")
        assert refused.status_code == 402
        assert refused.json()["error"]["type"] == "over_budget"

        # Once first settles ($0.0025 real cost), its unused reserve moves to Jan and a retry passes!
        release_first.set()
        assert (await first_task).status_code == 200
        assert (await send(client, app_key, "Hi")).status_code == 200


# --- Task 23: Unused for 3 months: the top-up stops ---


async def test_never_used_budget_stops_top_ups_after_3_months(engine, app_key):
    await _set_single_month(engine, starts_on=date(2026, 1, 1), added=Decimal(50), monthly_amount=Decimal(50))

    # Jump 5 months ahead: Feb 1 (1 mo) and Mar 1 (2 mo) are added; Apr 1 (3 mo unused) stops top-ups.
    async with running_gateway(make_settings(test_today=date(2026, 6, 15))):
        pass

    months = await _all_months(engine)
    assert [m.month_starts_on for m in months] == [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)]

    # Verify derived stopped state directly from bring_budget_up_to_date.
    session_factory = create_session_factory(engine)
    async with session_factory() as session, session.begin():
        budget = await session.scalar(select(Budget).with_for_update())
        state = await bring_budget_up_to_date(session, budget, date(2026, 6, 15))
    assert state.stopped is True
    assert state.current_month.month_starts_on == date(2026, 3, 1)


async def test_used_once_then_unused_for_3_months_stops_top_ups(engine, app_key):
    await _set_single_month(engine, starts_on=date(2026, 1, 1), added=Decimal(50), monthly_amount=Decimal(50))
    fake = FakeProvider(ProviderChunk(text="ok", tokens_in=10, tokens_out=10))

    # One passed request on 15 Jan -> 3 months from 15 Jan is 15 Apr.
    async with running_gateway(make_settings(test_today=date(2026, 1, 15)), providers={"northwind": fake}) as client:
        assert (await send(client, app_key, "Hi")).status_code == 200

    # On 1 Jun: Feb 1, Mar 1, Apr 1 (< 15 Apr) were added, but May 1 (>= 15 Apr) stops.
    async with running_gateway(make_settings(test_today=date(2026, 6, 1))):
        pass

    months = await _all_months(engine)
    assert [m.month_starts_on for m in months] == [
        date(2026, 1, 1),
        date(2026, 2, 1),
        date(2026, 3, 1),
        date(2026, 4, 1),
    ]


async def test_refused_requests_do_not_count_as_used(engine, app_key):
    await _set_single_month(engine, starts_on=date(2026, 1, 1), added=Decimal(50), monthly_amount=Decimal(50))

    # A bad request on 15 Feb is refused before budget check (budget_month_id is NULL) and does not reset inactivity.
    async with running_gateway(make_settings(test_today=date(2026, 2, 15))) as client:
        bad = await send(client, app_key, "Hi", model="no-such-model")
        assert bad.status_code == 400

    async with running_gateway(make_settings(test_today=date(2026, 5, 1))):
        pass

    months = await _all_months(engine)
    assert [m.month_starts_on for m in months] == [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)]


async def test_stopped_budget_can_spend_what_is_left_without_restarting_top_ups(engine, app_key):
    await _set_single_month(engine, starts_on=date(2026, 1, 1), added=Decimal(50), monthly_amount=Decimal(50))
    fake = FakeProvider(ProviderChunk(text="ok", tokens_in=10, tokens_out=10))

    # Advance past 3 unused months (15 Apr): stopped at Mar 1 with $150 left.
    async with running_gateway(make_settings(test_today=date(2026, 4, 15)), providers={"northwind": fake}) as client:
        assert (await send(client, app_key, "Hi")).status_code == 200

    # Spending on 15 Apr used Mar 1's leftover money; jumping to 15 May must NOT un-stop or add Apr/May months!
    async with running_gateway(make_settings(test_today=date(2026, 5, 15)), providers={"northwind": fake}) as client:
        assert (await send(client, app_key, "Hi")).status_code == 200

    months = await _all_months(engine)
    assert [m.month_starts_on for m in months] == [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)]
    assert months[-1].spent_amount > 0


# --- Task 24: Stopped top-up starts again when the money runs out ---


async def test_stopped_budget_restarts_when_money_cannot_cover_request_and_follows_new_date(engine, app_key):
    settings = make_settings(price_list=DEMO_PRICE_LIST, test_today=date(2026, 5, 10))
    # Budget started 1 Jan ($50 monthly), stopped on 1 Apr -> last month is 1 Mar; leave only $0.01 left.
    await _set_single_month(engine, starts_on=date(2026, 1, 1), added=Decimal(50), monthly_amount=Decimal(50))
    async with running_gateway(make_settings(price_list=DEMO_PRICE_LIST, test_today=date(2026, 4, 15))):
        pass
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE budget_months SET spent_amount = carried_over_amount + added_amount - :left"
                " WHERE month_starts_on = :d"
            ),
            {"left": Decimal("0.01"), "d": date(2026, 3, 1)},
        )

    fake = FakeProvider(ProviderChunk(text="restarted", tokens_in=10, tokens_out=10))
    async with running_gateway(settings, providers={"northwind": fake}) as client:
        response = await send(client, app_key, "Hi")

    assert response.status_code == 200
    months = await _all_months(engine)
    starts = [month.month_starts_on for month in months]
    assert starts == [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1), date(2026, 5, 10)]
    restarted = months[-1]
    assert restarted.carried_over_amount == Decimal("0.01")
    assert restarted.added_amount == Decimal(50)
    assert restarted.spent_amount == Decimal("0.0025")
    assert restarted.reserved_amount == Decimal(0)

    # Next top-up follows the restart date: nothing on 1 June, top-up arrives on 10 June.
    async with running_gateway(make_settings(price_list=DEMO_PRICE_LIST, test_today=date(2026, 6, 1))):
        pass
    assert len(await _all_months(engine)) == 4

    async with running_gateway(make_settings(price_list=DEMO_PRICE_LIST, test_today=date(2026, 6, 10))):
        pass
    months_after = await _all_months(engine)
    assert [m.month_starts_on for m in months_after] == [
        date(2026, 1, 1),
        date(2026, 2, 1),
        date(2026, 3, 1),
        date(2026, 5, 10),
        date(2026, 6, 10),
    ]


async def test_stopped_budget_refuses_and_stays_stopped_when_even_top_up_cannot_cover_request(engine, app_key):
    # Monthly amount is $0.05 and $0.01 is left: total $0.06 cannot cover a demo request (~$0.10).
    await _set_single_month(
        engine, starts_on=date(2026, 1, 1), added=Decimal("0.05"), monthly_amount=Decimal("0.05")
    )
    async with running_gateway(make_settings(price_list=DEMO_PRICE_LIST, test_today=date(2026, 4, 15))):
        pass
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE budget_months SET spent_amount = carried_over_amount + added_amount - :left"
                " WHERE month_starts_on = :d"
            ),
            {"left": Decimal("0.01"), "d": date(2026, 3, 1)},
        )

    spy = FakeProvider(ProviderChunk(text="never", tokens_in=1, tokens_out=1))
    async with running_gateway(
        make_settings(price_list=DEMO_PRICE_LIST, test_today=date(2026, 5, 10)),
        providers={"northwind": spy},
    ) as client:
        response = await send(client, app_key, "Hi")

    assert response.status_code == 402
    assert response.json()["error"]["type"] == "over_budget"
    assert spy.called is False

    # No new month added, and budget remains stopped.
    months = await _all_months(engine)
    assert [m.month_starts_on for m in months] == [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)]

    session_factory = create_session_factory(engine)
    async with session_factory() as session, session.begin():
        budget = await session.scalar(select(Budget).with_for_update())
        state = await bring_budget_up_to_date(session, budget, date(2026, 5, 10))
    assert state.stopped is True


async def test_waiting_request_on_old_stopped_month_settles_old_and_carries_unused_to_restarted_month(
    engine, app_key
):
    settings = make_settings(price_list=DEMO_PRICE_LIST, test_today=date(2026, 5, 10))
    one_reserve = max_request_cost(
        settings.models["northwind-1"], [{"role": "user", "content": "Hi"}], 500, DEMO_PRICE_LIST
    )
    # Leave enough in the stopped 1 Mar month for ONE request plus $0.02, so the first request runs on
    # 1 Mar and a concurrent second request on 10 May triggers the restart with $0.02 free carried over.
    initial_left = one_reserve + Decimal("0.02")
    await _set_single_month(engine, starts_on=date(2026, 1, 1), added=Decimal(50), monthly_amount=Decimal(50))
    async with running_gateway(make_settings(price_list=DEMO_PRICE_LIST, test_today=date(2026, 4, 15))):
        pass
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE budget_months SET spent_amount = carried_over_amount + added_amount - :left"
                " WHERE month_starts_on = :d"
            ),
            {"left": initial_left, "d": date(2026, 3, 1)},
        )

    first_waiting = asyncio.Event()
    release_first = asyncio.Event()

    class HoldFirst(Provider):
        def __init__(self) -> None:
            self.calls = 0

        async def stream_chat(self, model, messages, max_tokens=500):
            self.calls += 1
            if self.calls == 1:
                first_waiting.set()
                await release_first.wait()
                # Demo cost: 100 in ($0.005) + 100 out ($0.02) = $0.025
                yield ProviderChunk(text="first", tokens_in=100, tokens_out=100)
            else:
                # Demo cost: 20 in ($0.001) + 10 out ($0.002) = $0.003
                yield ProviderChunk(text="second", tokens_in=20, tokens_out=10)

    async with running_gateway(settings, providers={"northwind": HoldFirst()}) as client:
        first_task = asyncio.create_task(send(client, app_key, "Hi"))
        await asyncio.wait_for(first_waiting.wait(), timeout=5)

        # Second request on the same day cannot fit in the remaining $0.02 free, so it restarts the budget today.
        second_resp = await send(client, app_key, "Hi")
        assert second_resp.status_code == 200

        months_mid = await _all_months(engine)
        assert [m.month_starts_on for m in months_mid] == [
            date(2026, 1, 1),
            date(2026, 2, 1),
            date(2026, 3, 1),
            date(2026, 5, 10),
        ]
        assert months_mid[2].reserved_amount == one_reserve
        assert months_mid[3].carried_over_amount == Decimal("0.02")
        assert months_mid[3].added_amount == Decimal(50)

        # First request finishes: settles in 1 Mar and moves its unused reserve into 10 May's carried_over.
        release_first.set()
        assert (await first_task).status_code == 200

    first_cost = Decimal("0.025")
    second_cost = Decimal("0.003")
    mar_month, may_month = (await _all_months(engine))[-2:]

    assert mar_month.reserved_amount == Decimal(0)
    assert month_left(mar_month) == initial_left - first_cost
    assert may_month.carried_over_amount == initial_left - first_cost
    assert may_month.added_amount == Decimal(50)
    assert may_month.spent_amount == second_cost
    assert may_month.reserved_amount == Decimal(0)
