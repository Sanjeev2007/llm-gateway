"""audit_records in the new format, with ids instead of names

Revision ID: 0018_audit_records
Revises: 0017_requests
Create Date: 2026-12-25

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from table_rebuild import OLD, copy_rows, create_table, developers_in_audit, drop_old_tables, set_aside

revision: str = "0018_audit_records"
down_revision: str | None = "0017_requests"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The rule that refuses changes goes with the old table, and nothing here changes a row of it.
    set_aside("audit_records")

    create_table(
        "audit_records",
        sa.Column("done_by_id", sa.Integer(), sa.ForeignKey("dashboard_users.id")),
        sa.Column("done_to_id", sa.Integer(), sa.ForeignKey("dashboard_users.id")),
        sa.Column("developer_id", sa.Integer(), sa.ForeignKey("developers.id")),
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id")),
        sa.Column("ai_provider_id", sa.Integer(), sa.ForeignKey("ai_providers.id")),
        sa.Column("gateway_key_id", sa.Integer(), sa.ForeignKey("gateway_keys.id")),
        sa.Column(
            "action",
            sa.Enum(
                "person_approved", "person_rejected", "person_unblocked", "role_changed", "password_changed",
                "person_removed", "person_brought_back", "app_added", "app_renamed", "app_deleted", "key_created",
                "key_cancelled", "key_looked_at", "developer_added", "developer_removed", "developer_name_changed",
                "developer_email_changed", "monthly_amount_changed", "alert_level_changed", "provider_marked_down",
                "provider_marked_up", "provider_found_down", "fake_mode_changed", name="audit_record_action",
            ),
            nullable=False,
        ),
        sa.Column("old_value", sa.Text()),
        sa.Column("new_value", sa.Text()),
    )
    op.create_index("audit_records_created_at", "audit_records", ["created_at"])
    op.create_index("audit_records_done_to", "audit_records", ["done_to_id"])
    op.create_index("audit_records_app", "audit_records", ["app_id"])
    op.create_index("audit_records_action", "audit_records", ["action"])

    op.execute(
        "CREATE TEMPORARY TABLE developers_found ON COMMIT DROP AS "
        + developers_in_audit(f"{OLD}.audit_records", "developers")
    )
    op.execute("ALTER TABLE developers_found ADD PRIMARY KEY (audit_id)")
    copy_rows(
        "audit_records",
        "audit_records",
        {
            "id": "old.id",
            # Capitals don't count: whoever was "Mia" then can be "mia" today, and nobody else can have either.
            "done_by_id": "(SELECT id FROM dashboard_users WHERE lower(username) = lower(old.who))",
            "done_to_id": "(SELECT id FROM dashboard_users WHERE lower(username) = lower(old.person))",
            "developer_id": "(SELECT developer_id FROM developers_found WHERE audit_id = old.id)",
            "app_id": "old.app_id",
            "ai_provider_id": "(SELECT id FROM ai_providers WHERE name = old.company)",
            "gateway_key_id": "old.key_id",
            # "company marked down" is provider_marked_down. An action that isn't in the enum stops it here.
            "action": "replace(replace(old.what, 'company', 'provider'), ' ', '_')::audit_record_action",
            "old_value": 'old."from"',
            "new_value": 'old."to"',
            "created_at": 'old."when"',
        },
    )
    _check_that_everyone_was_found()
    op.execute(
        """
        CREATE TRIGGER audit_records_stay BEFORE UPDATE OR DELETE ON audit_records
        FOR EACH STATEMENT EXECUTE FUNCTION refuse_audit_change()
        """
    )
    drop_old_tables("audit_records")


def _check_that_everyone_was_found() -> None:
    lost = op.get_bind().scalars(
        sa.text(
            f"""
            SELECT id FROM {OLD}.audit_records AS old JOIN audit_records AS new USING (id)
            WHERE (old.who IS NOT NULL AND new.done_by_id IS NULL)
                OR (old.person IS NOT NULL AND new.done_to_id IS NULL)
                OR (coalesce(old.developer_email, old.developer_name) IS NOT NULL AND new.developer_id IS NULL)
            ORDER BY id
            """
        )
    ).all()
    if lost:
        raise RuntimeError(
            f"These audit records name someone who isn't in the database: {lost}. Nothing was changed."
        )


def downgrade() -> None:
    raise NotImplementedError("There's no way back from the new table format, other than the backup.")
