"""dashboard_users and logins in the new format

Revision ID: 0014_dashboard_users_logins
Revises: 0013_providers_apps_developers
Create Date: 2026-12-24

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from table_rebuild import copy_rows, create_table, drop_old_tables, set_aside

revision: str = "0014_dashboard_users_logins"
down_revision: str | None = "0013_providers_apps_developers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    set_aside("people", "logins")

    # An enum is called after its table and column. Making the table makes the enums too.
    create_table(
        "dashboard_users",
        sa.Column("username", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("role", sa.Enum("admin", "viewer", name="dashboard_user_role"), nullable=False),
        sa.Column(
            "status",
            sa.Enum("waiting", "approved", "rejected", "removed", name="dashboard_user_status"),
            nullable=False,
        ),
        sa.UniqueConstraint("username", name="one_user_per_exact_username"),
    )
    op.create_index("one_user_per_username", "dashboard_users", [sa.text("lower(username)")], unique=True)
    op.create_index("one_user_per_email", "dashboard_users", [sa.text("lower(email)")], unique=True)
    copy_rows(
        "people",
        "dashboard_users",
        {
            "id": "row_number() OVER (ORDER BY old.signed_up_at, old.username)",
            "username": "old.username",
            "email": "old.email",
            "password_hash": "old.password",
            "role": "old.role::dashboard_user_role",
            "status": "old.status::dashboard_user_status",
            "created_at": "old.signed_up_at",
        },
    )

    create_table(
        "logins",
        sa.Column("dashboard_user_id", sa.Integer(), sa.ForeignKey("dashboard_users.id"), nullable=False),
        sa.Column("cookie_secret", sa.Text(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("cookie_secret", name="one_login_per_cookie_secret"),
    )
    copy_rows(
        "logins",
        "logins",
        {
            "id": "row_number() OVER (ORDER BY old.logged_in_at, old.id)",
            "dashboard_user_id": "(SELECT id FROM dashboard_users WHERE username = old.person)",
            "cookie_secret": "old.id",
            "last_used_at": "old.last_used_at",
            "created_at": "old.logged_in_at",
        },
    )

    drop_old_tables("people", "logins")


def downgrade() -> None:
    raise NotImplementedError("There's no way back from the new table format, other than the backup.")
