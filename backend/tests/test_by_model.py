"""Task 169: by model, on Usage, Requests and the Live map. Northwind AI has a second model here, "northwind-2"."""
from dataclasses import replace
from decimal import Decimal

import pytest

from app.services.providers.base import ProviderError
from app.services.providers.northwind import NorthwindProvider
from tests.helpers import (
    DEMO_PRICE,
    FakeProvider,
    TakesTurns,
    add_budget,
    answers_with,
    log_in,
    make_settings,
    running_gateway,
    send,
    sign_up,
)

ANSWERS = answers_with(10, 20)
# Not tried again, and no words: the try has no model.
FAILS = FakeProvider(error=ProviderError("no", kind="too_fast"))
ADDED = ("requests", "done", "failed", "tokens_in", "tokens_out")


def _two_northwind_models():
    models = make_settings().models
    second = replace(
        models["northwind-1"], name="northwind-2", backup_model="northwind-1", demo_price=DEMO_PRICE,
        real_price=replace(models["northwind-1"].real_price, input_per_1m=Decimal(1)),
    )
    return make_settings(models=models | {"northwind-2": second})


def _providers():
    return {name: ANSWERS for name in ("openai", "anthropic", "northwind")}


@pytest.fixture
async def admin(engine, app_key):
    """Raj's browser, after 2 requests of northwind-1 and 3 of northwind-2, and one of OpenAI's model."""
    async with running_gateway(_two_northwind_models(), providers=_providers()) as running:
        await sign_up(running)
        await add_budget(engine, "openai")
        for model in ["northwind-1"] * 2 + ["northwind-2"] * 3 + ["gpt-6-luna"]:
            assert (await send(running, app_key, model=model)).status_code == 200
        yield running


async def _get(browser, path):
    answer = await browser.get(path)
    assert answer.status_code == 200, answer.text
    return answer.json()


def _added(*totals):
    """Numbers of several parts added up, with the real cost."""
    return [sum(total[name] for total in totals) for name in ADDED] + [sum(Decimal(t["real_cost"]) for t in totals)]


@pytest.mark.parametrize("path", ["/api/usage?", "/api/apps/1/usage?"])
async def test_usage_of_each_model_adds_up_to_its_providers(admin, path):
    provider = await _get(admin, f"{path}provider=northwind")
    one, two = [await _get(admin, f"{path}provider=northwind&model=northwind-{n}") for n in (1, 2)]

    assert (one["total"]["requests"], two["total"]["requests"], provider["total"]["requests"]) == (2, 3, 5)
    assert _added(one["total"], two["total"]) == _added(provider["total"])
    assert [row["model"] for row in two["models"]] == ["northwind-2"]
    assert sum(step["requests"] for step in two["series"]) == 3


async def test_the_csv_follows_the_model(admin):
    answer = await admin.get("/api/usage.csv?provider=northwind&model=northwind-2")
    assert answer.text.splitlines()[1].split(",")[:4] == ["Survey chat", "3", "30", "60"]
    assert answer.headers["Content-Disposition"].endswith('-northwind-northwind-2.csv"')


async def test_a_models_name_from_the_address_cant_break_the_csvs_name(admin):
    answer = await admin.get('/api/usage.csv?provider=northwind&model=a"b%0D%0Ac%E2%82%AC')
    assert answer.status_code == 200
    assert answer.headers["Content-Disposition"].endswith('-northwind-abc.csv"')


@pytest.mark.parametrize("path", ["/api/usage", "/api/live-map", "/api/requests", "/api/live-map/news"])
async def test_a_model_the_database_cant_compare_is_refused(admin, path):
    assert (await admin.get(f"{path}?provider=northwind&model=a%00b")).status_code == 400


async def test_requests_grouped_by_model_add_up_to_the_providers_and_open(admin):
    by_provider = await _get(admin, "/api/requests/groups?by=provider")
    by_model = await _get(admin, "/api/requests/groups?by=model")

    assert by_model["count"] == by_provider["count"] == 6
    assert by_model["groups"] == [
        {"provider": "northwind", "model": "northwind-2", "requests": 3},
        {"provider": "northwind", "model": "northwind-1", "requests": 2},
        {"provider": "openai", "model": "gpt-6-luna", "requests": 1},
    ]
    opened = await _get(admin, "/api/requests?provider=northwind&model=northwind-2")
    assert opened["count"] == 3


async def test_a_try_without_words_counts_for_its_provider_and_for_no_model(admin, app_key):
    admin.app.state.providers |= {"northwind": FAILS, "openai": FAILS}
    assert (await send(admin, app_key, model="northwind-1")).status_code == 502

    groups = (await _get(admin, "/api/requests/groups?by=model"))["groups"]
    assert {"provider": "openai", "model": None, "requests": 1} in groups
    assert sum(group["requests"] for group in groups) == 7
    assert (await _get(admin, "/api/requests?provider=openai&model="))["count"] == 1
    assert (await _get(admin, "/api/usage?provider=northwind"))["total"]["failed"] == 1
    assert (await _get(admin, "/api/usage?provider=northwind&model=northwind-1"))["total"]["failed"] == 0


async def test_a_request_answered_by_another_model_counts_under_both_with_each_ones_tokens(admin, app_key):
    # northwind-1 fails without words, and its backup, northwind-2 here, answers: only the answer is a model's.
    settings = admin.app.state.settings
    admin.app.state.settings = replace(
        settings,
        models=settings.models
        | {"northwind-1": replace(settings.models["northwind-1"], backup_model="northwind-2")},
    )
    admin.app.state.providers["northwind"] = TakesTurns(FAILS, ANSWERS)
    assert (await send(admin, app_key, model="northwind-1")).status_code == 200

    two = await _get(admin, "/api/usage?provider=northwind&model=northwind-2")
    one = await _get(admin, "/api/usage?provider=northwind&model=northwind-1")
    assert (two["total"]["requests"], two["total"]["tokens_in"]) == (4, 40)
    assert (one["total"]["requests"], one["total"]["tokens_in"]) == (2, 20)


@pytest.mark.parametrize(
    "address",
    [
        "/api/usage?",
        "/api/usage.csv?",
        "/api/apps/1/usage?",
        "/api/live-map?",
        "/api/live-map/news?",
        "/api/apps?others=true&",
        "/api/requests?",
    ],
)
async def test_a_model_without_its_provider_is_refused(admin, address):
    answer = await admin.get(f"{address}model=northwind-1")
    assert (answer.status_code, answer.json()["error"]["message"]) == (400, "model: needs a provider")


@pytest.mark.parametrize("measure", ["budget", "spent", "requests"])
async def test_the_live_map_of_one_model(admin, measure):
    admin.app.state.providers["northwind"] = NorthwindProvider()  # the map shows its mode
    path = f"/api/live-map?measure={measure}&provider=northwind"
    provider = await _get(admin, path)
    one, two = [await _get(admin, f"{path}&model=northwind-{n}") for n in (1, 2)]

    assert [each["gateway"]["requests"] for each in (one, two, provider)] == [2, 3, 5]
    [north] = two["providers"]
    all_of_them = ["northwind-1", "northwind-2"]  # a budget is the provider's
    assert (north["answered"], north["models"]) == (3, all_of_them if measure == "budget" else ["northwind-2"])
    [app] = two["apps"]
    assert app["requests"] == 3
    if measure == "spent":
        parts = sum(Decimal(each["gateway"]["amount"]) for each in (one, two))
        assert parts == Decimal(provider["gateway"]["amount"])


async def test_the_news_of_a_model_draws_only_its_requests_and_tells_every_other(admin, app_key):
    start = await _get(admin, "/api/live-map/news")
    admin.app.state.providers |= {"northwind": TakesTurns(ANSWERS, ANSWERS, FAILS), "openai": FAILS}
    for model in ("northwind-1", "northwind-2", "northwind-1"):
        await send(admin, app_key, model=model)

    news = await _get(admin, f"/api/live-map/news?after={start['last']}&provider=northwind&model=northwind-1")
    # The last one failed without words, so it's no model's now: the map that counted it running has to hear of it.
    assert sorted((each["status"], each.get("no_dot", False)) for each in news["requests"]) == [
        ("done", False),
        ("done", True),
        ("failed", True),
    ]


async def test_the_budgets_of_a_models_map_are_the_providers(admin):
    admin.app.state.providers["northwind"] = NorthwindProvider()
    path = "/api/live-map?provider=northwind&model=northwind-2&measure="
    [budget] = (await _get(admin, f"{path}budget"))["providers"]
    [spent] = (await _get(admin, f"{path}spent"))["providers"]
    assert (budget["models"], spent["models"]) == (["northwind-1", "northwind-2"], ["northwind-2"])


async def test_the_live_maps_other_apps_follow_the_model(admin):
    others = "/api/apps?others=true&measure=requests&provider=northwind&model="
    # The one app has its own band on every map, so there's no other.
    assert (await _get(admin, f"{others}northwind-2"))["apps"] == []


async def test_a_model_thats_gone_from_the_settings_stays_in_the_numbers(admin):
    async with running_gateway(providers=_providers()) as later:  # without northwind-2
        await log_in(later, "Raj")
        provider = await _get(later, "/api/usage?provider=northwind")
        assert provider["total"]["requests"] == 5
        assert {row["model"]: row["requests"] for row in provider["models"]} == {"northwind-1": 2, "northwind-2": 3}
        gone = await _get(later, "/api/usage?provider=northwind&model=northwind-2")
        assert gone["total"]["requests"] == 3
        groups = (await _get(later, "/api/requests/groups?by=model"))["groups"]
        assert {"provider": "northwind", "model": "northwind-2", "requests": 3} in groups
        assert (await _get(later, "/api/requests?provider=northwind&model=northwind-2"))["count"] == 3
