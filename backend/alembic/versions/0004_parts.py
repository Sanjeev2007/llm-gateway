"""parts

Revision ID: 0004_parts
Revises: 0003_requests
Create Date: 2026-12-22

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0004_parts"
down_revision: Union[str, None] = "0003_requests"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "parts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("request_id", sa.Text(), sa.ForeignKey("requests.request_id"), nullable=False),
        sa.Column("company", sa.Text(), sa.ForeignKey("companies.name"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("failed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("error", sa.Text()),
        sa.Column("model", sa.Text()),
        sa.Column("tokens_in", sa.Integer()),
        sa.Column("tokens_out", sa.Integer()),
        sa.Column("input_price", sa.Numeric()),
        sa.Column("output_price", sa.Numeric()),
        sa.Column("real_cost", sa.Numeric()),
    )
    op.create_index("parts_request", "parts", ["request_id"])


def downgrade() -> None:
    op.drop_table("parts")
