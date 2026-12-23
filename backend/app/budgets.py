"""Budget checks and reservations (US-06b, US-06c).

The budget row is locked with SELECT ... FOR UPDATE only for the short database
step before calling the company — never while waiting on a reply.
"""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.app_lookup import lock_app
from app.audit import add_audit_record
from app.dashboard_errors import bad_request
from app.errors import COMPANY_LABELS, no_budget, over_budget
from app.models import Budget, BudgetMonth
from app.outages import companies_down
from app.settings import FAKE_COMPANY, REAL_PRICE_LIST, ModelConfig, Settings
from app.text import money_text
from app.top_ups import bring_budget_up_to_date, month_left, next_top_up_date, restart_stopped_budget

# One token per UTF-8 byte plus a small margin ensures the reserve is never below the real prompt.
INPUT_TOKEN_MARGIN = 64
TOKENS_PER_MESSAGE = 8
KEEP = object()  # in a change of budgets: the saved alert level stays (None there means no alert)


@dataclass(frozen=True)
class Reservation:
    budget_month_id: int
    reserved_amount: Decimal


def max_input_tokens(messages: list[dict[str, str]]) -> int:
    message_bytes = sum(len(m["role"].encode("utf-8")) + len(m["content"].encode("utf-8")) for m in messages)
    return message_bytes + len(messages) * TOKENS_PER_MESSAGE + INPUT_TOKEN_MARGIN


def max_request_cost(
    model: ModelConfig, messages: list[dict[str, str]], max_tokens: int, price_list: str = REAL_PRICE_LIST
) -> Decimal:
    """The most this request can cost, used to reserve money before calling the company."""
    return model.active_price(price_list).cost(max_input_tokens(messages), max_tokens)


def other_real_companies(settings: Settings, current_company: str) -> list[str]:
    """Other real companies from settings.yaml that an app can choose instead (never Northwind)."""
    companies = {cfg.company for cfg in settings.models.values()} - {current_company, FAKE_COMPANY}
    preferred_order = ("openai", "anthropic")
    ordered = [name for name in preferred_order if name in companies]
    ordered.extend(sorted(companies - set(ordered)))
    return ordered


async def add_budgets(
    session: AsyncSession, app_id: int, amounts: dict[str, tuple[Decimal, Decimal | None]], today: date
) -> None:
    """Give an app a budget at each of these companies, with a first month starting today.

    `amounts` has the monthly amount and the alert level (None is no alert) by company.
    """
    budgets = [
        Budget(app_id=app_id, company=company, monthly_amount=monthly_amount, alert_amount=alert_amount)
        for company, (monthly_amount, alert_amount) in amounts.items()
    ]
    session.add_all(budgets)
    await session.flush()  # gives the budgets their ids
    session.add_all(
        BudgetMonth(budget_id=budget.id, starts_on=today, added=budget.monthly_amount) for budget in budgets
    )


def _has_no_budget(budget: Budget, month: BudgetMonth) -> bool:
    """$0 a month with nothing left is the same as having no budget at all."""
    return budget.monthly_amount <= 0 and month_left(month) <= 0


async def _change_monthly_amount(session: AsyncSession, budget: Budget, monthly_amount: Decimal, today: date) -> None:
    """Use another monthly amount from the next top-up on. What's left now stays the same.

    Only a budget that counts as none starts today, like a new one. Caller must have locked `budget`.
    """
    # Top-ups that were already due still get the old amount.
    month = (await bring_budget_up_to_date(session, budget, today, app_deleted=False)).current_month
    starts_today = _has_no_budget(budget, month)
    if budget.monthly_amount <= 0 and not starts_today:
        await bring_budget_up_to_date(session, budget, today, app_deleted=False, add_zero_months=True)

    budget.monthly_amount = monthly_amount
    if not starts_today:
        return
    if month.starts_on == today:
        # A budget has one month per start date. Money already added today is never taken back.
        month.added = max(month.added, monthly_amount)
    else:
        await restart_stopped_budget(session, budget=budget, current_month=month, today=today)


async def set_budgets(
    session_factory: async_sessionmaker[AsyncSession],
    app_id: int,
    changes: dict[str, tuple],
    admin: str,
    now: datetime,
) -> dict[str, tuple[Decimal, Decimal | None]]:
    """Change an app's budgets at these companies, all of them or none. Gives what's saved for them now.

    `changes` is (monthly amount, alert level) by company, as in add_budgets, but a monthly amount of None, or an
    alert level of KEEP, leaves the saved one as it is. So an old page can't undo another admin's change.
    """
    today = now.date()
    async with session_factory() as session, session.begin():
        await lock_app(session, app_id)
        budgets = (
            await session.scalars(
                select(Budget)
                .where(Budget.app_id == app_id, Budget.company.in_(changes))
                .order_by(Budget.id)
                .with_for_update()
            )
        ).all()
        # All their months at once and by id, like crash recovery. Budget by budget, the two could wait for each other.
        await session.execute(
            select(BudgetMonth.id)
            .where(BudgetMonth.budget_id.in_([budget.id for budget in budgets]))
            .order_by(BudgetMonth.id)
            .with_for_update()
        )
        old_amounts = {budget.company: (budget.monthly_amount, budget.alert_amount) for budget in budgets}

        for budget in budgets:
            monthly_amount, alert_amount = changes[budget.company]
            if alert_amount is not KEEP:
                budget.alert_amount = alert_amount
            if monthly_amount is not None and monthly_amount != budget.monthly_amount:
                await _change_monthly_amount(session, budget, monthly_amount, today)
        missing = {}
        for company, (monthly_amount, alert_amount) in changes.items():
            if company not in old_amounts:
                if monthly_amount is None:
                    raise bad_request("monthly_amount needed")
                missing[company] = (monthly_amount, None if alert_amount is KEEP else alert_amount)
        await add_budgets(session, app_id, missing, today)
        saved = {budget.company: (budget.monthly_amount, budget.alert_amount) for budget in budgets} | missing

        for company in changes:
            old = old_amounts.get(company, (None, None))
            changes_of = ("monthly amount changed", "alert level changed")
            for what, old_value, new_value in zip(changes_of, old, saved[company]):
                if new_value != old_value:
                    add_audit_record(
                        session,
                        who=admin,
                        what=what,
                        when=now,
                        app_id=app_id,
                        company=company,
                        old_value=_dollars(old_value),
                        new_value=_dollars(new_value),
                    )
    return {company: saved[company] for company in changes}


def _dollars(amount: Decimal | None) -> str | None:
    return None if amount is None else f"${money_text(amount)}"


async def describe_budgets(session: AsyncSession, app_id: int, today: date, deleted: bool) -> list[dict]:
    """The app's budgets as its page shows them. They must already be up to date.

    "left" is all the unspent money, so what's reserved is still in it. A request that was waiting at a top-up
    has its money held in the older month, which both numbers include.

    A month has "ended" when a newer one exists, when its next top-up date has come (a stopped or $0 budget
    gets no newer one), or when the app is `deleted`.
    """
    rows = await session.execute(
        select(Budget, BudgetMonth)
        .join(BudgetMonth, BudgetMonth.budget_id == Budget.id)
        .where(Budget.app_id == app_id)
        .order_by(BudgetMonth.starts_on.desc(), BudgetMonth.id.desc())
    )
    months_of: dict[Budget, list[BudgetMonth]] = {}
    for budget, month in rows:
        months_of.setdefault(budget, []).append(month)

    shown = []
    companies = list(COMPANY_LABELS)
    for budget, months in sorted(months_of.items(), key=lambda item: companies.index(item[0].company)):
        current, *older = months
        held = sum(month.reserved for month in older)
        over = deleted or next_top_up_date(months[::-1]) <= today
        shown.append(
            {
                "company": budget.company,
                "monthly_amount": money_text(budget.monthly_amount),
                "alert_amount": money_text(budget.alert_amount),
                "left": money_text(month_left(current) + held),
                "reserved": money_text(current.reserved + held),
                "months": [
                    {
                        "starts_on": month.starts_on,
                        "added": money_text(month.added),
                        "spent": money_text(month.spent),
                        "ended": over or month is not current,
                    }
                    for month in months
                ],
            }
        )
    return shown


async def reserve_for_request(
    session: AsyncSession,
    *,
    app_id: int,
    model: ModelConfig,
    messages: list[dict[str, str]],
    max_tokens: int,
    settings: Settings,
    today: date,
) -> Reservation:
    """Lock the app's budget for this company, bring it up to date, check free money and reserve in one step."""
    budget = await session.scalar(
        select(Budget).where(Budget.app_id == app_id, Budget.company == model.company).with_for_update()
    )
    if budget is None:
        raise no_budget(model.company)

    budget_state = await bring_budget_up_to_date(session, budget, today)
    month = budget_state.current_month
    if month is None:
        raise no_budget(model.company)

    if _has_no_budget(budget, month):
        raise no_budget(model.company)

    needed = max_request_cost(model, messages, max_tokens, settings.price_list)
    free = month_left(month) - month.reserved
    if needed > free:
        if budget_state.stopped and budget.monthly_amount > 0 and free + budget.monthly_amount >= needed:
            month = await restart_stopped_budget(session, budget=budget, current_month=month, today=today)
        else:
            # A company that's marked down can't be chosen now, so it isn't suggested.
            down = await companies_down(session)
            others = [name for name in other_real_companies(settings, model.company) if not down.get(name)]
            raise over_budget(model.company, others)

    month.reserved = month.reserved + needed
    return Reservation(budget_month_id=month.id, reserved_amount=needed)


async def settle_request(
    session: AsyncSession,
    *,
    budget_month_id: int,
    reserved_amount: Decimal,
    cost: Decimal,
) -> None:
    """Charge the active price list's cost and release the reservation on the month the request started in.

    If newer budget months were created while this request was waiting, move the unused
    part of its reserve into every newer month's carried_over in the same transaction.
    """
    month = await session.scalar(
        select(BudgetMonth).where(BudgetMonth.id == budget_month_id).with_for_update()
    )
    if month is None:
        raise RuntimeError(f"Budget month {budget_month_id} vanished before settling.")
    month.spent = month.spent + cost
    month.reserved = month.reserved - reserved_amount

    unused = reserved_amount - cost
    if unused != 0:
        newer_months = (
            await session.scalars(
                select(BudgetMonth)
                .where(BudgetMonth.budget_id == month.budget_id, BudgetMonth.id > month.id)
                .order_by(BudgetMonth.id.asc())
                .with_for_update()
            )
        ).all()
        for newer_month in newer_months:
            newer_month.carried_over = newer_month.carried_over + unused
