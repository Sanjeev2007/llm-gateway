"""requests and request_attempts in the new format

Revision ID: 0017_requests
Revises: 0016_budgets
Create Date: 2026-12-24

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from table_rebuild import copy_rows, create_table, drop_old_tables, set_aside

revision: str = "0017_requests"
down_revision: str | None = "0016_budgets"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    set_aside("requests", "parts")

    create_table(
        "requests",
        sa.Column("gateway_key_id", sa.Integer(), sa.ForeignKey("gateway_keys.id")),
        sa.Column("budget_month_id", sa.Integer(), sa.ForeignKey("budget_months.id")),
        sa.Column("request_code", sa.Text(), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("reply", sa.Text()),
        # Numeric without a size keeps every decimal.
        sa.Column("reserved_amount", sa.Numeric()),
        sa.Column("replied_at", sa.DateTime(timezone=True)),
        sa.Column(
            "status", sa.Enum("started", "done", "failed", "refused", name="request_status"), nullable=False
        ),
        sa.Column("status_reason", sa.Text()),
        sa.UniqueConstraint("request_code", name="one_request_per_code"),
    )
    op.create_index("requests_status", "requests", ["status"])
    op.create_index("requests_key_created_at", "requests", ["gateway_key_id", "created_at"])
    op.create_index("requests_created_at", "requests", ["created_at"])
    copy_rows(
        "requests",
        "requests",
        {
            # In the order of the Requests list, so that ids and times go the same way.
            "id": "row_number() OVER (ORDER BY old.sent_at, old.request_id)",
            "gateway_key_id": "old.key_id",
            "budget_month_id": "old.budget_month_id",
            "request_code": "old.request_id",
            "prompt": "old.prompt",
            "reply": "old.reply",
            "reserved_amount": "old.reserved_amount",
            "replied_at": "old.received_at",
            "status": "old.status::request_status",
            "status_reason": "old.reason",
            "created_at": "old.sent_at",
        },
    )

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
        sa.Column("error_message", sa.Text()),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("is_failed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("request_attempts_request", "request_attempts", ["request_id"])
    op.create_index("request_attempts_created_at", "request_attempts", ["created_at"])
    copy_rows(
        "parts",
        "request_attempts",
        {
            "id": "old.id",
            "request_id": "(SELECT id FROM requests WHERE request_code = old.request_id)",
            "ai_provider_id": "(SELECT id FROM ai_providers WHERE name = old.company)",
            "model_name": "old.model",
            "input_tokens": "old.tokens_in",
            "output_tokens": "old.tokens_out",
            "input_price_per_million": "old.input_price",
            "output_price_per_million": "old.output_price",
            "real_cost": "old.real_cost",
            "demo_cost": "old.demo_cost",
            "error_message": "old.error",
            "ended_at": "old.ended_at",
            "is_failed": "old.failed",
            "created_at": "old.started_at",
        },
    )

    drop_old_tables("requests", "parts")


def downgrade() -> None:
    raise NotImplementedError("There's no way back from the new table format, other than the backup.")
