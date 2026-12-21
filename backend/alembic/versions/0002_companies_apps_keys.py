"""companies, apps, keys

Revision ID: 0002_companies_apps_keys
Revises: 0001_initial_empty
Create Date: 2026-12-21

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_companies_apps_keys"
down_revision: Union[str, None] = "0001_initial_empty"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("name", sa.Text(), primary_key=True),
        sa.Column("is_down", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "apps",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        sa.Column("deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "keys",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id"), nullable=False),
        sa.Column("cancelled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index(
        "one_working_key_per_app",
        "keys",
        ["app_id"],
        unique=True,
        postgresql_where=sa.text("cancelled = false"),
    )


def downgrade() -> None:
    op.drop_index("one_working_key_per_app", table_name="keys")
    op.drop_table("keys")
    op.drop_table("apps")
    op.drop_table("companies")
