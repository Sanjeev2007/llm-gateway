"""Each app's budgets, and their months."""
from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, UniqueConstraint, false, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, HasDates


class Budget(HasDates, Base):
    """One monthly budget per app per provider."""

    __tablename__ = "budgets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id"), nullable=False)
    ai_provider_id: Mapped[int] = mapped_column(ForeignKey("ai_providers.id"), nullable=False)
    monthly_amount: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    alert_below_amount: Mapped[Decimal | None] = mapped_column(Numeric)

    __table_args__ = (UniqueConstraint("app_id", "ai_provider_id", name="one_budget_per_app_provider"),)


class BudgetMonth(HasDates, Base):
    """One month of a budget, starting on its top-up day. Past months stay visible.

    `created_at` is when that day began, also for a month that was added later because nobody used the budget.
    """

    __tablename__ = "budget_months"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    budget_id: Mapped[int] = mapped_column(ForeignKey("budgets.id"), nullable=False)
    month_starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    added_amount: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    # Carried-over and reserved are deliberate copies so checking a budget on every
    # request doesn't have to add up every old month or every waiting request.
    carried_over_amount: Mapped[Decimal] = mapped_column(Numeric, nullable=False, server_default=text("0"))
    spent_amount: Mapped[Decimal] = mapped_column(Numeric, nullable=False, server_default=text("0"))
    reserved_amount: Mapped[Decimal] = mapped_column(Numeric, nullable=False, server_default=text("0"))
    is_alert_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())

    __table_args__ = (UniqueConstraint("budget_id", "month_starts_on", name="one_month_per_budget_start"),)
