"""The steps that every migration from 0013 on uses to give a table its new format, keeping its rows.

PostgreSQL adds new columns only at the end. So the old table is set aside, a new one is made under the new name,
and the rows are copied over. All of it is in the migration's one transaction: if a step fails, nothing changed.

In a migration, in this order:
    set_aside("keys")
    create_table("gateway_keys", ...), and its indexes
    copy_rows("keys", "gateway_keys", {...})
    move_links("keys", "gateway_keys")
    drop_old_tables("keys")

Migrations that are already written use these, so a change here must keep them working.
"""
from alembic import op
import sqlalchemy as sa

# Old tables wait in a schema of their own, where the names of their indexes and counters can't clash with the new ones.
OLD = "old_tables"


def set_aside(*tables: str) -> None:
    op.execute(f"CREATE SCHEMA {OLD}")
    for table in tables:
        op.execute(f"ALTER TABLE {table} SET SCHEMA {OLD}")


def create_table(name: str, *columns: sa.schema.SchemaItem) -> None:
    """A table with these columns between the ones every table has: `id` first, the two dates last."""
    op.create_table(
        name,
        sa.Column("id", sa.Integer(), primary_key=True),
        *columns,
        # The gateway sends its own clock's time. The default is for rows typed by hand.
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("modified_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.execute(
        f"CREATE TRIGGER set_modified_at BEFORE INSERT OR UPDATE ON {name}"
        " FOR EACH ROW EXECUTE FUNCTION set_modified_at()"
    )


def copy_rows(old: str, new: str, columns: dict[str, str]) -> None:
    """Fill the new table from the old one: `columns` has the SQL for each new column, with the old row as `old`.

    Stops the migration if a row is missing. Then moves the counter for new ids past the highest one.
    """
    # Otherwise the new table's trigger would set a copied `modified_at` back to `created_at`.
    if "modified_at" in columns:
        op.execute(f"ALTER TABLE {new} DISABLE TRIGGER set_modified_at")
    op.execute(f"INSERT INTO {new} ({', '.join(columns)}) SELECT {', '.join(columns.values())} FROM {OLD}.{old} AS old")
    if "modified_at" in columns:
        op.execute(f"ALTER TABLE {new} ENABLE TRIGGER set_modified_at")

    before, after = (
        op.get_bind().scalar(sa.text(f"SELECT count(*) FROM {table}")) for table in (f"{OLD}.{old}", new)
    )
    if after != before:
        raise RuntimeError(f"{old} has {before} rows, but {after} were copied to {new}. Nothing was changed.")

    # In an empty table the first id is still to come, so the counter stays before 1.
    op.execute(
        f"SELECT setval(pg_get_serial_sequence('{new}', 'id'), coalesce(max(id), 1), max(id) IS NOT NULL) FROM {new}"
    )


def move_links(old: str, new: str) -> None:
    """Point the foreign keys of all tables that weren't set aside at the new table, at the column of the same name."""
    links = op.get_bind().execute(
        sa.text(
            f"""
            SELECT conrelid::regclass::text, conname::text, pg_get_constraintdef(oid) FROM pg_constraint
            WHERE contype = 'f' AND confrelid = '{OLD}.{old}'::regclass AND connamespace <> '{OLD}'::regnamespace
            """
        )
    )
    for table, name, rule in links.all():
        rule = rule.replace(f"REFERENCES {OLD}.{old}(", f"REFERENCES {new}(")
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT {name}, ADD CONSTRAINT {name} {rule}")


def drop_old_tables(*tables: str) -> None:
    """Without CASCADE, so that it fails if anything still hangs on them or was forgotten."""
    op.execute(f"DROP TABLE {', '.join(f'{OLD}.{table}' for table in tables)}")
    op.execute(f"DROP SCHEMA {OLD}")


def developers_in_audit(audit: str, developers: str) -> str:
    """A query for who each audit record about a developer means today: (audit_id, developer_id).

    A record in the old format has the email from then. It's followed through every later "developer email changed".
    `developer_id` is empty for someone who isn't in the database any more.
    """
    return f"""
        WITH RECURSIVE emails AS (
            SELECT id AS audit_id, id AS changed_in,
                CASE what WHEN 'developer email changed' THEN "to" ELSE developer_email END AS email
            FROM {audit} WHERE developer_email IS NOT NULL
        UNION ALL
            -- Someone else changed to this email: whoever had it was gone by then, so there's no email to follow.
            SELECT emails.audit_id, next.id, CASE WHEN lower(next."from") = lower(emails.email) THEN next."to" END
            FROM emails CROSS JOIN LATERAL (
                SELECT id, "from", "to" FROM {audit}
                WHERE what = 'developer email changed' AND id > emails.changed_in
                    AND lower(emails.email) IN (lower("from"), lower("to"))
                ORDER BY id LIMIT 1
            ) AS next
        ), today AS (
            SELECT DISTINCT ON (audit_id) audit_id, email FROM emails ORDER BY audit_id, changed_in DESC
        )
        SELECT today.audit_id, developers.id AS developer_id
        FROM today LEFT JOIN {developers} AS developers ON lower(developers.email) = lower(today.email)
    """
