"""audit_records

Revision ID: 0011_audit_records
Revises: 0010_logins
Create Date: 2026-12-23

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0011_audit_records"
down_revision: str | None = "0010_logins"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "audit_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("who", sa.Text()),
        sa.Column("what", sa.Text(), nullable=False),
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id")),
        sa.Column("company", sa.Text(), sa.ForeignKey("companies.name")),
        sa.Column("key_id", sa.Integer(), sa.ForeignKey("keys.id")),
        sa.Column("person", sa.Text()),
        sa.Column("developer_name", sa.Text()),
        sa.Column("developer_email", sa.Text()),
        sa.Column("from", sa.Text()),
        sa.Column("to", sa.Text()),
        sa.Column("when", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("audit_records_when", "audit_records", ["when"])
    op.create_index("audit_records_app", "audit_records", ["app_id"])
    op.create_index("audit_records_what", "audit_records", ["what"])
    op.execute(
        """
        CREATE FUNCTION refuse_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit records can''t be changed or deleted';
        END
        $$
        """
    )
    # Per statement, so it's refused even when no row matches. TRUNCATE stays possible: the tests empty tables with it.
    op.execute(
        """
        CREATE TRIGGER audit_records_stay BEFORE UPDATE OR DELETE ON audit_records
        FOR EACH STATEMENT EXECUTE FUNCTION refuse_audit_change()
        """
    )


def downgrade() -> None:
    op.drop_table("audit_records")
    op.execute("DROP FUNCTION refuse_audit_change()")
