"""request_attempts.failure_kind: what kind of failure ended a try

Old failed attempts stay empty: their kind isn't known.

Revision ID: 0020_failure_kind
Revises: 0019_phase_2_audit_actions
Create Date: 2026-12-27

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from table_rebuild import copy_rows, create_table, drop_old_tables, set_aside

revision: str = "0020_failure_kind"
down_revision: str | None = "0019_phase_2_audit_actions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KINDS = ("hiccup", "too_fast", "out_of_money", "written_wrong", "silent", "key_refused")
KEPT = (
    "id", "request_id", "ai_provider_id", "model_name", "input_tokens", "output_tokens", "input_price_per_million",
    "output_price_per_million", "real_cost", "demo_cost", "error_message", "ended_at", "is_failed", "created_at",
    "modified_at",
)


def upgrade() -> None:
    set_aside("request_attempts")
    create_table(
        "request_attempts",
        sa.Column("request_id", sa.Integer(), sa.ForeignKey("requests.id"), nullable=False),
        sa.Column("ai_provider_id", sa.Integer(), sa.ForeignKey("ai_providers.id"), nullable=False),
        sa.Column("model_name", sa.Text()),
        sa.Column("input_tokens", sa.Integer()),
        sa.Column("output_tokens", sa.Integer()),
        sa.Column("input_price_per_million", sa.Numeric()),
        sa.Column("output_price_per_million", sa.Numeric()),
        sa.Column("real_cost", sa.Numeric()),
        sa.Column("demo_cost", sa.Numeric()),
        sa.Column("failure_kind", sa.Enum(*KINDS, name="request_attempt_failure_kind")),
        sa.Column("error_message", sa.Text()),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("is_failed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("request_attempts_request", "request_attempts", ["request_id"])
    op.create_index("request_attempts_created_at", "request_attempts", ["created_at"])
    copy_rows("request_attempts", "request_attempts", {column: f"old.{column}" for column in KEPT})
    drop_old_tables("request_attempts")


def downgrade() -> None:
    raise NotImplementedError("There's no way back from this table, other than the backup.")
