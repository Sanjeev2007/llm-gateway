"""developers, developer_app and the apps' limits

Revision ID: 0012_developers_and_app_limits
Revises: 0011_audit_records
Create Date: 2026-12-23

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0012_developers_and_app_limits"
down_revision: str | None = "0011_audit_records"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The defaults also fill in the apps that are already there.
    op.add_column("apps", sa.Column("requests_per_minute", sa.Integer(), nullable=False, server_default="60"))
    op.add_column("apps", sa.Column("tokens_per_minute", sa.Integer(), nullable=False, server_default="60000"))
    op.add_column("apps", sa.Column("max_running", sa.Integer(), nullable=False, server_default="5"))
    op.create_check_constraint(
        "app_limits_above_zero", "apps", "requests_per_minute > 0 AND tokens_per_minute > 0 AND max_running > 0"
    )
    op.create_table(
        "developers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
    )
    op.create_index("one_developer_per_email", "developers", [sa.text("lower(email)")], unique=True)
    op.create_table(
        "developer_app",
        sa.Column("developer_id", sa.Integer(), sa.ForeignKey("developers.id"), primary_key=True),
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id"), primary_key=True),
    )


def downgrade() -> None:
    op.drop_table("developer_app")
    op.drop_table("developers")
    op.drop_constraint("app_limits_above_zero", "apps", type_="check")
    op.drop_column("apps", "max_running")
    op.drop_column("apps", "tokens_per_minute")
    op.drop_column("apps", "requests_per_minute")
