"""Where an app's limits are checked: after the key, with the app's row locked, before the budget."""
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.errors import too_many_requests
from tests.helpers import budget_money, query_rows, running_gateway, send


async def _is_locked(engine, query) -> bool:
    """Whether another connection would have to wait for this lock."""
    async with engine.connect() as other:
        try:
            await other.execute(text(f"{query} NOWAIT"))
        except DBAPIError as error:
            assert "could not obtain lock" in str(error)
            return True
    return False


async def test_the_limits_are_checked_with_the_app_locked_and_its_budget_not_yet(engine, app_key, monkeypatch):
    seen = {}

    async def look(session, app_id, now):
        seen["app_id"] = app_id
        seen["app_locked"] = await _is_locked(engine, "SELECT id FROM apps FOR NO KEY UPDATE")
        # What saving a row that points at the app takes, such as an audit record.
        seen["rows_can_point_at_the_app"] = not await _is_locked(engine, "SELECT id FROM apps FOR KEY SHARE")
        seen["budget_locked"] = await _is_locked(engine, "SELECT id FROM budgets FOR UPDATE")

    monkeypatch.setattr("app.services.gateway.check_limits", look)
    async with running_gateway() as client:
        answer = await send(client, app_key)

    assert answer.status_code == 200, answer.json()
    assert seen == {"app_id": 1, "app_locked": True, "rows_can_point_at_the_app": True, "budget_locked": False}


async def test_a_request_over_a_limit_is_refused_and_nothing_is_reserved(engine, app_key, monkeypatch):
    async def refuse(session, app_id, now):
        raise too_many_requests("requests", 12)

    monkeypatch.setattr("app.services.gateway.check_limits", refuse)
    async with running_gateway() as client:
        answer = await send(client, app_key)

    assert (answer.status_code, answer.headers["Retry-After"]) == (429, "12")
    saved = "SELECT request_code, status::text, status_reason, reserved_amount FROM requests"
    code = answer.json()["error"]["request_id"]
    assert await query_rows(engine, saved) == [(code, "refused", "too many requests: requests per minute", None)]
    assert await query_rows(engine, "SELECT id FROM request_attempts") == []
    assert await budget_money(engine, "northwind") == (0, 0)
