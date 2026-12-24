"""gateway_keys in the new format, with a fingerprint that finds a key

Revision ID: 0015_gateway_keys
Revises: 0014_dashboard_users_logins
Create Date: 2026-12-24

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from table_rebuild import OLD, copy_rows, create_table, drop_old_tables, move_links, set_aside

# The gateway's own code, unlike in the other migrations: a copy of it here could make other fingerprints one day.
from app.core.key_lock import KeySecretError, check_secret, fingerprint_of, unlock_key

revision: str = "0015_gateway_keys"
down_revision: str | None = "0014_dashboard_users_logins"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    set_aside("keys")
    _add_fingerprints()
    create_table(
        "gateway_keys",
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id"), nullable=False),
        sa.Column("encrypted_key", sa.Text(), nullable=False),
        sa.Column("key_fingerprint", sa.Text()),
        sa.Column("is_cancelled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("key_fingerprint", name="one_key_per_fingerprint"),
    )
    op.create_index(
        "one_working_key_per_app",
        "gateway_keys",
        ["app_id"],
        unique=True,
        postgresql_where=sa.text("is_cancelled = false"),
    )
    copy_rows(
        "keys",
        "gateway_keys",
        {
            "id": "old.id",
            "app_id": "old.app_id",
            "encrypted_key": "old.key",
            "key_fingerprint": "old.key_fingerprint",
            "is_cancelled": "old.cancelled",
            # The app is given too, because the audit has an index on it and none on the key.
            "created_at": """coalesce(
                (
                    SELECT min("when") FROM audit_records
                    WHERE what = 'key created' AND app_id = old.app_id AND key_id = old.id
                ),
                now()
            )""",
        },
    )
    move_links("keys", "gateway_keys")
    drop_old_tables("keys")


def _add_fingerprints() -> None:
    """Give every old key its fingerprint, in a column of the old table, so that they're copied with the rest.

    A key that can't be unlocked gets none. Every text here names keys by their id only.
    """
    op.execute(f"ALTER TABLE {OLD}.keys ADD COLUMN key_fingerprint text")
    stored = op.get_bind().execute(sa.text(f"SELECT id, key FROM {OLD}.keys ORDER BY id")).all()
    if not stored:  # a new database, which may not have a secret yet
        return
    check_secret()

    ids: dict[str, int] = {}
    locked = []
    for key_id, encrypted_key in stored:
        try:
            fingerprint = fingerprint_of(unlock_key(encrypted_key))
        except KeySecretError:
            locked.append(key_id)
            continue
        # The database would refuse it too, but with the fingerprint in its message.
        if fingerprint in ids:
            raise RuntimeError(f"Keys {ids[fingerprint]} and {key_id} are the same key. Nothing was changed.")
        ids[fingerprint] = key_id
    if not ids:
        raise RuntimeError(
            f"None of the {len(stored)} keys can be unlocked, so GATEWAY_KEY_SECRET in .env isn't the secret"
            " they were locked with. Nothing was changed."
        )
    if locked:
        print(
            f"These keys can't be unlocked with GATEWAY_KEY_SECRET: {locked}. They got no fingerprint, so from now on"
            " they're refused for good, also if another secret is put in .env. If you didn't expect this, go back to"
            " the backup."
        )

    op.get_bind().execute(
        sa.text(
            f"""
            UPDATE {OLD}.keys SET key_fingerprint = made.fingerprint
            FROM unnest(CAST(:ids AS integer[]), CAST(:fingerprints AS text[])) AS made (id, fingerprint)
            WHERE keys.id = made.id
            """
        ),
        {"ids": list(ids.values()), "fingerprints": list(ids)},
    )


def downgrade() -> None:
    raise NotImplementedError("There's no way back from the new table format, other than the backup.")
