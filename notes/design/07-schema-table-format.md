# One format for every table

> **Final (24 Dec 2026).** I checked it with sample data in a throwaway database, `table_format_preview`. That database is only for viewing.
> Picked by me, for A1 to A7 of [[notes/work/phase-1-feedback|phase-1-feedback]]. **Not built yet, and the real database isn't changed until I say so:** [[notes/design/07-schema|07-schema]] describes the tables as they are today.

**The main rule: every name is clear.** Seeing a table or column name is enough to know what it means.

## The rules
1. **Table names** are plural and say what they hold: `gateway_keys`, not `keys`.
2. **Column order** is the same everywhere: `id`, links to other tables, the table's own data, status and `is_`/`has_` columns, `created_at`, `modified_at`.
3. **`id`** is a number and the primary key, in every table.
4. **Links** are the other table's full name in the singular, plus `_id`: `gateway_key_id`. They hold only the ID, never a name. The one exception is the audit, which points at the same table twice: `done_by_id` and `done_to_id`.
5. **Yes/no columns** start with `is_` or `has_`.
6. **Fixed choices** (status, role, action) are enums.
7. **Money** ends in `_amount`. Prices and costs keep `_price` and `_cost`.
8. **Dates:** a moment ends in `_at`, a day ends in `_on`.
9. **`created_at` and `modified_at`** are in every table.

To get this order, the migration rebuilds each table inside the same database and copies the rows over. PostgreSQL can only add new columns at the end.

## The 12 tables
Old names are in brackets.

| Table | Columns, in order (each ends with `created_at`, `modified_at`) |
|---|---|
| `ai_providers` (companies) | `id`, `name`, `is_down` |
| `apps` | `id`, `name`, `max_requests_per_minute` (requests_per_minute), `max_tokens_per_minute` (tokens_per_minute), `max_running_requests` (max_running), `is_deleted` (deleted) |
| `developers` | `id`, `name`, `email` |
| `app_developers` (developer_app) | `id`, `app_id`, `developer_id` |
| `gateway_keys` (keys) | `id`, `app_id`, `encrypted_key` (key), `key_fingerprint` (new, from B1), `is_cancelled` (cancelled) |
| `requests` | `id`, `gateway_key_id` (key_id), `budget_month_id`, `request_code` (request_id), `prompt`, `reply`, `reserved_amount`, `replied_at` (received_at), `status`, `status_reason` (reason) |
| `request_attempts` (parts) | `id`, `request_id`, `ai_provider_id` (company), `model_name` (model), `input_tokens` (tokens_in), `output_tokens` (tokens_out), `input_price_per_million` (input_price), `output_price_per_million` (output_price), `real_cost`, `demo_cost`, `error_message` (error), `ended_at`, `is_failed` (failed) |
| `budgets` | `id`, `app_id`, `ai_provider_id` (company), `monthly_amount`, `alert_below_amount` (alert_amount) |
| `budget_months` | `id`, `budget_id`, `month_starts_on` (starts_on), `added_amount` (added), `carried_over_amount` (carried_over), `spent_amount` (spent), `reserved_amount` (reserved), `is_alert_sent` (alert_sent) |
| `dashboard_users` (people) | `id`, `username`, `email`, `password_hash` (password), `role`, `status` |
| `logins` | `id`, `dashboard_user_id` (person), `cookie_secret` (id), `last_used_at` |
| `audit_records` | `id`, `done_by_id` (who), `done_to_id` (person), `developer_id` (developer_name, developer_email), `app_id`, `ai_provider_id` (company), `gateway_key_id` (key_id), `action` (what), `old_value` (from), `new_value` (to) |

- `created_at` replaces `signed_up_at`, `sent_at`, `logged_in_at`, `started_at` and the audit's `when`.
- `request_code` is the text ID apps see. `request_id` now always means the number that links to a request.
- `key_fingerprint` finds a key with one lookup. It can't be turned back into the key.

## What must be unique
The same rules as today (kept 24 Dec). The throwaway database doesn't enforce all of them, so the migration has to carry them over.

| Table | Rule |
|---|---|
| `apps` | The name, comparing only letters and numbers: "Survey chat" and "survey-chat" can't both exist |
| `developers` | The email, in any capitals. Two developers can have the same name |
| `dashboard_users` | The email and the username, both in any capitals. People log in with the username |
| `gateway_keys` | One working key per app |
| `app_developers` | A developer is on the same app only once |
| `budgets` | One per app and provider |
| `budget_months` | One per budget and start day |
