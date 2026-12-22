"""requests

Revision ID: 0003_requests
Revises: 0002_companies_apps_keys
Create Date: 2026-12-22

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_requests"
down_revision: Union[str, None] = "0002_companies_apps_keys"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "requests",
        sa.Column("request_id", sa.Text(), primary_key=True),
        sa.Column("key_id", sa.Integer(), sa.ForeignKey("keys.id")),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("reply", sa.Text()),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('started', 'done', 'failed', 'refused')", name="known_request_status"),
    )
    op.create_index("requests_status", "requests", ["status"])
    op.create_index("requests_key_sent_at", "requests", ["key_id", "sent_at"])
    op.create_index("requests_sent_at", "requests", ["sent_at"])


def downgrade() -> None:
    op.drop_table("requests")
