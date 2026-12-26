"""Emails the admins when a budget gets into warning: once a minute, one email per drop (US-20)."""
import asyncio
import sys
from time import monotonic

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.datastructures import State

from app.core.errors import provider_label
from app.core.text import rounded_money
from app.models import Budget, BudgetMonth
from app.services.alerts import NEWEST_MONTHS, BudgetWarning, budgets_in_warning
from app.services.emails import admin_addresses, short_reason

SECONDS_BETWEEN_CHECKS = 60
SECONDS_AFTER_A_FAILURE = 600
SHOWN = 20  # the first check of an old database can find hundreds


class AlertEmails:
    """Uses the gateway's `state`: its clock, database, settings and emails."""

    def __init__(self, state: State) -> None:
        self._state = state
        self._stopping = asyncio.Event()
        # Budgets that are being marked for an email that isn't sent yet. After a failure their marks come off again.
        self._unsent: set[int] = set()
        self._send_again_at = 0.0
        self._is_failing = False

    def start(self) -> None:
        self._task = asyncio.create_task(self._run())

    async def finish(self) -> None:
        """Start no more checks, and wait for one that's running: its email may be on its way."""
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
        """Send one email about all budgets that are newly in warning, and take the mark off those that no longer are.

        They're marked before it's sent: a gateway that crashes while sending can miss an email, but never sends it
        twice, and the alert is still in the notification center.
        """
        await self._unmark_unsent()  # what an error left behind at the last check
        session_factory = self._state.session_factory
        warnings = await budgets_in_warning(session_factory, self._state.clock.today())
        async with session_factory() as session:
            marked = await session.scalars(
                select(BudgetMonth.budget_id).where(BudgetMonth.id.in_(NEWEST_MONTHS), BudgetMonth.is_alert_sent)
            )
            no_longer = set(marked) - {warning.month.budget_id for warning in warnings}
        for budget_id in no_longer:
            await _save_mark(session_factory, budget_id, False)

        new = [warning for warning in warnings if not warning.month.is_alert_sent]
        if not new or monotonic() < self._send_again_at:
            return
        addresses = await admin_addresses(session_factory)
        if not addresses:
            return
        self._unsent = {warning.month.budget_id for warning in new}
        for budget_id in self._unsent:
            await _save_mark(session_factory, budget_id, True)
        subject, text = _write_email(new, self._state.settings.dashboard_url)
        if await self._state.emails.send_to_each(addresses, subject, text):
            self._unsent.clear()
        else:
            self._send_again_at = monotonic() + SECONDS_AFTER_A_FAILURE
            await self._unmark_unsent()

    async def _unmark_unsent(self) -> None:
        for budget_id in list(self._unsent):
            await _save_mark(self._state.session_factory, budget_id, False)
            self._unsent.remove(budget_id)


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
    left = f"{rounded_money(warning.left)} left"
    if warning.alert_amount is None:
        return f"{left}, no alert amount"
    return f"{left}, alert amount {rounded_money(warning.alert_amount)}"
