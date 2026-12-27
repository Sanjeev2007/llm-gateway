# LLM Gateway

One place that all of a company's apps call, instead of calling OpenAI or Anthropic directly. It decides who gets in, limits what each app can send and spend, asks the backup model when a provider fails, and shows what happened. It is a Python (FastAPI) gateway with a React dashboard and a PostgreSQL database.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/live-map-light.webp">
  <img src="docs/images/live-map-dark.webp" width="100%" alt="The Live map: bands from twelve apps, thicker for a bigger budget, run through the gateway to OpenAI, Anthropic and the fake provider, with a status line and four number tiles above and each app's limit headroom below">
</picture>

<sub>The Live map with sample data and demo prices.</sub>

> **Status:** Phase 1 and Phase 2 are built, and were tried with the real OpenAI and Anthropic (for Phase 2 on 27 Dec: a reply, a stream and a switch to the backup). The "forgot password" email was tried with a real Gmail account. A fake provider, Northwind AI, works without any key.

## What it does

- **One endpoint** for every app, in OpenAI's chat format, with OpenAI, Anthropic and the fake provider behind it. Replies can come word by word (streaming).
- **Keys:** provider keys stay on the server. Each app gets its own gateway key, stored encrypted. An admin can see it again, on the app's page or on one of its requests, and each look is recorded.
- **Failures:** a small hiccup is tried once more. If a provider says it gets too many requests, is out of money, goes silent or refuses the gateway's key, the backup model is asked.
- **Outage switch:** an admin marks a provider as down, and its requests go to the backup model.
- **Budgets:** a monthly amount for each app and provider. A request that may not fit is refused. Unspent money carries over. Top-ups stop after 3 unused months.
- **Limits** for each app: requests a minute, tokens a minute and requests at once. Made-up keys and wrong passwords are stopped after a few tries.
- **Default model:** a request that names no model gets the app's default.
- **Request log:** every request, also refused and failed ones, with prompt, reply, tokens, cost, time and each step on the way.
- **Alerts:** a bell lists low and stopped budgets, providers that are down or failing, apps at their limit and people waiting. A new one plays a short sound. Admins get an email about low budgets and about sign-ups.
- **Fake provider** that can be slow, stay silent, stop halfway or return errors on command.
- **Dashboard:** Live map, Usage, Requests, Apps, Providers, People and Audit, in dark and light.
- **Live map:** bands show each app's monthly budget, money spent or requests. Each finished request runs across as a dot, blocked apps are marked, and a status line says what's wrong.
- **Usage:** cost, tokens, requests and reply times, compared with the time before, by provider or model. Every budget with when it runs out, and a CSV download.
- **Search and sort:** Apps can be sorted by developers, requests, spending and last use. Apps and People take fields like `status:unused` or `role:admin`. Requests takes `App:`, `Developer:` and `Provider:`, can be filtered by status, and grouped by app, provider or model.
- **Forms:** a box says what's wrong about a second after typing stops, before Save. That includes a name or email that's already taken.
- **People:** the first account is the admin. Others wait for approval. Admins change things, viewers only look. A forgotten password is set again by a link in an email.
- **Audit:** who changed what and when. The database refuses to change or delete an entry.

<p><img src="docs/images/usage.webp" width="100%" alt="Usage page: cost, tokens, requests and reply time compared with the period before, with graphs per day"></p>

<p>
  <img src="docs/images/apps.webp" width="49%" alt="Apps page: each app with its key's first letters, status, developers, requests and spending">
  <img src="docs/images/app-settings.webp" width="49%" alt="One app's settings: its key, developers and a budget for each provider">
</p>
<p>
  <img src="docs/images/requests.webp" width="49%" alt="Requests page: a search box, status and grouping picks, and every request with status, tokens, cost and time">
  <img src="docs/images/request-steps.webp" width="49%" alt="One request's steps: the checks, a try that failed, and the try at the backup, each with its time">
</p>
<p>
  <img src="docs/images/alerts.webp" width="49%" alt="The notification center beside the side bar, with a failing provider and low budgets">
  <img src="docs/images/survey-chat.webp" width="49%" alt="Survey chat, the demo app: questions, answers and a list to pick the model">
</p>
<p><img src="docs/images/audit.webp" width="49%" alt="Audit page: who did what and when"></p>

## How a request flows

```mermaid
flowchart TD
    A["App sends POST /v1/chat/completions"] --> K{"Key works and<br>request is valid?"}
    K -- no --> R["Refused, and saved in the log"]
    K -- yes --> M{"Provider<br>marked down?"}
    M -- no --> L{"Within the<br>app's limits?"}
    M -- yes --> B["Use the backup model"]
    B --> L
    B -- "backup is down too" --> R
    L -- no --> R
    L -- yes --> C{"Enough budget?"}
    C -- no --> R
    C -- yes --> S["Reserve the most it can cost<br>and save it as started"]
    S --> P["Call the provider"]
    P -- reply --> D["Charge the real cost,<br>free the rest, save as done"]
    P -- "small hiccup, first time" --> P
    P -- "other failure" --> Q["Reserve at the backup,<br>one try there"]
    Q -- reply --> D
    Q -- "fails, or no money" --> F["Save as failed"]
    P -- "request written wrong" --> F
```

1. The app sends its gateway key as `Authorization: Bearer gw_...`.
2. The budget row is locked only while money is reserved, never while waiting for a provider. So two requests at once can't both spend the same money.
3. The cost is tokens in and tokens out at the model's price in [`settings.yaml`](settings.yaml). There are two price lists, `real` and `demo`. The demo prices are much higher, so that budgets visibly fill up.
4. Each saved request has a request ID, like `app-1_20261225_101500_8f3k`, to search for in the dashboard. The answer or refusal has it too.
5. If the gateway stops in the middle of a request, the next start marks it failed and frees its money. If the database is down, the app gets a 503.

### When a call fails

- **At most 3 tries:** the first, one retry after half a second, and the backup. The retry is only for a small hiccup: a server error or a broken connection. The backup gets no retry.
- **Silent** means no words for 10 seconds, a stop of 10 seconds between words, or 60 seconds in all (`reply_timeouts` in `settings.yaml`).
- **Written wrong:** the app gets a 400 with the provider's words, and there's no backup.
- **Money:** each try reserves its own. A half-written reply is charged, partly estimated. Without money for the backup the answer is 402, and if the backup fails too, 502.
- **A provider that keeps failing** raises an alert, but is still called. Only the outage switch stops that.

### Streaming

With `"stream": true` the reply comes in OpenAI's own format, piece by piece, ending with `data: [DONE]`. Retry and backup work until the first word. After that, a failure ends the stream with an error that has the request ID, and no `[DONE]`. If the app hangs up, the gateway stops the provider and saves what was written.

### Limits and break-ins

- A new app may send 60 requests and 60,000 tokens a minute, with 5 running at once. Its page changes that. Over a limit the answer is 429, for the two per minute with `Retry-After`.
- 5 wrong passwords for a username or from an address lock the login for 15 minutes. After 20 made-up keys in a minute, more made-up ones from that address are refused without being looked up. Running on your own computer, everyone has the same address.
- These counts are kept in memory, so there is one gateway process and a restart clears them.

## Database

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

All 13 tables with every column, named and ordered as in the database. Why each one is there: [07-schema](notes/design/07-schema.md) ([as a picture](notes/design/07-schema-diagram.svg)). The models are in [`backend/app/models/`](backend/app/models/).

## Set it up

It runs on your own computer. You need [uv](https://docs.astral.sh/uv/) (it gets Python 3.11 or newer), Node 22 or newer, and a running PostgreSQL (tested with 17).

**1. Get the code and make the database**

```sh
git clone https://github.com/Sanjeev2007/llm-gateway.git
cd llm-gateway
cp .env.example .env
createdb llm_gateway
```

In `settings.yaml`, put your PostgreSQL user (and password, if it has one) in `database_url` in place of `sanjeev`.

**2. Fill in `.env`**

This prints a new secret, which locks the gateway keys in the database:

```sh
cd backend
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Put it after `GATEWAY_KEY_SECRET=` in `.env`. Put a password of at least 8 characters after `DUMMY_PASSWORD=`, for the sample data. The provider keys can stay empty. `.env` is never committed.

**Emails** (budget alerts, sign-ups, forgotten passwords) go out through Gmail if `.env` has `GMAIL_ADDRESS` and `GMAIL_APP_PASSWORD`, an [app password](https://myaccount.google.com/apppasswords) of that account. Without both, each email is written to the gateway's log, password links too. The links lead to `dashboard_url` in `settings.yaml`.

**3. Start the gateway** (still in `backend/`)

```sh
uv run alembic upgrade head
uv run python -m app.main
```

It warns that the OpenAI and Anthropic keys are missing. That is fine for the fake provider.

**4. Start the dashboard**, in a second terminal in the `llm-gateway` folder

```sh
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 and sign up. The first person to sign up is the admin.

**5. Add sample data**, after signing up, in a third terminal in the `llm-gateway` folder

```sh
cd backend
uv run python -m scripts.dummy_data add
```

This adds 1,000 apps, 1,000 people and about 10,000 requests to the fake provider. Take them out before you set up Gmail: the sample admins have made-up addresses, and would be sent emails. Reload the dashboard. Approved sample people log in with your `DUMMY_PASSWORD`. Some of them are admins, so keep that password to yourself. `uv run python -m scripts.dummy_data remove` takes the sample data out again.

**6. Send a first request** (still in `backend/`)

```sh
uv run python -m scripts.seed
```

It adds an app, `App 1`, with a budget for the fake provider, and prints its key. Use that key here:

```sh
curl http://127.0.0.1:8000/v1/chat/completions \
  -H "Authorization: Bearer PASTE_THE_KEY_HERE" \
  -H "Content-Type: application/json" \
  -d '{"model": "northwind-1", "messages": [{"role": "user", "content": "Hello"}]}'
```

The answer is in OpenAI's format, and the request is at the top of the Requests page. Add `"stream": true` to get it word by word. Your own apps connect the same way: they swap OpenAI's address and key for the gateway's.

A request without `model` gets the app's default model, set on the app's page. It starts as `gpt-6-luna` (`default_model` in `settings.yaml`), which is OpenAI's and costs real money. `GET /v1/default-model`, with the app's key, says which model it is.

If the backup answered, because the asked provider failed or is marked down, the reply has the header `X-Answered-By-Backup: true`.

**Real providers:** add `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` to `.env`, restart the gateway, and give the app a budget for them in the dashboard. To see costs fill budgets quickly, set `price_list: demo` in `settings.yaml`.

**Careful with the fake provider then:** the backup of `northwind-1` is `gpt-6-luna`. With an OpenAI key and an OpenAI budget for the app, a failure you set at Northwind AI goes on to OpenAI and costs real money.

## Demo data and load scripts

All run in `backend/`, with `uv run python -m scripts.` and the name.

| Script | What it does | Needs |
|---|---|---|
| `demo_data` | Adds the apps Survey chat and Report builder with developers, limits, budgets and keys, and puts the keys in `demo/survey_chat/.env`. **Changes `price_list` to `demo` in `settings.yaml`**, a tracked file. Restart the gateway after | A signed-up admin |
| `flood` | Sends 50 requests at once as Report builder to Northwind AI, and prints how many were refused and why. Costs nothing | A running gateway, `demo_data` |
| `many_requests` | Puts 100,000 made-up requests in the log, to try the search | A database with `test` in its name, its tables built, and a settings file for it (`SETTINGS_FILE`) |
| `check_times` | Measures how long the gateway's own checks take. Runs its own gateway | The same as `many_requests` |

## Run the tests

With steps 1 and 4 done, in the `llm-gateway` folder:

```sh
export TEST_DATABASE_URL="postgresql+asyncpg://$(whoami)@localhost:5432/llm_gateway_test"
./test.sh
```

The tests create that database if it's missing, and **empty it** each time. They never call a real provider. `test.sh` checks and tests the gateway, Survey chat and the dashboard.

## Survey chat, the demo app

A small app that asks a doctor survey questions, one at a time, and gets each next question through the gateway. In the `llm-gateway` folder:

```sh
cd demo/survey_chat
cp -n .env.example .env
```

Put a gateway key after `GATEWAY_KEY=` in this new `.env` (the one from step 6 works). If you ran `demo_data`, it made this file with a key already: don't copy over it. Then:

```sh
uv run python server.py
```

Open http://127.0.0.1:8101. The words come as they're written. The list under the answer box picks the model, from `MODELS` in its `.env`, also in the middle of a survey. It starts on "Gateway's default", with the model beside it that's set on the app's page in the dashboard (`gpt-6-luna` for a new app). That one needs an OpenAI budget and costs real money. To try it free, pick `northwind-1`, the fake provider: its "questions" repeat your answer back. `made-up-model` shows how the gateway refuses a model it doesn't have.

## Folders

| Path | What's in it |
|---|---|
| `backend/` | The gateway: `app/` (API, services, models), `alembic/` (database changes), `scripts/`, `tests/` |
| `frontend/` | The dashboard |
| `demo/survey_chat/` | The demo app |
| `docs/images/` | The pictures on this page |
| `notes/` | Design, UI, tasks and logs ([index](notes/README.md)) |
| `settings.yaml` | Company name, port, database, models and prices |
| `test.sh` | Runs every test |

## Not built

- Teams, a developer role, pausing an app, or spending per user
- A limit across all apps, or more than one gateway process at a time
- Hosting: it runs on your own computer
