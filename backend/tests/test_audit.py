"""Task 35: a change and its audit record save together or not at all, and a record stays as it is."""
from datetime import UTC, datetime

import pytest
from sqlalchemy import text, update
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.core.db import create_session_factory
from app.models import DashboardUser
from app.services.audit import add_audit_record

NOW = datetime(2026, 12, 23, 10, 15, tzinfo=UTC)


@pytest.fixture
async def session_factory(engine):
    """With one person, raj, who is waiting."""
    factory = create_session_factory(engine)
    async with factory() as session, session.begin():
        session.add(
            DashboardUser(
                username="raj", email="raj@example.com", password_hash="a hash", role="viewer", status="waiting",
                created_at=NOW,
            )
        )
    return factory


async def _set_status(session, status):
    await session.execute(update(DashboardUser).where(DashboardUser.username == "raj").values(status=status))


def _record_approval(session, action="person_approved"):
    add_audit_record(
        session, done_by_id=1, action=action, when=NOW, done_to_id=1, old_value="waiting", new_value="approved"
    )


async def _approve(session_factory):
    async with session_factory() as session, session.begin():
        await _set_status(session, "approved")
        _record_approval(session)


async def _status(engine):
    async with engine.connect() as conn:
        return await conn.scalar(text("SELECT status FROM dashboard_users WHERE username = 'raj'"))


async def _records(engine):
    async with engine.connect() as conn:
        return [dict(row) for row in (await conn.execute(text("SELECT * FROM audit_records"))).mappings()]


async def test_a_change_and_its_record_are_both_saved(session_factory, engine):
    await _approve(session_factory)
    assert await _status(engine) == "approved"
    assert await _records(engine) == [
        {
            "id": 1, "done_by_id": 1, "done_to_id": 1, "developer_id": None, "app_id": None, "ai_provider_id": None,
            "gateway_key_id": None, "action": "person_approved", "old_value": "waiting", "new_value": "approved",
            "created_at": NOW, "modified_at": NOW,
        }
    ]


async def test_the_change_is_not_saved_when_its_record_fails(session_factory, engine):
    with pytest.raises(IntegrityError, match="audit_records"):
        async with session_factory() as session, session.begin():
            await _set_status(session, "approved")
            _record_approval(session, action=None)  # the database refuses a record without an action
    assert await _status(engine) == "waiting"
    assert await _records(engine) == []


async def test_there_is_no_record_when_the_change_fails(session_factory, engine):
    with pytest.raises(DBAPIError, match="invalid input value for enum dashboard_user_status"):
        async with session_factory() as session, session.begin():
            _record_approval(session)
            await session.flush()  # the record is already in the database when the change fails
            await _set_status(session, "no such status")
    assert await _status(engine) == "waiting"
    assert await _records(engine) == []


@pytest.mark.parametrize("statement", ["UPDATE audit_records SET done_by_id = NULL", "DELETE FROM audit_records"])
async def test_the_database_refuses_to_change_or_delete_a_record(session_factory, engine, statement):
    await _approve(session_factory)
    before = await _records(engine)
    with pytest.raises(DBAPIError, match="audit records can't be changed or deleted"):
        async with engine.begin() as conn:
            await conn.execute(text(statement))
    assert await _records(engine) == before
