"""app names: only letters and numbers count

Revision ID: 0005_app_names
Revises: 0004_parts
Create Date: 2026-12-22

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0005_app_names"
down_revision: str | None = "0004_parts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SIMPLE_NAME = "regexp_replace(lower(name), '[^[:alnum:]]', '', 'g')"


def upgrade() -> None:
    op.drop_constraint("apps_name_key", "apps", type_="unique")
    op.create_index("one_app_per_simple_name", "apps", [sa.text(SIMPLE_NAME)], unique=True)
    op.create_check_constraint("app_name_allowed", "apps", f"{SIMPLE_NAME} NOT IN ('', 'invalid')")


def downgrade() -> None:
    op.drop_constraint("app_name_allowed", "apps", type_="check")
    op.drop_index("one_app_per_simple_name", table_name="apps")
    op.create_unique_constraint("apps_name_key", "apps", ["name"])
