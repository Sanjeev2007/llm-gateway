"""request reserved_amount and budget_month_id

Revision ID: 0007_request_budget_fields
Revises: 0006_budgets
Create Date: 2026-12-22

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0007_request_budget_fields"
down_revision: str | None = "0006_budgets"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("requests", sa.Column("reserved_amount", sa.Numeric()))
    op.add_column("requests", sa.Column("budget_month_id", sa.Integer(), sa.ForeignKey("budget_months.id")))


def downgrade() -> None:
    op.drop_column("requests", "budget_month_id")
    op.drop_column("requests", "reserved_amount")
