# One format for every table

> **Final (24 Dec 2026).** I checked it with sample data in a throwaway database, `table_format_preview`. That database is only for viewing.
> Picked by me, for A1 to A7 of [[notes/work/phase-1-feedback|phase-1-feedback]]. **Built, and `llm_gateway_phase1` has it, since 25 Dec** (tasks 117–124). [[notes/design/07-schema|07-schema]] has what each column holds and why it exists, with the same names. The old names are only here, in brackets.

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
9. **`created_at` and `modified_at`** are in every table. The database sets `modified_at` itself, so a change typed by hand counts too (24 Dec).

To get this order, the migration rebuilds each table inside the same database and copies the rows over. PostgreSQL can only add new columns at the end.

> **Phase 2 (in `llm_gateway_phase1` since 27 Dec, task 170):** a 13th table, `request_checks`; `apps` gets `default_model_name`; `request_attempts` gets `failure_kind`, and takes over `budget_month_id` and `reserved_amount` from `requests`.

## The 13 tables
In reading order: a table comes after every table it points to. Old names are in brackets.

| Table | Columns, in order (each ends with `created_at`, `modified_at`) |
|---|---|
| `dashboard_users` (people) | `id`, `username`, `email`, `password_hash` (password), `role`, `status` |
| `logins` | `id`, `dashboard_user_id` (person), `cookie_secret` (id), `last_used_at` |
| `apps` | `id`, `name`, `max_requests_per_minute` (requests_per_minute), `max_tokens_per_minute` (tokens_per_minute), `max_running_requests` (max_running), `default_model_name` (Phase 2), `is_deleted` (deleted) |
| `developers` | `id`, `name`, `email` |
| `app_developers` (developer_app) | `id`, `app_id`, `developer_id` |
| `gateway_keys` (keys) | `id`, `app_id`, `encrypted_key` (key), `key_fingerprint` (new, from B1), `is_cancelled` (cancelled) |
| `ai_providers` (companies) | `id`, `name`, `is_down` |
| `budgets` | `id`, `app_id`, `ai_provider_id` (company), `monthly_amount`, `alert_below_amount` (alert_amount) |
| `budget_months` | `id`, `budget_id`, `month_starts_on` (starts_on), `added_amount` (added), `carried_over_amount` (carried_over), `spent_amount` (spent), `reserved_amount` (reserved), `is_alert_sent` (alert_sent) |
| `requests` | `id`, `gateway_key_id` (key_id), `request_code` (request_id), `prompt`, `reply`, `replied_at` (received_at), `status`, `status_reason` (reason) |
| `request_attempts` (parts) | `id`, `request_id`, `ai_provider_id` (company), `budget_month_id` (on requests before Phase 2), `model_name` (model), `input_tokens` (tokens_in), `output_tokens` (tokens_out), `input_price_per_million` (input_price), `output_price_per_million` (output_price), `reserved_amount` (on requests before Phase 2), `real_cost`, `demo_cost`, `failure_kind` (Phase 2), `error_message` (error), `ended_at`, `is_failed` (failed) |
| `request_checks` (Phase 2) | `id`, `request_id`, `request_attempt_id`, `name`, `ended_at`, `is_passed` |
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

## Indexes
Picked 24 Dec, built 25 Dec. Timed on made-up data: 100,000 requests, 100,000 audit entries, 1,000 apps and 1,000 people.

| Index on | Used by | Without | With |
|---|---|---|---|
| `request_attempts.created_at` (**new**) | Live map, requests per provider (D3) | 3.6 ms | 0.05 ms |
| `audit_records.done_to_id` (**new**) | A person's history on their page | 2 ms | 0.006 ms |
| `requests.created_at` | Requests list, Live map | 8–10 ms | 0.03 ms |
| `requests (gateway_key_id, created_at)` | One app's requests, and limits per minute in Phase 2 | 13 ms | 0.01 ms |
| `requests.status` | Requests still running | 12 ms | 0.006 ms |
| `request_attempts.request_id` | One request's attempts | 2.4 ms | 0.006 ms |
| `audit_records.created_at` | Audit timeframe (D4) | 7 ms | 0.05 ms |
| `audit_records.app_id` | An app's history | 2 ms | 0.1 ms |
| `audit_records.action` | Finding one kind of change | not timed | not timed |
| `request_attempts (budget_month_id, request_id)` (Phase 2) | When a budget was last used | 100–370 ms | 2–49 ms |
| `request_checks.request_id` and `.request_attempt_id` (Phase 2) | A request's steps, and deleting tries | not timed | not timed |

- Primary keys and the "must be unique" rules create their own indexes. `key_fingerprint` gets a unique one, which finds a key in 0.01 ms (B1).
- **No index for searching messages (B2).** Without one it took about 0.24 s, under the 1-second target. A text index (`pg_trgm`) took 0.001–0.007 s, but needed 365 MB for a 161 MB table. Add it if the search nears 1 second, roughly 400,000 requests of this size (an estimate). No table has to change for it.
- **None for searching people, apps and developers (B4, B5).** The tables are small: 1,000 people took 0.4 ms.
