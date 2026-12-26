"""Emails the admins when a budget gets into warning: once a minute, one email per drop (US-20)."""
import asyncio
import sys
from time import monotonic

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.datastructures import State

from app.core.errors import provider_label
from app.core.text import money_text
from app.models import Budget, BudgetMonth
from app.services.alerts import NEWEST_MONTHS, BudgetWarning, budgets_in_warning
from app.services.emails import short_reason

SECONDS_BETWEEN_CHECKS = 60
SECONDS_AFTER_A_FAILURE = 600
SHOWN = 20  # the first check of an old database can find hundreds


class AlertEmails:
    """Uses the gateway's `state`: its clock, database, settings and emails."""

    def __init__(self, state: State) -> None:
        self._state = state
        self._stopping = asyncio.Event()
        # Budgets whose email is sent, but whose mark isn't saved yet. If saving fails, only that is done again.
        self._unmarked: set[int] = set()
        self._send_again_at = 0.0
        self._is_failing = False

    def start(self) -> None:
        self._task = asyncio.create_task(self._run())

    async def finish(self) -> None:
        """Start no more checks, and wait for one that's running: its email may be sent and not marked yet."""
        self._stopping.set()
        await self._task

    async def _run(self) -> None:
        while not await self._stops_within(SECONDS_BETWEEN_CHECKS):
            try:
                await self.check()
            except Exception as exc:  # noqa: BLE001 - whatever it is, the next minute gets another chance
                if not self._is_failing:  # or a database that's down would write a line every minute
                    print(f"Warning: can't check for alert emails: {short_reason(exc)}", file=sys.stderr, flush=True)
                self._is_failing = True
            else:
                self._is_failing = False

    async def _stops_within(self, seconds: float) -> bool:
        try:
            async with asyncio.timeout(seconds):
                return await self._stopping.wait()
        except TimeoutError:
            return False

    async def check(self) -> None:
        """Send one email about all budgets that are newly in warning, and take the mark off those that no longer are."""
        session_factory = self._state.session_factory
        warnings = await budgets_in_warning(session_factory, self._state.clock.today())
        in_warning = {warning.month.budget_id for warning in warnings}
        self._unmarked &= in_warning  # one that got out of warning meanwhile needs no mark any more
        new = [
            warning
            for warning in warnings
            if not warning.month.is_alert_sent and warning.month.budget_id not in self._unmarked
        ]

        async with session_factory() as session:
            marked = await session.scalars(
                select(BudgetMonth.budget_id).where(BudgetMonth.id.in_(NEWEST_MONTHS), BudgetMonth.is_alert_sent)
            )
            no_longer = set(marked) - in_warning
        for budget_id in no_longer:
            await _save_mark(session_factory, budget_id, False)
        await self._mark_as_sent()

        if not new or monotonic() < self._send_again_at:
            return
        subject, text = _write_email(new, self._state.settings.dashboard_url)
        if await self._state.emails.send_to_admins(session_factory, subject, text):
            self._unmarked.update(warning.month.budget_id for warning in new)
            await self._mark_as_sent()
        else:
            self._send_again_at = monotonic() + SECONDS_AFTER_A_FAILURE

    async def _mark_as_sent(self) -> None:
        for budget_id in list(self._unmarked):
            await _save_mark(self._state.session_factory, budget_id, True)
            self._unmarked.remove(budget_id)


async def _save_mark(session_factory: async_sessionmaker[AsyncSession], budget_id: int, is_sent: bool) -> None:
    """Mark a budget's newest month. A short transaction for each budget, so that no request waits for all of them."""
    async with session_factory() as session, session.begin():
        # A top-up locks the budget too. So the month found next is still the newest one when it's marked.
        await session.execute(select(Budget.id).where(Budget.id == budget_id).with_for_update())
        await session.execute(
            update(BudgetMonth)
            .where(BudgetMonth.id.in_(NEWEST_MONTHS.where(BudgetMonth.budget_id == budget_id)))
            .values(is_alert_sent=is_sent)
            .execution_options(synchronize_session=False)
        )


def _write_email(warnings: list[BudgetWarning], dashboard_url: str) -> tuple[str, str]:
    """The subject and the text. Low budgets come first, as in the notification center."""
    warnings = sorted(warnings, key=lambda warning: warning.is_stopped)
    subject = _title(warnings[0]) if len(warnings) == 1 else f"{len(warnings)} budgets need attention"
    # An app name from before invisible characters were refused can hold a line break, which no subject may have.
    subject = " ".join(subject.split())
    parts = [
        f"{_title(warning)}\n{_amounts(warning)}\n{dashboard_url}/apps/{warning.app_id}?tab=settings#budgets\n"
        for warning in warnings[:SHOWN]
    ]
    if len(warnings) > SHOWN:
        parts.append(f"and {len(warnings) - SHOWN} more: {dashboard_url}\n")
    return subject, "\n".join(parts)


def _title(warning: BudgetWarning) -> str:
    problem = "top-ups stopped, unused for 3 months" if warning.is_stopped else "budget is low"
    return f"{warning.app_name}, {provider_label(warning.provider)}: {problem}"


def _amounts(warning: BudgetWarning) -> str:
    left = f"${money_text(warning.left)} left"
    if warning.alert_amount is None:
        return f"{left}, no alert amount"
    return f"{left}, alert amount ${money_text(warning.alert_amount)}"
