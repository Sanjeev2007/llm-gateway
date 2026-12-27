"""Demo data (task 101): both apps on an empty copy, nothing twice, and a person's changes stay."""
from pathlib import Path

from dotenv import dotenv_values
import pytest

from app.core.dashboard_errors import DashboardError
from app.core.settings import load_settings
from app.models import Base
from scripts.demo_data import DEMO_APPS, DemoError, set_up_demo
from scripts.flood import flood
from scripts.seed import seed
from tests.conftest import TEST_DATABASE_URL
from tests.helpers import query_rows, run_sql, running_gateway, send, sign_up, write_settings_file


@pytest.fixture
def files(tmp_path: Path):
    """A settings file with real prices, and where Survey chat's .env goes (there is none yet)."""
    settings_path = write_settings_file(tmp_path, database_url=TEST_DATABASE_URL, price_list="real")
    return settings_path, tmp_path / ".env"


@pytest.fixture
async def admin(engine, key_secret):
    async with running_gateway() as client:
        assert (await sign_up(client)).status_code == 200
        yield client


async def run(engine, files) -> list[str]:
    settings_path, env_path = files
    report = []
    await set_up_demo(engine, load_settings(settings_path), settings_path, env_path, report)
    return report


async def everything(engine):
    """Every row of every table."""
    return {table: await query_rows(engine, f"SELECT * FROM {table} ORDER BY id") for table in Base.metadata.tables}


async def test_an_empty_copy_gets_both_apps_and_demo_prices(engine, admin, files):
    settings_path, env_path = files
    before = settings_path.read_text()

    done = await run(engine, files)

    assert await query_rows(engine, "SELECT name, max_requests_per_minute FROM apps ORDER BY id") == [
        ("Survey chat", 60), ("Report builder", 5),
    ]
    assert await query_rows(
        engine,
        "SELECT apps.name, count(DISTINCT developer_id), count(DISTINCT budgets.id) FROM apps"
        " JOIN app_developers ON app_developers.app_id = apps.id JOIN budgets ON budgets.app_id = apps.id"
        " GROUP BY apps.id ORDER BY apps.id",
    ) == [("Survey chat", 2, 3), ("Report builder", 1, 3)]
    # Report builder has no money at the real providers.
    assert await query_rows(
        engine,
        "SELECT ai_providers.name FROM budgets JOIN ai_providers ON ai_providers.id = ai_provider_id"
        " WHERE app_id = 2 AND monthly_amount > 0",
    ) == [("northwind",)]
    assert settings_path.read_text() == before.replace("price_list: real", "price_list: demo")
    assert load_settings(settings_path).price_list == "demo"

    # Both keys work, and neither is in what's printed.
    env = dotenv_values(env_path)
    assert env["GATEWAY_URL"] and env["MODELS"]  # the rest of .env.example came along
    for name in ("GATEWAY_KEY", "REPORT_BUILDER_KEY"):
        assert (await send(admin, env[name])).status_code == 200
        assert env[name] not in "\n".join(done)


async def test_after_the_flood_report_builder_is_blocked_on_the_live_map(engine, admin, files):
    await run(engine, files)

    lines = await flood(admin, dotenv_values(files[1])["REPORT_BUILDER_KEY"])

    assert lines[1:3] == ["Answered: 5", "Refused: 45"]
    apps = (await admin.get("/api/live-map")).json()["apps"]
    blocked = {app["name"]: app["blocked"] for app in apps}
    assert blocked["Report builder"] == "too many requests: requests per minute"


async def test_a_second_run_changes_nothing(engine, admin, files):
    settings_path, env_path = files
    await run(engine, files)
    rows, env, settings_text = await everything(engine), env_path.read_text(), settings_path.read_text()

    await run(engine, files)

    assert await everything(engine) == rows
    assert (env_path.read_text(), settings_path.read_text()) == (env, settings_text)


async def test_what_a_person_changed_stays(engine, admin, files):
    settings_path, env_path = files
    await run(engine, files)
    assert (await admin.post("/api/apps/1/limits", json={"requests_per_minute": 3})).status_code == 200
    await run_sql(engine, "UPDATE budgets SET monthly_amount = 7 WHERE app_id = 1")
    await run_sql(engine, "UPDATE gateway_keys SET is_cancelled = true WHERE app_id = 1")
    for developer_id in (1, 2):
        answer = await admin.post(f"/api/apps/1/developers/{developer_id}/remove", json={"key_id": None})
        assert answer.status_code == 200, answer.text
    assert (await admin.post("/api/apps/2/delete")).status_code == 204
    settings_path.write_text(settings_path.read_text().replace("price_list: demo", "price_list: real"))
    rows, env = await everything(engine), env_path.read_text()

    await run(engine, files)

    assert await everything(engine) == rows
    assert env_path.read_text() == env
    assert load_settings(settings_path).price_list == "real"


async def test_a_renamed_demo_app_is_not_made_again(engine, admin, files):
    await run(engine, files)
    assert (await admin.post("/api/apps/1/rename", json={"name": "Doctor survey"})).status_code == 200

    await run(engine, files)

    assert await query_rows(engine, "SELECT name FROM apps ORDER BY id") == [("Doctor survey",), ("Report builder",)]


async def test_an_app_that_is_there_only_gets_what_it_lacks(engine, admin, files):
    _, env_path = files
    env_path.write_text("GATEWAY_KEY=the-old-one\nMODEL=gpt-6-luna\n")
    # The app as the seed makes it: a key, $50 at Northwind, no developers.
    await seed(engine, "survey-chat")
    assert (await admin.post("/api/apps/1/limits", json={"requests_per_minute": 9})).status_code == 200
    await run_sql(engine, "UPDATE budgets SET monthly_amount = 3")

    await run(engine, files)

    assert await query_rows(engine, "SELECT name, max_requests_per_minute FROM apps WHERE id = 1") == [
        ("survey-chat", 9)
    ]
    assert await query_rows(
        engine, "SELECT monthly_amount FROM budgets WHERE app_id = 1 ORDER BY monthly_amount"
    ) == [(3,), (50,), (50,)]
    assert await query_rows(engine, "SELECT count(*) FROM gateway_keys WHERE app_id = 1") == [(1,)]
    env = dotenv_values(env_path)
    assert (env["GATEWAY_KEY"], env["MODEL"]) == ("the-old-one", "gpt-6-luna")
    assert env["REPORT_BUILDER_KEY"].startswith("gw_")


async def test_a_key_of_another_database_is_never_written_over(engine, admin, files):
    settings_path, env_path = files
    env_path.write_text("GATEWAY_KEY=gw_from-another-database\n")
    before = settings_path.read_text()

    with pytest.raises(DemoError, match="another database.*Empty that line"):
        await run(engine, files)

    assert await query_rows(engine, "SELECT count(*) FROM apps") == [(0,)]
    assert env_path.read_text() == "GATEWAY_KEY=gw_from-another-database\n"
    assert settings_path.read_text() == before


async def test_a_key_of_this_database_is_replaced(engine, admin, files):
    _, env_path = files
    old_key = await seed(engine, "Other app")
    env_path.write_text(f"GATEWAY_KEY={old_key}\n")

    await run(engine, files)

    assert dotenv_values(env_path)["GATEWAY_KEY"] not in (old_key, None, "")


async def test_a_key_that_cannot_be_written_is_not_saved_and_a_second_run_repairs_it(engine, admin, files, tmp_path):
    settings_path, env_path = files
    report = []

    with pytest.raises(OSError):
        await set_up_demo(engine, load_settings(settings_path), settings_path, tmp_path / "no-folder" / ".env", report)

    assert await query_rows(engine, "SELECT count(*) FROM gateway_keys") == [(0,)]
    # Survey chat was added before the failure, so the prices are switched all the same.
    assert load_settings(settings_path).price_list == "demo"
    assert "Survey chat: added." in report

    await run(engine, files)

    assert await query_rows(engine, "SELECT count(*) FROM gateway_keys") == [(2,)]
    env = dotenv_values(env_path)
    assert env["GATEWAY_KEY"] and env["REPORT_BUILDER_KEY"]


async def test_a_settings_file_that_cannot_be_written_is_said(engine, admin, files):
    settings_path, _ = files
    settings_path.chmod(0o400)

    report = await run(engine, files)

    assert any("'price_list: demo'" in line and "by hand" in line for line in report)


async def test_keys_the_env_lacks_are_asked_for(engine, admin, files):
    _, env_path = files
    await run(engine, files)
    env_path.unlink()

    report = await run(engine, files)

    for name, key_name in (("Survey chat", "GATEWAY_KEY"), ("Report builder", "REPORT_BUILDER_KEY")):
        assert f"{name}: show the key in the dashboard and paste it as {key_name} in {env_path}." in report
    assert not env_path.exists()


async def test_a_new_env_gets_the_port_of_the_settings(engine, admin, files, tmp_path):
    _, env_path = files
    settings_path = write_settings_file(tmp_path, database_url=TEST_DATABASE_URL, port=8123)

    await run(engine, (settings_path, env_path))

    assert dotenv_values(env_path)["GATEWAY_URL"] == "http://127.0.0.1:8123"


async def test_developers_are_added_all_or_none(engine, admin, files, monkeypatch):
    await seed(engine, "Survey chat")
    twice = [("Priya Nair", "priya@example.com"), ("Tom Hale", "priya@example.com")]
    monkeypatch.setitem(DEMO_APPS["Survey chat"], "developers", twice)

    with pytest.raises(DashboardError):
        await run(engine, files)

    assert await query_rows(engine, "SELECT count(*) FROM developers") == [(0,)]


async def test_without_an_admin_nothing_is_added(engine, key_secret, files):
    settings_path, env_path = files
    before = settings_path.read_text()

    with pytest.raises(DemoError, match="sign up"):
        await run(engine, files)

    assert await query_rows(engine, "SELECT count(*) FROM apps") == [(0,)]
    assert settings_path.read_text() == before
    assert not env_path.exists()
