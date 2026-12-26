"""Audit actions for a changed limit, a changed default model and a password set by email

Revision ID: 0019_phase_2_audit_actions
Revises: 0018_audit_records
Create Date: 2026-12-27

"""
from collections.abc import Sequence

from alembic import op

revision: str = "0019_phase_2_audit_actions"
down_revision: str | None = "0018_audit_records"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # AFTER keeps the database's order the same as that of ACTIONS in models/audit.py.
    for action, after in (
        ("password_reset", "password_changed"),
        ("limit_changed", "app_deleted"),
        ("default_model_changed", "limit_changed"),
    ):
        op.execute(f"ALTER TYPE audit_record_action ADD VALUE '{action}' AFTER '{after}'")


def downgrade() -> None:
    raise NotImplementedError("PostgreSQL can't take a value out of an enum: there's no way back other than the backup.")
