"""apps.default_model_name: the model of a request that names none

All apps of today get gpt-6-luna. The column stands with the app's own data, so the table is built again.

Revision ID: 0023_default_model
Revises: 0022_request_checks
Create Date: 2026-12-27

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from table_rebuild import copy_rows, create_table, drop_old_tables, move_links, set_aside

revision: str = "0023_default_model"
down_revision: str | None = "0022_request_checks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SIMPLE_NAME = "regexp_replace(lower(name), '[^[:alnum:]]', '', 'g')"
FIRST_DEFAULT = "gpt-6-luna"
KEPT = (
    "id", "name", "max_requests_per_minute", "max_tokens_per_minute", "max_running_requests", "is_deleted",
    "created_at", "modified_at",
)


def upgrade() -> None:
    set_aside("apps")
    create_table(
        "apps",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("max_requests_per_minute", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("max_tokens_per_minute", sa.Integer(), nullable=False, server_default="60000"),
        sa.Column("max_running_requests", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("default_model_name", sa.Text(), nullable=False, server_default=FIRST_DEFAULT),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.CheckConstraint(f"{SIMPLE_NAME} NOT IN ('', 'invalid')", name="app_name_allowed"),
        sa.CheckConstraint(
            "max_requests_per_minute > 0 AND max_tokens_per_minute > 0 AND max_running_requests > 0",
            name="app_limits_above_zero",
        ),
    )
    op.create_index("one_app_per_simple_name", "apps", [sa.text(SIMPLE_NAME)], unique=True)
    columns = {column: f"old.{column}" for column in KEPT}
    copy_rows("apps", "apps", columns | {"default_model_name": f"'{FIRST_DEFAULT}'"})
    move_links("apps", "apps")
    drop_old_tables("apps")


def downgrade() -> None:
    raise NotImplementedError("There's no way back from this table, other than the backup.")
