# Database

PostgreSQL, 13 tables. The models are in [`backend/app/models/`](../backend/app/models/) and the changes over time in [`backend/alembic/`](../backend/alembic/).

The gateway needs changes that succeed or fail together, and two requests for one budget at the same moment must not both spend it. That is why the database is relational, and why PostgreSQL: it can lock just the one budget row.

## The tables

Each table comes after every table it points to.

| Table | What a row is |
|---|---|
| `dashboard_users` | Someone with a dashboard account: waiting, approved, rejected or removed |
| `logins` | One device where someone is logged in. Ends a day after it was last used |
| `apps` | An app that calls the gateway, with its limits and default model |
| `developers` | Someone who works on apps. Not a dashboard user |
| `app_developers` | Who works on which app now |
| `gateway_keys` | An app's key, working or cancelled |
| `ai_providers` | OpenAI, Anthropic or the fake provider, and whether an admin marked it down |
| `budgets` | What one app may spend at one provider each month |
| `budget_months` | One month of a budget: added, carried over, spent and reserved |
| `requests` | A request an app sent, also if it was refused or failed |
| `request_attempts` | One try at a provider, with its tokens, prices and cost |
| `request_checks` | One step the gateway took for a request: key, limits, reserve or settle |
| `audit_records` | Who changed or looked at what, and when |

```mermaid
erDiagram
    apps ||--o{ gateway_keys : has
    apps ||--o{ app_developers : has
    developers ||--o{ app_developers : "works on"
    apps ||--o{ budgets : has
    ai_providers ||--o{ budgets : "paid from"
    budgets ||--o{ budget_months : has
    gateway_keys o|--o{ requests : sends
    requests ||--o{ request_attempts : "tried as"
    ai_providers ||--o{ request_attempts : answers
    budget_months o|--o{ request_attempts : "charged to"
    requests ||--o{ request_checks : "checked by"
    request_attempts o|--o{ request_checks : "for a try"
    dashboard_users ||--o{ logins : has
    dashboard_users o|--o{ audit_records : "done_by_id"
    dashboard_users o|--o{ audit_records : "done_to_id"
    apps o|--o{ audit_records : about
    developers o|--o{ audit_records : about
    gateway_keys o|--o{ audit_records : about
    ai_providers o|--o{ audit_records : about

    dashboard_users {
        int id PK
        text username
        text email
        text password_hash
        enum role
        enum status
        timestamptz created_at
        timestamptz modified_at
    }
    logins {
        int id PK
        int dashboard_user_id FK
        text cookie_secret
        timestamptz last_used_at
        timestamptz created_at
        timestamptz modified_at
    }
    apps {
        int id PK
        text name
        int max_requests_per_minute
        int max_tokens_per_minute
        int max_running_requests
        text default_model_name
        bool is_deleted
        timestamptz created_at
        timestamptz modified_at
    }
    developers {
        int id PK
        text name
        text email
        timestamptz created_at
        timestamptz modified_at
    }
    app_developers {
        int id PK
        int app_id FK
        int developer_id FK
        timestamptz created_at
        timestamptz modified_at
    }
    gateway_keys {
        int id PK
        int app_id FK
        text encrypted_key
        text key_fingerprint
        bool is_cancelled
        timestamptz created_at
        timestamptz modified_at
    }
    ai_providers {
        int id PK
        text name
        bool is_down
        timestamptz created_at
        timestamptz modified_at
    }
    budgets {
        int id PK
        int app_id FK
        int ai_provider_id FK
        numeric monthly_amount
        numeric alert_below_amount
        timestamptz created_at
        timestamptz modified_at
    }
    budget_months {
        int id PK
        int budget_id FK
        date month_starts_on
        numeric added_amount
        numeric carried_over_amount
        numeric spent_amount
        numeric reserved_amount
        bool is_alert_sent
        timestamptz created_at
        timestamptz modified_at
    }
    requests {
        int id PK
        int gateway_key_id FK
        text request_code
        text prompt
        text reply
        timestamptz replied_at
        enum status
        text status_reason
        timestamptz created_at
        timestamptz modified_at
    }
    request_attempts {
        int id PK
        int request_id FK
        int ai_provider_id FK
        int budget_month_id FK
        text model_name
        int input_tokens
        int output_tokens
        numeric input_price_per_million
        numeric output_price_per_million
        numeric reserved_amount
        numeric real_cost
        numeric demo_cost
        enum failure_kind
        text error_message
        timestamptz ended_at
        bool is_failed
        timestamptz created_at
        timestamptz modified_at
    }
    request_checks {
        int id PK
        int request_id FK
        int request_attempt_id FK
        enum name
        timestamptz ended_at
        bool is_passed
        timestamptz created_at
        timestamptz modified_at
    }
    audit_records {
        int id PK
        int done_by_id FK
        int done_to_id FK
        int developer_id FK
        int app_id FK
        int ai_provider_id FK
        int gateway_key_id FK
        enum action
        text old_value
        text new_value
        timestamptz created_at
        timestamptz modified_at
    }
```

[The same as a picture](schema-diagram.svg).

## Naming

- Tables are plural and say what they hold.
- Columns have one order: `id`, links to other tables, the table's own data, status and yes/no columns, `created_at`, `modified_at`. The database sets `modified_at` itself.
- A link is the other table's name in the singular plus `_id`. The audit points at people twice, so it has `done_by_id` and `done_to_id`.
- Yes/no columns start with `is_` or `has_`. Fixed choices are enums.
- Money ends in `_amount`, prices and costs have `_price` and `_cost`. A moment ends in `_at`, a day in `_on`.

## What must be unique

| Table | Rule |
|---|---|
| `dashboard_users` | The username and the email, in any capitals, also among removed people |
| `apps` | The name, comparing only letters and numbers, also among deleted apps |
| `developers` | The email, in any capitals |
| `app_developers` | A developer is on an app only once |
| `gateway_keys` | The fingerprint, and one working key per app |
| `ai_providers` | The name |
| `budgets` | One per app and provider |
| `budget_months` | One per budget and start day |
| `requests` | The request ID that apps see (`request_code`) |

## Why it is like this

**Nothing is stored twice, with a few exceptions.** A request doesn't say which app sent it: that's read from its key. Totals, times taken and the number of running requests are worked out. These copies are on purpose:

| Copy | Why |
|---|---|
| `reserved_amount` on a budget month | Adding up all running tries on every request would be slow. It changes in the same transaction as the try |
| `carried_over_amount` | Otherwise every earlier month would have to be read |
| `status` and `status_reason` on a request | Faster to list and search. Written when the request ends |
| The prices on a try | Prices change, and an old request keeps the ones it was charged |
| The key's fingerprint | The key is encrypted and can't be looked up. The fingerprint finds it, and can't be turned back into it |

**Nobody and nothing disappears.** People and apps are marked as removed or deleted, so old requests and audit records still show them. The database refuses to change or delete an audit record.

**A month starts on the day of the top-up**, which isn't always the 1st.

**An empty link means something.** A request with a made-up key has no `gateway_key_id`. An audit record without `done_by_id` was written by the gateway itself, when a request found a provider marked down.

## What is saved together

Each of these happens completely or not at all:

- **A try starts:** the budget row is locked, the money left is checked, and the most it can cost is reserved.
- **A try ends:** the real cost is charged and the rest is freed. If another try follows, its money is reserved in the same step.
- **A month starts:** the new amount and the money carried over.
- **An admin changes something:** the change and its audit record.
- **A developer leaves an app:** the link goes, the key is cancelled and a new one is made.
- **The gateway starts after a crash:** unfinished requests are marked failed and their money is freed.

No lock is ever held while the gateway waits for a provider.

## Indexes

Besides the primary keys and the unique rules, there are indexes for what is searched or joined often: recent requests, one app's requests, requests by status, a request's tries and steps, when a budget was last used, and the audit by time, app, person and action.

Two searches have none on purpose:

- **Text in prompts and replies.** With 100,000 requests it took about a quarter of a second. A text index was faster but took 365 MB, for a table of 161 MB.
- **Part of a key.** Keys are encrypted, so this admin search unlocks and compares each one. An app's own request finds its key by the fingerprint.
