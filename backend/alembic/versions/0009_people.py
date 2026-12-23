"""people

Revision ID: 0009_people
Revises: 0008_part_demo_cost
Create Date: 2026-12-23

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0009_people"
down_revision: str | None = "0008_part_demo_cost"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "people",
        sa.Column("username", sa.Text(), primary_key=True),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("password", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("signed_up_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('admin', 'viewer')", name="known_person_role"),
        sa.CheckConstraint("status IN ('waiting', 'approved', 'rejected', 'removed')", name="known_person_status"),
    )
    op.create_index("one_person_per_username", "people", [sa.text("lower(username)")], unique=True)
    op.create_index("one_person_per_email", "people", [sa.text("lower(email)")], unique=True)


def downgrade() -> None:
    op.drop_table("people")
