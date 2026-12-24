"""ai_providers, apps, developers and app_developers in the new format, and the rule that sets modified_at

Revision ID: 0013_providers_apps_developers
Revises: 0012_developers_and_app_limits
Create Date: 2026-12-24

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from table_rebuild import OLD, copy_rows, create_table, developers_in_audit, drop_old_tables, move_links, set_aside

revision: str = "0013_providers_apps_developers"
down_revision: str | None = "0012_developers_and_app_limits"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SIMPLE_NAME = "regexp_replace(lower(name), '[^[:alnum:]]', '', 'g')"


def upgrade() -> None:
    # clock_timestamp() and not now(), which is when the transaction began: that can be before the row was created.
    op.execute(
        """
        CREATE FUNCTION set_modified_at() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'INSERT' THEN
                NEW.modified_at = NEW.created_at;
            ELSE
                NEW.modified_at = clock_timestamp();
            END IF;
            RETURN NEW;
        END
        $$
        """
    )
    set_aside("companies", "apps", "developers", "developer_app")
    _rebuild_providers()
    _rebuild_apps()
    _rebuild_developers()
    drop_old_tables("companies", "apps", "developers", "developer_app")


def _rebuild_providers() -> None:
    create_table(
        "ai_providers",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("is_down", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("name", name="one_provider_per_name"),
    )
    copy_rows(
        "companies",
        "ai_providers",
        {
            # When each was added isn't known, so they're numbered by name.
            "id": "row_number() OVER (ORDER BY old.name)",
            "name": "old.name",
            "is_down": "old.is_down",
            "created_at": "now()",
        },
    )
    move_links("companies", "ai_providers")


def _rebuild_apps() -> None:
    create_table(
        "apps",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("max_requests_per_minute", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("max_tokens_per_minute", sa.Integer(), nullable=False, server_default="60000"),
        sa.Column("max_running_requests", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.CheckConstraint(f"{SIMPLE_NAME} NOT IN ('', 'invalid')", name="app_name_allowed"),
        sa.CheckConstraint(
            "max_requests_per_minute > 0 AND max_tokens_per_minute > 0 AND max_running_requests > 0",
            name="app_limits_above_zero",
        ),
    )
    op.create_index("one_app_per_simple_name", "apps", [sa.text(SIMPLE_NAME)], unique=True)
    copy_rows(
        "apps",
        "apps",
        {
            "id": "old.id",
            "name": "old.name",
            "max_requests_per_minute": "old.requests_per_minute",
            "max_tokens_per_minute": "old.tokens_per_minute",
            "max_running_requests": "old.max_running",
            "is_deleted": "old.deleted",
            "created_at": """coalesce(
                (SELECT min("when") FROM audit_records WHERE what = 'app added' AND app_id = old.id), now()
            )""",
        },
    )
    move_links("apps", "apps")


def _rebuild_developers() -> None:
    """The developers, and who is on which app. When each was added is only in the audit."""
    op.execute(
        f"""
        CREATE TEMPORARY TABLE developer_added ON COMMIT DROP AS
        SELECT found.developer_id, record.app_id, record."when" AS added_at
        FROM ({developers_in_audit("audit_records", f"{OLD}.developers")}) AS found
        JOIN audit_records AS record ON record.id = found.audit_id
        WHERE record.what = 'developer added'
        """
    )

    create_table(
        "developers",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
    )
    op.create_index("one_developer_per_email", "developers", [sa.text("lower(email)")], unique=True)
    copy_rows(
        "developers",
        "developers",
        {
            "id": "old.id",
            "name": "old.name",
            "email": "old.email",
            "created_at": "coalesce((SELECT min(added_at) FROM developer_added WHERE developer_id = old.id), now())",
        },
    )

    create_table(
        "app_developers",
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id"), nullable=False),
        sa.Column("developer_id", sa.Integer(), sa.ForeignKey("developers.id"), nullable=False),
        sa.UniqueConstraint("app_id", "developer_id", name="developer_once_per_app"),
    )
    # The latest, because someone can be taken off an app and added again.
    added_at = """coalesce(
        (SELECT max(added_at) FROM developer_added WHERE developer_id = old.developer_id AND app_id = old.app_id), now()
    )"""
    copy_rows(
        "developer_app",
        "app_developers",
        {
            "id": f"row_number() OVER (ORDER BY {added_at}, old.app_id, old.developer_id)",
            "app_id": "old.app_id",
            "developer_id": "old.developer_id",
            "created_at": added_at,
        },
    )


def downgrade() -> None:
    raise NotImplementedError("There's no way back from the new table format, other than the backup.")
