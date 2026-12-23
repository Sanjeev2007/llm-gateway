"""part demo_cost

Revision ID: 0008_part_demo_cost
Revises: 0007_request_budget_fields
Create Date: 2026-12-22

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0008_part_demo_cost"
down_revision: str | None = "0007_request_budget_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("parts", sa.Column("demo_cost", sa.Numeric()))


def downgrade() -> None:
    op.drop_column("parts", "demo_cost")
