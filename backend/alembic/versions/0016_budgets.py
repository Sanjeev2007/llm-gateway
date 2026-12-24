"""budgets and budget_months in the new format

Revision ID: 0016_budgets
Revises: 0015_gateway_keys
Create Date: 2026-12-24

"""
from collections.abc import Sequence
from datetime import datetime

from alembic import op
import sqlalchemy as sa
from table_rebuild import OLD, copy_rows, create_table, drop_old_tables, move_links, set_aside

revision: str = "0016_budgets"
down_revision: str | None = "0015_gateway_keys"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    set_aside("budgets", "budget_months")
    _rebuild_budgets()
    _rebuild_months()
    drop_old_tables("budgets", "budget_months")


def _rebuild_budgets() -> None:
    create_table(
        "budgets",
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id"), nullable=False),
        sa.Column("ai_provider_id", sa.Integer(), sa.ForeignKey("ai_providers.id"), nullable=False),
        # Numeric without a size keeps every decimal.
        sa.Column("monthly_amount", sa.Numeric(), nullable=False),
        sa.Column("alert_below_amount", sa.Numeric()),
        sa.UniqueConstraint("app_id", "ai_provider_id", name="one_budget_per_app_provider"),
    )
    copy_rows(
        "budgets",
        "budgets",
        {
            "id": "old.id",
            "app_id": "old.app_id",
            "ai_provider_id": "(SELECT id FROM ai_providers WHERE name = old.company)",
            "monthly_amount": "old.monthly_amount",
            "alert_below_amount": "old.alert_amount",
            "created_at": "(SELECT created_at FROM apps WHERE id = old.app_id)",
        },
    )


def _rebuild_months() -> None:
    _add_day_starts()
    create_table(
        "budget_months",
        sa.Column("budget_id", sa.Integer(), sa.ForeignKey("budgets.id"), nullable=False),
        sa.Column("month_starts_on", sa.Date(), nullable=False),
        sa.Column("added_amount", sa.Numeric(), nullable=False),
        sa.Column("carried_over_amount", sa.Numeric(), nullable=False, server_default=sa.text("0")),
        sa.Column("spent_amount", sa.Numeric(), nullable=False, server_default=sa.text("0")),
        sa.Column("reserved_amount", sa.Numeric(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_alert_sent", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("budget_id", "month_starts_on", name="one_month_per_budget_start"),
    )
    copy_rows(
        "budget_months",
        "budget_months",
        {
            "id": "old.id",
            "budget_id": "old.budget_id",
            "month_starts_on": "old.starts_on",
            "added_amount": "old.added",
            "carried_over_amount": "old.carried_over",
            "spent_amount": "old.spent",
            "reserved_amount": "old.reserved",
            "is_alert_sent": "old.alert_sent",
            "created_at": "old.day_start",
        },
    )
    move_links("budget_months", "budget_months")


def _add_day_starts() -> None:
    """When each month's first day began on this computer's clock, in a column of the old table.

    Worked out here, as the gateway does it (day_start in top_ups.py): the database can be in another time zone.
    """
    op.execute(f"ALTER TABLE {OLD}.budget_months ADD COLUMN day_start timestamptz")
    days = op.get_bind().scalars(sa.text(f"SELECT DISTINCT starts_on FROM {OLD}.budget_months")).all()
    op.get_bind().execute(
        sa.text(
            f"""
            UPDATE {OLD}.budget_months SET day_start = known.day_start
            FROM unnest(CAST(:days AS date[]), CAST(:day_starts AS timestamptz[])) AS known (day, day_start)
            WHERE starts_on = known.day
            """
        ),
        {"days": days, "day_starts": [datetime(day.year, day.month, day.day).astimezone() for day in days]},
    )


def downgrade() -> None:
    raise NotImplementedError("There's no way back from the new table format, other than the backup.")
