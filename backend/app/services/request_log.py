"""Writing to the request log (US-07)."""
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
import time

from sqlalchemy import Row, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.request_ids import make_request_code
from app.core.text import clean_text
from app.models import Request, RequestCheck


class Checks:
    """The checks of one request, noted in memory while it runs and saved along with it (US-16).

    Their times are the gateway's clock as the request arrived, carried on by a clock that can't jump.
    """

    def __init__(self, arrived_at: datetime) -> None:
        self._arrived_at = arrived_at
        self._arrived = time.monotonic()
        self._unsaved: list[dict] = []

    def _now(self) -> datetime:
        return self._arrived_at + timedelta(seconds=time.monotonic() - self._arrived)

    @contextmanager
    def noting(self, name: str, *, attempt_id: int | None = None, since_arrival: bool = False) -> Iterator[dict]:
        """Note the check that runs inside: it failed if that raises. Gives its row, for a try that starts later."""
        began = self._arrived_at if since_arrival else self._now()
        check = {"name": name, "request_attempt_id": attempt_id, "created_at": began, "is_passed": False}
        self._unsaved.append(check)
        try:
            yield check
            check["is_passed"] = True
        finally:
            check["ended_at"] = self._now()

    async def save(self, session: AsyncSession, request_id: int) -> None:
        """Save what was noted since the last save, in one statement of the caller's transaction."""
        rows = [check | {"request_id": request_id} for check in self._unsaved]
        await session.execute(insert(RequestCheck).values(rows))
        self._unsaved.clear()


async def save_request(
    session: AsyncSession,
    *,
    app_name: str | None,
    gateway_key_id: int | None,
    status: str,
    prompt: str,
    sent_at: datetime,
    reason: str | None = None,
) -> Row[tuple[int, str]]:
    """Add the request's row and give its `id` and `request_code`. If the code is taken, another one is tried."""
    for _ in range(20):
        saved = await session.execute(
            insert(Request)
            .values(
                gateway_key_id=gateway_key_id,
                request_code=make_request_code(app_name, sent_at),
                prompt=clean_text(prompt),
                status=status,
                status_reason=reason,
                created_at=sent_at,
            )
            .on_conflict_do_nothing(index_elements=[Request.request_code])
            .returning(Request.id, Request.request_code)
        )
        if request := saved.one_or_none():
            return request
    raise RuntimeError("Could not find a free request code.")


async def finish_request(
    session: AsyncSession,
    request_id: int,
    *,
    status: str,
    reason: str | None = None,
    reply: str | None = None,
    replied_at: datetime | None = None,
) -> None:
    """Write how the request ended. Status and reason repeat what the attempts say, which is
    safe because they are written once and never change after."""
    await session.execute(
        update(Request)
        .where(Request.id == request_id)
        .values(
            status=status,
            status_reason=reason,
            reply=reply,
            replied_at=replied_at,
        )
    )
