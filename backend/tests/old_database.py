"""A filled database in the old format, as migration 0012 left it: what the migrations after it start from.

Its rows are awkward on purpose: gaps in the ids, special characters, names and emails that changed, and things the
audit doesn't know. Every row that the tests look at is written out here, so that they can compare it by hand.
"""
from cryptography.fernet import Fernet
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

LAST_OLD_MIGRATION = "0012_developers_and_app_limits"
KEY_SECRET = Fernet.generate_key().decode()

COMPANIES = "INSERT INTO companies (name, is_down) VALUES ('openai', false), ('northwind', false), ('anthropic', true)"

APPS = """
    INSERT INTO apps (id, name, deleted, requests_per_minute, tokens_per_minute, max_running) VALUES
        (2, 'Survey chat', false, 60, 60000, 5),
        (5, 'Old: "pilot" (50%)', true, 1, 2147483647, 7),
        (9, 'Café & Söhne''s {bot}', false, 10, 2000, 1)
"""

# 3 and 4 have the same name. 4 has the email that was 3's first one. 8 and 12 aren't in the audit as added.
DEVELOPERS = """
    INSERT INTO developers (id, name, email) VALUES
        (3, 'Sam', 'Sam.New@Example.com'),
        (4, 'Sam', 'sam@example.com'),
        (7, 'Zoë O''Neil', 'zoe@example.com'),
        (8, 'Lea', 'lea@example.com'),
        (12, 'Ann', 'ann@example.com')
"""

# Nobody is on the deleted app 5, and 12 is on no app.
DEVELOPER_APP = "INSERT INTO developer_app (developer_id, app_id) VALUES (3, 2), (3, 9), (4, 2), (7, 2), (8, 9)"

# The audit doesn't know when 6 and 7 were made.
KEYS = """
    INSERT INTO keys (id, key, app_id, cancelled) VALUES
        (1, :first, 2, true), (4, :second, 2, false), (6, :third, 5, true), (7, :fourth, 9, false)
"""

# 5 is the deleted app's. The apps have no budget at the other providers.
BUDGETS = """
    INSERT INTO budgets (id, app_id, company, monthly_amount, alert_amount) VALUES
        (1, 2, 'openai', 50, 10.50), (2, 2, 'northwind', 0, NULL), (5, 9, 'anthropic', 19.99, 0),
        (6, 5, 'openai', 0.000000000000000000001, 5)
"""

# 6 spent more than it had, while a request still holds money. 4 is older than 1, but was added later.
BUDGET_MONTHS = """
    INSERT INTO budget_months (id, budget_id, starts_on, added, carried_over, spent, reserved, alert_sent) VALUES
        (1, 1, '2026-11-30', 50, 0, 12.3456789, 0, false),
        (2, 1, '2026-12-30', 50, 37.6543211, 0.0000008, 0.25, true),
        (4, 1, '2026-07-31', 50, 0.10, 49.999999999999999, 0, true),
        (6, 5, '2026-12-15', 19.99, 0, 25.000000223456789, 0.1, false),
        (9, 6, '2026-08-01', 1000000, -0.5, 0, 0, false)
"""

PEOPLE = """
    INSERT INTO people (username, email, password, role, status, signed_up_at) VALUES
        ('Raj', 'raj@example.com', 'hash of Raj', 'admin', 'approved', '2026-12-01 09:00+00'),
        ('mia', 'Mia@Example.com', 'hash of mia', 'viewer', 'approved', '2026-12-02 09:00+00'),
        ('a/b?c "d"', 'odd@example.com', 'hash of odd', 'viewer', 'waiting', '2026-12-03 09:00+00'),
        ('Eve', 'eve@example.com', 'hash of Eve', 'viewer', 'rejected', '2026-12-02 08:00+00'),
        ('Tom', 'tom@example.com', 'hash of Tom', 'viewer', 'removed', '2026-12-04 09:00+00')
"""

LOGINS = """
    INSERT INTO logins (id, person, logged_in_at, last_used_at) VALUES
        ('cookie-1', 'Raj', '2026-12-20 09:00+00', '2026-12-20 10:00+00'),
        ('cookie-2', 'Raj', '2026-12-19 09:00+00', '2026-12-20 11:00+00'),
        ('cookie-3', 'mia', '2026-12-20 09:30+00', '2026-12-20 09:30+00')
"""

REQUESTS = """
    INSERT INTO requests
        (request_id, key_id, status, reason, prompt, reply, reserved_amount, budget_month_id, sent_at, received_at)
    VALUES
        ('survey-chat_20261220_090000_aaaa', 1, 'done', NULL, 'Hi 100% "you"', 'Grüße', 0.5, 1,
            '2026-12-20 09:00+00', '2026-12-20 09:00:02+00'),
        ('survey-chat_20261221_090000_bbbb', 4, 'failed', 'OpenAI didn''t answer', 'Hi', NULL, 0.25, 2,
            '2026-12-21 09:00+00', NULL),
        ('invalid_20261219_090000_cccc', NULL, 'refused', 'invalid key', 'Hi', NULL, NULL, NULL,
            '2026-12-19 09:00+00', NULL),
        ('cafe_20261221_090000_dddd', 7, 'started', NULL, 'Hi', NULL, 0.1, 6, '2026-12-21 09:00+00', NULL)
"""

# 3 and 8 are tries for the same request.
PARTS = """
    INSERT INTO parts
        (id, request_id, company, started_at, ended_at, failed, error, model, tokens_in, tokens_out,
         input_price, output_price, real_cost, demo_cost)
    VALUES
        (1, 'survey-chat_20261220_090000_aaaa', 'openai', '2026-12-20 09:00:01+00', '2026-12-20 09:00:02+00',
            false, NULL, 'gpt-6-luna', 12, 34, 0.10, 0.50, 0.0000182, 0.0091),
        (3, 'survey-chat_20261221_090000_bbbb', 'openai', '2026-12-21 09:00:01+00', '2026-12-21 09:00:09+00',
            true, 'timed out', NULL, NULL, NULL, NULL, NULL, NULL, NULL),
        (4, 'cafe_20261221_090000_dddd', 'anthropic', '2026-12-21 09:00:01+00', NULL,
            false, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
        (8, 'survey-chat_20261221_090000_bbbb', 'anthropic', '2026-12-21 09:00:09+00', '2026-12-21 09:00:09.000001+00',
            false, NULL, 'claude-haiku-5-5', 2147483647, 0, 1.000, 5.0, 2147.483647000, 1.000000000000000000001)
"""

# Every action there was. "App added" is missing for 9. An email in a record is as it was then, and its capitals can
# differ from today's. So can a username's: whoever was unblocked had to sign up again, and "Mia" did it as "mia".
AUDIT_RECORDS = """
    INSERT INTO audit_records
        (id, who, what, app_id, company, key_id, person, developer_name, developer_email, "from", "to", "when")
    VALUES
        (1, 'Raj', 'app added', 2, NULL, NULL, NULL, NULL, NULL, NULL, NULL, '2026-12-05 10:00+00'),
        (2, 'Raj', 'developer added', 2, NULL, NULL, NULL, 'Sam', 'sam@example.com', NULL, NULL,
            '2026-12-05 10:01+00'),
        (3, 'Raj', 'developer added', 2, NULL, NULL, NULL, 'Zoe', 'Zoe@example.com', NULL, NULL,
            '2026-12-05 10:02+00'),
        (4, 'Raj', 'key created', 2, NULL, 1, NULL, NULL, NULL, NULL, NULL, '2026-12-05 10:03+00'),
        (5, 'Raj', 'app added', 5, NULL, NULL, NULL, NULL, NULL, NULL, NULL, '2026-12-06 10:00+00'),
        (6, 'Raj', 'developer email changed', NULL, NULL, NULL, NULL, 'Sam', 'Sam@example.com',
            'Sam@example.com', 'SAM2@example.com', '2026-12-07 10:00+00'),
        (7, 'Raj', 'developer added', 9, NULL, NULL, NULL, 'Sam', 'sam2@example.com', NULL, NULL,
            '2026-12-07 11:00+00'),
        (8, 'Raj', 'developer added', 2, NULL, NULL, NULL, 'Sam', 'sam@example.com', NULL, NULL,
            '2026-12-08 10:00+00'),
        (9, 'Raj', 'developer email changed', NULL, NULL, NULL, NULL, 'Sam', 'sam2@example.com',
            'sam2@example.com', 'Sam.New@Example.com', '2026-12-09 10:00+00'),
        (11, 'Tom', 'developer removed', 2, NULL, NULL, NULL, 'Zoe', 'zoe@example.com', NULL, NULL,
            '2026-12-10 10:00+00'),
        (12, 'Tom', 'key cancelled', 2, NULL, 1, NULL, NULL, NULL, NULL, NULL, '2026-12-10 10:00+00'),
        (13, 'Tom', 'key created', 2, NULL, 4, NULL, NULL, NULL, NULL, NULL, '2026-12-10 10:00+00'),
        (14, 'Raj', 'developer name changed', NULL, NULL, NULL, NULL, 'Zoe', 'zoe@example.com',
            'Zoe', 'Zoë O''Neil', '2026-12-11 10:00+00'),
        (15, 'Raj', 'developer added', 2, NULL, NULL, NULL, 'Zoë O''Neil', 'zoe@example.com', NULL, NULL,
            '2026-12-11 10:00+00'),
        (16, 'Raj', 'app deleted', 5, NULL, NULL, NULL, NULL, NULL, NULL, NULL, '2026-12-12 10:00+00'),
        (17, 'Raj', 'company marked down', NULL, 'anthropic', NULL, NULL, NULL, NULL, 'up', 'down',
            '2026-12-13 10:00+00'),
        (18, NULL, 'company found down', NULL, 'anthropic', NULL, NULL, NULL, NULL, NULL, NULL,
            '2026-12-13 10:05+00'),
        (19, 'Raj', 'person rejected', NULL, NULL, NULL, 'Eve', NULL, NULL, 'waiting', 'rejected',
            '2026-12-14 10:00+00'),
        (20, 'Raj', 'monthly amount changed', 2, 'openai', NULL, NULL, NULL, NULL, '$20.00', '$50.00',
            '2026-12-14 11:00+00'),
        (21, 'Raj', 'person rejected', NULL, NULL, NULL, 'Mia', NULL, NULL, 'waiting', 'rejected',
            '2026-12-15 10:00+00'),
        (22, 'Raj', 'person unblocked', NULL, NULL, NULL, 'Mia', NULL, NULL, 'rejected', NULL,
            '2026-12-15 10:01+00'),
        (23, 'Raj', 'person approved', NULL, NULL, NULL, 'mia', NULL, NULL, 'waiting', 'approved',
            '2026-12-15 10:02+00'),
        (24, 'Raj', 'role changed', NULL, NULL, NULL, 'Tom', NULL, NULL, 'viewer', 'admin', '2026-12-15 10:03+00'),
        (25, 'Tom', 'password changed', NULL, NULL, NULL, 'mia', NULL, NULL, NULL, NULL, '2026-12-15 10:04+00'),
        (26, 'Raj', 'person removed', NULL, NULL, NULL, 'Tom', NULL, NULL, 'approved', 'removed',
            '2026-12-15 10:05+00'),
        (27, 'Raj', 'person brought back', NULL, NULL, NULL, 'Tom', NULL, NULL, 'removed', 'approved',
            '2026-12-15 10:06+00'),
        (28, 'Raj', 'app renamed', 9, NULL, NULL, NULL, NULL, NULL, 'Café', 'Café & Söhne''s {bot}',
            '2026-12-15 10:07+00'),
        (29, 'Raj', 'key looked at', 2, NULL, 4, NULL, NULL, NULL, NULL, NULL, '2026-12-15 10:08+00'),
        (30, 'Raj', 'alert level changed', 9, 'anthropic', NULL, NULL, NULL, NULL, NULL, '$0.00',
            '2026-12-15 10:09+00'),
        (31, 'Raj', 'company marked up', NULL, 'anthropic', NULL, NULL, NULL, NULL, 'down', 'up',
            '2026-12-15 10:10+00'),
        (32, 'Raj', 'fake mode changed', NULL, 'northwind', NULL, NULL, NULL, NULL, 'Normal', 'Never starts',
            '2026-12-15 10:11+00')
"""


async def fill_old_database(conn: AsyncConnection) -> None:
    for rows in (COMPANIES, APPS, DEVELOPERS, DEVELOPER_APP):
        await conn.execute(text(rows))
    locks = dict.fromkeys(("first", "second", "third", "fourth"), Fernet(KEY_SECRET))
    locks["third"] = Fernet(Fernet.generate_key())  # locked with a secret that nobody has any more
    await conn.execute(text(KEYS), {name: lock.encrypt(f"gw_{name}".encode()).decode() for name, lock in locks.items()})
    for rows in (BUDGETS, BUDGET_MONTHS, PEOPLE, LOGINS, REQUESTS, PARTS, AUDIT_RECORDS):
        await conn.execute(text(rows))
