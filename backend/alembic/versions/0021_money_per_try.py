"""Each try holds its own money: reserved_amount and budget_month_id move from requests to request_attempts

Until now a request had at most one try, so each amount has exactly one place to go.

Revision ID: 0021_money_per_try
Revises: 0020_failure_kind
Create Date: 2026-12-27

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from table_rebuild import OLD, copy_rows, create_table, drop_old_tables, set_aside

revision: str = "0021_money_per_try"
down_revision: str | None = "0020_failure_kind"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KEPT_ON_REQUESTS = (
    "id", "gateway_key_id", "request_code", "prompt", "reply", "replied_at", "status", "status_reason", "created_at",
    "modified_at",
)
KEPT_ON_ATTEMPTS = (
    "id", "request_id", "ai_provider_id", "model_name", "input_tokens", "output_tokens", "input_price_per_million",
    "output_price_per_million", "real_cost", "demo_cost", "failure_kind", "error_message", "ended_at", "is_failed",
    "created_at", "modified_at",
)


def upgrade() -> None:
    _stop_if_money_has_no_single_try()
    set_aside("requests", "request_attempts")
    _rebuild_requests()
    _rebuild_attempts()
    drop_old_tables("requests", "request_attempts")


def _stop_if_money_has_no_single_try() -> None:
    homeless = op.get_bind().scalars(
        sa.text(
            """
            SELECT id FROM requests WHERE (reserved_amount IS NOT NULL OR budget_month_id IS NOT NULL)
                AND (SELECT count(*) FROM request_attempts WHERE request_id = requests.id) <> 1 ORDER BY id
            """
        )
    ).all()
    if homeless:
        raise RuntimeError(f"These requests hold money but don't have exactly one try: {homeless}. Nothing was changed.")


def _rebuild_requests() -> None:
    create_table(
        "requests",
        sa.Column("gateway_key_id", sa.Integer(), sa.ForeignKey("gateway_keys.id")),
        sa.Column("request_code", sa.Text(), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("reply", sa.Text()),
        sa.Column("replied_at", sa.DateTime(timezone=True)),
        sa.Column("status", postgresql.ENUM(name="request_status", create_type=False), nullable=False),
        sa.Column("status_reason", sa.Text()),
        sa.UniqueConstraint("request_code", name="one_request_per_code"),
    )
    op.create_index("requests_status", "requests", ["status"])
    op.create_index("requests_key_created_at", "requests", ["gateway_key_id", "created_at"])
    op.create_index("requests_created_at", "requests", ["created_at"])
    copy_rows("requests", "requests", {column: f"old.{column}" for column in KEPT_ON_REQUESTS})


def _rebuild_attempts() -> None:
    create_table(
        "request_attempts",
        sa.Column("request_id", sa.Integer(), sa.ForeignKey("requests.id"), nullable=False),
        sa.Column("ai_provider_id", sa.Integer(), sa.ForeignKey("ai_providers.id"), nullable=False),
        sa.Column("budget_month_id", sa.Integer(), sa.ForeignKey("budget_months.id")),
        sa.Column("model_name", sa.Text()),
        sa.Column("input_tokens", sa.Integer()),
        sa.Column("output_tokens", sa.Integer()),
        sa.Column("input_price_per_million", sa.Numeric()),
        sa.Column("output_price_per_million", sa.Numeric()),
        sa.Column("reserved_amount", sa.Numeric()),
        sa.Column("real_cost", sa.Numeric()),
        sa.Column("demo_cost", sa.Numeric()),
        sa.Column("failure_kind", postgresql.ENUM(name="request_attempt_failure_kind", create_type=False)),
        sa.Column("error_message", sa.Text()),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("is_failed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("request_attempts_request", "request_attempts", ["request_id"])
    op.create_index("request_attempts_created_at", "request_attempts", ["created_at"])
    op.create_index("request_attempts_budget_month", "request_attempts", ["budget_month_id", "request_id"])
    from_its_request = f"(SELECT {{}} FROM {OLD}.requests WHERE id = old.request_id)"
    copy_rows(
        "request_attempts",
        "request_attempts",
        {column: f"old.{column}" for column in KEPT_ON_ATTEMPTS}
        | {column: from_its_request.format(column) for column in ("budget_month_id", "reserved_amount")},
    )


def downgrade() -> None:
    raise NotImplementedError("There's no way back from these tables, other than the backup.")
