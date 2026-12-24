"""Each app's budgets, and their months."""
from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, UniqueConstraint, false, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Budget(Base):
    """One monthly budget per app per provider."""

    __tablename__ = "budgets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id"), nullable=False)
    company: Mapped[str] = mapped_column(ForeignKey("ai_providers.name"), nullable=False)
    monthly_amount: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    alert_amount: Mapped[Decimal | None] = mapped_column(Numeric)

    __table_args__ = (UniqueConstraint("app_id", "company", name="one_budget_per_app_company"),)


class BudgetMonth(Base):
    """One month of a budget, starting on its top-up day. Past months stay visible."""

    __tablename__ = "budget_months"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    budget_id: Mapped[int] = mapped_column(ForeignKey("budgets.id"), nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    added: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    # Carried-over and reserved are deliberate copies so checking a budget on every
    # request doesn't have to add up every old month or every waiting request.
    carried_over: Mapped[Decimal] = mapped_column(Numeric, nullable=False, server_default=text("0"))
    spent: Mapped[Decimal] = mapped_column(Numeric, nullable=False, server_default=text("0"))
    reserved: Mapped[Decimal] = mapped_column(Numeric, nullable=False, server_default=text("0"))
    alert_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())

    __table_args__ = (UniqueConstraint("budget_id", "starts_on", name="one_month_per_budget_start"),)
