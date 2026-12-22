"""budgets and budget_months

Revision ID: 0006_budgets
Revises: 0005_app_names
Create Date: 2026-12-22

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0006_budgets"
down_revision: str | None = "0005_app_names"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "budgets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id"), nullable=False),
        sa.Column("company", sa.Text(), sa.ForeignKey("companies.name"), nullable=False),
        sa.Column("monthly_amount", sa.Numeric(), nullable=False),
        sa.Column("alert_amount", sa.Numeric()),
        sa.UniqueConstraint("app_id", "company", name="one_budget_per_app_company"),
    )
    op.create_table(
        "budget_months",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("budget_id", sa.Integer(), sa.ForeignKey("budgets.id"), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("added", sa.Numeric(), nullable=False),
        sa.Column("carried_over", sa.Numeric(), nullable=False, server_default=sa.text("0")),
        sa.Column("spent", sa.Numeric(), nullable=False, server_default=sa.text("0")),
        sa.Column("reserved", sa.Numeric(), nullable=False, server_default=sa.text("0")),
        sa.Column("alert_sent", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("budget_id", "starts_on", name="one_month_per_budget_start"),
    )


def downgrade() -> None:
    op.drop_table("budget_months")
    op.drop_table("budgets")
