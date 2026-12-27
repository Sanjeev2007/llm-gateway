"""The checks of each request: a new table, request_checks

Requests from before have none.

Revision ID: 0022_request_checks
Revises: 0021_money_per_try
Create Date: 2026-12-27

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from table_rebuild import create_table

revision: str = "0022_request_checks"
down_revision: str | None = "0021_money_per_try"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    create_table(
        "request_checks",
        sa.Column("request_id", sa.Integer(), sa.ForeignKey("requests.id"), nullable=False),
        sa.Column("request_attempt_id", sa.Integer(), sa.ForeignKey("request_attempts.id")),
        sa.Column("name", sa.Enum("key", "limits", "reserve", "settle", name="request_check_name"), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_passed", sa.Boolean(), nullable=False),
    )
    op.create_index("request_checks_request", "request_checks", ["request_id"])
    # Or every deleted try makes PostgreSQL read all the checks, to see that none still points at it.
    op.create_index("request_checks_request_attempt", "request_checks", ["request_attempt_id"])


def downgrade() -> None:
    raise NotImplementedError("There's no way back from this table, other than the backup.")
