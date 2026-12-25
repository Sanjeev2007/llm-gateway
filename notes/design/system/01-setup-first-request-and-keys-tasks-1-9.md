# Setup, first request and keys (tasks 1–9)

> **Phase 1.** Written 22 Dec 2026 by AI from my notes. Requirements, stories and "Done when" lines are copied word for word.
> If this file and the [decisions log](../../log/02-decisions-log.md) disagree, the log wins.
> **Status:** built and on `main`. The six changes for my 22 Dec picks (section 10) are built on PR 2, in round 0.
>
> **Changed 24 Dec, built 25 Dec** ([file 11](11-phase-1-feedback-tasks-114-144.md)). This file describes the app as it was before. Where it differs, these points win:
> - "Company" becomes "provider" everywhere (115, 116), and tables and columns get new names, listed in [07-schema-table-format](../07-schema-table-format.md) (118–123)
> - The backend files move into folders by type (114)

## 1. Goal

The gateway and the dashboard start. One request goes in and the fake company, Northwind AI, answers it. The tables for companies, apps and keys exist, and gateway keys are stored so nobody can read them in the database.

## 2. Scope

| In | Not in, and where it is |
|---|---|
| The backend, the settings file, the database connection | Budgets (tasks 16–24) |
| One simple dashboard page that shows if the gateway is up | Login and the real dashboard (tasks 28–34) |
| The model list with real and demo prices | Working out a request's cost (task 13), charging demo prices (task 21) |
| Northwind AI, answering normally | Its 7 failure modes (task 15) |
| One address for requests | Checking the key on a request (task 10), saving requests (task 11) |
| Tables: Companies, Apps, Keys | Limits on an app (task 44), the other tables |
| A script that adds one app with a key | Creating keys on the dashboard (tasks 46 and 56) |
| | OpenAI and Anthropic (tasks 25 and 26) |

Streaming replies to the app is cut from the whole project for now.

## 3. Requirements and user stories

### Requirements

| # | Feature | It must | Test |
|---|---|---|---|
| 1 | One endpoint | Take every app's request at one address and return the AI's reply | Two different apps use the same address and both get replies |
| 2 | OpenAI and Anthropic | Accept the same request format whichever company answers | Change only the model name, and the app's code still works |
| 4 | Gateway key per app | Only an admin can create or cancel a key. The key is stored locked (encrypted), not as a hash, and an admin can see it at any time (changed 19 Dec: was "shown once"; decided 18 Dec). A cancelled or wrong key is refused | Cancel a key, and the next request fails |
| 5 | Cost per request | Work out cost from tokens in, tokens out and that model's price. Keep all the decimals. Two price lists, real and demo: the one in use counts towards budgets, and a request shows both costs | The real cost matches one worked out by hand (changed 18 Dec: the demo cost isn't checked by hand), and a $0.0002 request isn't saved as $0 |
| 8 | Fake provider | Act like a real one and, on command, answer normally, be slow, never start, stop halfway, give errors, say "too many requests", say "out of money" or say the request is written wrong. Costs no real money: it has a pretend price and its own budget per app, so budgets can be tested on it (changed 20 Dec: was "costs nothing", 6 modes). A switch makes the gateway treat a real company as down | Switch to each mode and see that behaviour. Mark OpenAI as down, and the real Anthropic answers |

How well it should work:

- **General:** a second company runs on the same code by changing only the settings file
- **Local:** runs on one laptop
- **Safe:** passwords and keys are never stored or shown in plain form where they don't need to be
- **Clear:** every error says what happened, e.g. "over budget", not just "error"

Database topics used for all tables, starting here:

| # | Database topic | What it means for this project |
|---|---|---|
| 1 | DBMS types: relational vs NoSQL | Pick one for the gateway and write down why |
| 2 | Relational model and keys: super, candidate, primary, alternate, foreign | Every table has a primary key. Name the candidate and alternate keys (e.g. unique email), and link tables with foreign keys |
| 3 | Functional dependencies | Write down what decides what in each table, and use it to check the design |
| 4 | Anomalies: insert, update, delete | No insert, update or delete anomalies. Each fact is stored in one place |
| 5 | ER to table mapping | Draw the ER diagram, then turn it into the tables |
| 6 | Normalization, 1NF to BCNF | At least 3NF. BCNF only if it's worth it (maybe not) |

| # | Built in this file | Built later |
|---|---|---|
| 1 | The address and the reply | Knowing which app is calling: task 10 |
| 2 | The one request format | Real companies: tasks 25 and 26 |
| 4 | Keys stored encrypted, one working key per app | Refusing wrong keys: task 10. Create, see and cancel: tasks 46–48 |
| 5 | Both price lists | Working out and saving the cost: tasks 13 and 21 |
| 8 | Normal answers, the pretend price | Other modes: task 15. Its budget: task 16. The outage switch: task 61 |

### User stories

#### US-01 One endpoint all apps call

**As an** app developer, **I want** one address that all our apps send AI requests to, **so that** no app has to talk to OpenAI or Anthropic directly.

- **Given** two apps with working gateway keys, **when** both send a request to the same gateway address, **then** both get the AI's reply.
- **Given** an app that used to call OpenAI, **when** its developer changes only the address and the key to the gateway's, **then** the app works without other code changes.
- **Given** a request with no model or no message, **when** it reaches the gateway, **then** the app gets a "bad request" error saying what's missing, and nothing is sent to a company.

*Here: the address, the reply and "bad request". Keys are checked from task 10. An app that uses streaming needs one more change: turning streaming off.*

#### US-02 OpenAI and Anthropic support

**As an** app developer, **I want** to send the same request format whichever company answers, **so that** switching company doesn't mean rewriting my app.

- **Given** a request that works with an OpenAI model, **when** I change only the model name to an Anthropic model, **then** I get a reply in the same format.
- **Given** any request, **when** the gateway receives it, **then** the model name decides the company: an OpenAI model goes to OpenAI, an Anthropic model to Anthropic, `northwind-1` to the fake provider. The model is always required (US-01). *(Changed 20 Dec: was "a request that doesn't name a company goes to OpenAI".)*
- **Given** a request that asks for Anthropic, **when** that app has Anthropic budget left, **then** Anthropic answers.
- **Given** a request that doesn't ask for a long reply, **when** the gateway sends it on, **then** it asks the company for a short reply.

*Here: the format, and the model name picking the company. Real companies: tasks 25 and 26. Budgets: task 18. Short replies: task 17.*

#### US-04a: Create a key

**As an** admin, **I want** to create a gateway key for an app, **so that** I can give its developer access without giving out our real company keys.

- **Given** I'm an admin and an app has no working key, **when** I create a key, **then** the full key is shown and I can copy it.
- **Given** a key has been created, **when** I look in the database, **then** the key is stored locked (encrypted) with a secret kept in `.env`, not readable as it is, and not as a hash. *(Changed 19 Dec: was "only a hash is stored". Decided 18 Dec.)*
- **Given** an app already has a working key, **when** I try to create another, **then** I'm told to cancel the old one first (one working key per app).
- **Given** I'm a viewer, **when** I try to create a key, even by calling the backend directly, **then** I'm refused.

*Here: how the key is stored, and the database rule of one working key per app. Creating a key on the dashboard: tasks 46 and 56.*

Lines from other stories that this file builds part of:

- **US-05** **Given** the operator chose the demo price list in the settings file, **when** a request finishes, **then** the demo cost counts towards the budget, and the request shows both the demo cost and the real cost.
- **US-05** **Given** the gateway is running, **when** anyone looks on the dashboard, **then** there's no way to switch price list (only the operator can, in the settings file, before starting).
- **US-07** **[DBMS: foreign key]** **Given** an app or key that doesn't exist, **when** something tries to save a request for it, **then** the database refuses it.
- **US-07** **[DBMS: candidate/alternate key]** **Given** an app was deleted, **when** someone adds a new app with its name, or with any old name it had before a rename, **then** it's refused with "app name already taken". An app's names stay taken for good.
- **US-08a** **Given** any request to the fake provider, **when** it's done, **then** it costs no real money. It has a pretend price in the price lists, and each app has a Northwind AI budget, so every budget rule can be tested on it. *(Changed 20 Dec: was "it costs nothing".)*
- **US-08a** **Given** the fake provider, **when** the gateway calls it, **then** it's called the same way as OpenAI and Anthropic, so tests use the real path.

#### US-NF1 Runs for any company

**As an** operator, **I want** to run the same code for another company by changing only the settings file, **so that** any company can use the gateway.

- **Given** a second copy with its own settings file (company name, port, database), **when** it starts, **then** it has its own empty pages, people and apps.
- **Given** two copies running side by side, **when** someone logs in to one with an account from the other, **then** it fails.

*Here: the settings file and the name on the page. Accounts are tasks 28 and 29. Running a second copy was dropped from the scope on 24 Dec (tasks 100 and 106).*

## 4. How it works

### The parts

```mermaid
flowchart LR
    A[App or curl] -->|request| G[Gateway backend<br/>port 8000]
    G -->|reply| A
    G --> N[Northwind AI, fake<br/>inside the backend]
    B[Browser] --> D[Dashboard<br/>port 5173]
    D -->|is it up?| G
    G <--> DB[(PostgreSQL)]
    S[settings.yaml] --> G
    E[.env secrets] --> G
```

| Part | What it does | Built with |
|---|---|---|
| Gateway backend | Takes requests, picks the company, answers | FastAPI (Python) |
| Database | Keeps what must survive a restart | PostgreSQL on this laptop, through SQLAlchemy. Alembic changes the tables |
| Dashboard | Shows the company name and if the gateway is up. It never talks to the database | React + Vite |
| Northwind AI | The fake company. Called the same way as the real ones will be, so tests use the real path | Python, inside the backend |

### Where things are kept

| Place | What |
|---|---|
| `settings.yaml` | Company name, port, database address, price list in use, models with their company, backup and prices |
| `.env` | Real company keys, and the secret that encrypts gateway keys (`GATEWAY_KEY_SECRET`). Never committed |
| Database | Companies, apps, keys |

### Starting the gateway

1. It reads `settings.yaml`, or the file named in `SETTINGS_FILE`.
2. Anything missing or wrong: it prints one clear line and stops.
3. It prints which price list is in use and the models it loaded.
4. It adds any company from the settings file that isn't in the Companies table yet. Existing rows are left alone, so a company marked down stays down.
5. Database down: it starts anyway and says so. Once the database is back, it fills the Companies table without a restart.
6. It listens on port 8000, on this laptop only.

### One request

```mermaid
flowchart TD
    R[Request arrives] --> J{Valid JSON, a model,<br/>at least one message?}
    J -->|no| X[400 bad request, says what's wrong]
    J -->|yes| T{Asks for streaming?}
    T -->|yes| X
    T -->|no| M{Model in the settings file?}
    M -->|no| X
    M -->|yes| C{Company connected yet?}
    C -->|no| Y[501 not implemented yet]
    C -->|yes| N[Call the company,<br/>collect the reply in pieces]
    N --> O[Send one full reply in OpenAI's format]
```

### Making a key

1. The seed script makes a key: `gw_` + 43 random characters.
2. It encrypts the key with the secret from `.env`.
3. It saves the app and the encrypted key together, or neither.
4. It prints the readable key once. The database never holds it as plain text.

## 5. Data

### `companies`

| Column | Type | Rule |
|---|---|---|
| `name` | text | Primary key, like `openai`. The same name as in the settings file |
| `is_down` | yes/no | Starts as no. The outage switch (task 61) changes it |

### `apps`

| Column | Type | Rule |
|---|---|---|
| `id` | number | Primary key. The name can change, so it can't be the key |
| `name` | text | Unique. Only letters and numbers count: "Survey chat", "survey-chat" and "Survey chat!" are the same name. A name needs at least one of them: "!!!" is refused |
| `deleted` | yes/no | Starts as no |

The name rule is an index on the name in its simple form. No second copy of the name is stored.

### `keys`

| Column | Type | Rule |
|---|---|---|
| `id` | number | Primary key |
| `key` | text | The encrypted key |
| `app_id` | number | Must point at an app that exists |
| `cancelled` | yes/no | Starts as no. Checked on every request from task 10 |

The database allows only one key per app where `cancelled` is no.

### `settings.yaml`

| Field | Meaning |
|---|---|
| `company_name` | Shown on the dashboard. Now: Veridian Insights |
| `port` | The gateway's port. Now: 8000 |
| `database_url` | Where the database is |
| `price_list` | `real` or `demo` |
| `models` | One entry per model: `company`, `backup_model`, and `input_per_1m` and `output_per_1m` for both lists |

All five are needed. Prices are dollars per 1 million tokens:

| Model | Company | Backup | Real in / out | Demo in / out |
|---|---|---|---|---|
| `gpt-6-luna` | openai | `claude-haiku-5-5` | $0.10 / $0.50 | $50 / $250 |
| `claude-haiku-5-5` | anthropic | `gpt-6-luna` | $0.10 / $0.50 | $50 / $250 |
| `northwind-1` | northwind | `gpt-6-luna` | $0.10 / $0.40 (pretend) | $50 / $200 |

**Known limit:** very long prompts really cost more. [Claude Haiku 5.5](https://platform.claude.com/docs/en/models/haiku-5-5/overview) costs 5 times as much above 100,000 tokens. [`gpt-6-luna`](https://developers.openai.com/api/docs/models/gpt-6-luna) costs 2 times as much for input and 1.5 times for output above 272,000. The gateway keeps one price per model.

## 6. API

### `POST /v1/chat/completions`

What goes in:

```json
{ "model": "northwind-1", "messages": [{ "role": "user", "content": "Hi" }] }
```

`content` can also be a list of text parts: `[{ "type": "text", "text": "Hi" }]`.

What comes back:

```json
{
  "id": "chatcmpl-f07b7d8b77c7",
  "object": "chat.completion",
  "created": 1797919722,
  "model": "northwind-1",
  "choices": [{ "index": 0, "message": { "role": "assistant", "content": "Northwind AI (northwind-1) received: Hi" }, "finish_reason": "stop" }],
  "usage": { "prompt_tokens": 1, "completion_tokens": 5, "total_tokens": 6 }
}
```

From task 11, `id` is the request ID. Northwind counts one word as one token.

Every error looks like this. The request ID is added in task 14.

```json
{ "error": { "type": "bad_request", "message": "bad request: model is required" } }
```

| When | Code | Message |
|---|---|---|
| Not valid JSON | 400 | bad request: request body must be valid JSON |
| JSON, but not an object | 400 | bad request: request body must be a JSON object |
| No model | 400 | bad request: model is required |
| Model not in the settings file | 400 | bad request: unknown model 'abc' |
| No messages, or an empty list | 400 | bad request: messages must be a non-empty list |
| A message that isn't an object | 400 | bad request: each message must be an object with role and content |
| A message with no role | 400 | bad request: each message must have a non-empty role |
| A message with no text, or with something that isn't text | 400 | bad request: each message must have non-empty content |
| Streaming asked for | 400 | bad request: streaming is not supported |
| Company not connected yet (until tasks 25 and 26) | 501 | provider 'openai' is not implemented yet |

### `GET /health`

No login needed. Always answers 200 while the gateway runs:

```json
{ "status": "ok", "company_name": "Veridian Insights", "database": "ok" }
```

`database` is `down` if it doesn't answer within 2 seconds.

## 7. UI

One page at `http://localhost:5173`. It goes away when the real dashboard arrives (task 33).

| State | What shows |
|---|---|
| Loading | Checking gateway… |
| Ready | **Veridian Insights · gateway ok**, then "Database: ok" |
| Ready, database down | **Veridian Insights · gateway ok**, then "Database: down" |
| Error | **Can't reach the gateway**, "The dashboard couldn't load this page. Requests from apps may still be working. Check that the gateway is running, then try again.", and a **Try again** button that asks again |
| Empty | Doesn't apply: there's no list |

## 8. Failures and edge cases

| What happens | Result |
|---|---|
| Settings file missing or not valid YAML | Stops with one clear line, not a crash |
| A field is missing | Stops and names the missing fields |
| Port isn't a number from 1 to 65535 | Stops and says so |
| Unknown price list, backup not in the list, a model that is its own backup, a price below 0 or not a number | Stops and says which model or field |
| Database down at start | Starts, says "down", fills Companies once it's back |
| Database stops later | `/health` says "down". Requests still get a reply for now, because tasks 1–9 don't use the database for them. From task 10 they need it |
| Gateway restarted | No duplicate companies. A company marked down stays down |
| Same app name twice, or a key for an app that doesn't exist | The database refuses it |
| A second working key for one app | The database refuses it. Allowed once the first is cancelled |
| `GATEWAY_KEY_SECRET` missing or not valid | The seed stops with a clear message and adds nothing |
| The secret is lost or changed | Old keys can't be unlocked any more. Each app needs a new key |
| The seed is run twice with the same name | Refused. Still one app and one key |

## 9. Decisions that apply

A blank "Why" means none was recorded.

| Date | Decision | Why |
|---|---|---|
| 17 Dec | General product, one copy per company. Each company creates and connects its own apps | A shared website is the fuller product but takes more time |
| 18 Dec | One working gateway key per app. The Keys table still keeps cancelled ones | Simpler, and a leaked key is cancelled first anyway |
| 18 Dec | Keep "operator" (whoever installs and runs the gateway, using the settings file) as its own role in the user stories, separate from admin | |
| 18 Dec | If the database is down, requests are blocked with a clear error | |
| 18 Dec | Gateway keys are stored locked (encrypted) with a secret kept in `.env`, not as a hash. The admin can see an app's key any time. Replaces "store only a hash" (17 Dec) and "keys stay scrambled" (earlier today) | Shown once caused problems: a developer added later had no way to get the key |
| 18 Dec | The key itself says whether it's cancelled, so the gateway can check it on every request without searching the audit | Checks must take under 100 ms |
| 18 Dec | Features 1, 2 and 3 store nothing in the database. The model list (model, company, real and demo prices) lives in the settings file; provider keys stay in `.env` | Matches "a second company by changing only the settings file"; old requests keep their own price copies |
| 18 Dec | App names are unique, even after the app is deleted; adding an app with a taken name is refused | |
| 20 Dec | Dashboard frontend: React + Vite | |
| 20 Dec | Backend: FastAPI (Python, async) | |
| 20 Dec | Database: PostgreSQL, installed locally | |
| 20 Dec | Database access: SQLAlchemy (async, asyncpg driver), Alembic for table changes | |
| 20 Dec | Fake provider's name: Northwind AI, model `northwind-1` (still labelled "fake" on the live map) | |
| 20 Dec | The model name in a request decides the company: an OpenAI model goes to OpenAI, an Anthropic model to Anthropic, `northwind-1` to the fake provider. The model is always required; no model is a "bad request" (US-01). Replaces "a request that names no company goes to OpenAI" (US-02, 17 Dec) | |
| 20 Dec | The settings file pairs each model with its backup model at the other company | |
| 20 Dec | The fake provider has a pretend price in the price lists, and each app gets a Northwind AI budget, so every budget rule can be tested for free. No real money is spent. Replaces "a request to the fake provider costs nothing" (US-08a) | |
| 20 Dec | Tests are automated: one command runs every test, the AI writes the test code, I review the test list. Closes open question Q11 | |
| 21 Dec | Companies table gets a `name` column as its id (e.g. "openai"), matching settings.yaml | |
| 21 Dec | Apps' `requests_per_minute` waits for Limits (stage I), not built in batch 3 | |
| 21 Dec | The database itself enforces one working key per app (cancelled keys don't count) | |
| 21 Dec | Gateway keys look like `gw_` + random characters | |
| 21 Dec | One model per real company, and the cheapest one (OpenAI and Anthropic). Answers Q1 in `notes/work/tasks.md`; the exact models come from the companies' price lists. (Logged 22 Dec) | "to not overspend my real money on api credits" |
| 22 Dec | OpenAI's model is `gpt-6-luna` ($0.10 in / $0.50 out per 1M tokens), the cheapest one still running. `gpt-4.1-nano` was shut down by OpenAI on 23 Oct 2026 | |
| 22 Dec | One price per model in the settings file. Known limit: very long prompts really cost more (Claude Haiku 5.5 above 100,000 tokens, `gpt-6-luna` above 272,000) | |
| 22 Dec | Demo prices are 500 times the real prices | |
| 22 Dec | Northwind's pretend price is $0.10 in / $0.40 out per 1M tokens (demo $50 / $200) | |
| 22 Dec | `northwind-1`'s backup is the OpenAI model, `gpt-6-luna`. Closes Q6 in `notes/work/tasks.md` (gap G5). Backup tests cost a little real money | |
| 22 Dec | Apps call `/v1/chat/completions`. A bad request gets error code 400 | |
| 22 Dec | A message can also be sent as a list of text parts, which OpenAI's format allows | |
| 22 Dec | A request that asks for streaming is refused with "streaming is not supported" | |
| 22 Dec | Until tasks 25 and 26, a model whose company isn't connected yet gets error 501, "not implemented yet" | |
| 22 Dec | Two app names are the same if they differ only in capitals, spaces or hyphens: "Survey chat" and "survey-chat" can't both exist. Closes clash 11 in `notes/work/tasks.md` for names; the request ID form is still open | |
| 22 Dec | Apps' `tokens_per_minute` and `max_running` wait for the Limits stage too, like `requests_per_minute` | |
| 22 Dec | Apps' `requests_per_minute`, `tokens_per_minute` and `max_running` are saved when an app is added (task 44), and start refusing requests in tasks 74–76. Replaces "wait for the Limits stage" (21 and 22 Dec), which clashed with the New app form having everything (19 and 20 Dec) | |
| 22 Dec | Symbols don't count in app names either: only letters and numbers are compared, so "Survey chat!" is refused when "Survey chat" exists. In the request ID, everything that isn't a letter or a number becomes a hyphen. Closes the rest of clash 11 in `notes/work/tasks.md` | |
| 22 Dec | An app name needs at least one letter or number, also when renaming. A name like "!!!" is refused | |
| 22 Dec | A gateway key is `gw_` + 43 random characters | |
| 22 Dec | If the database is down when the gateway starts, it still starts, `/health` says "down", and the Companies table is filled once the database is back | |
| 22 Dec | The status page from task 4 goes away when the real dashboard arrives (task 33) | |
| 22 Dec | When the status page can't reach the gateway, it shows v4's "Can't reach the gateway" message with a "Try again" button | |
| 22 Dec | The settings file is `settings.yaml`, `SETTINGS_FILE` can point to another one, the dashboard runs on port 5173, and the gateway only accepts connections from this laptop | |

## 10. Tasks

#### 1. The backend starts

- **Build:** a FastAPI app with one address, `/health`.
- **Done when:** I start the gateway, open `/health` and see "ok".
- **From:** stack (20 Dec)
- **Note:** the page answers `"status":"ok"`, with the company name and the database next to it.

#### 2. Settings file

- **Build:** one settings file with the company name, port and database address. The gateway reads it when it starts. Secrets stay in `.env`.
- **Done when:** I change the port in the settings file and restart → it runs on the new port. I remove the file → it stops with a clear message, not a crash.
- **From:** scope "one copy per company", US-NF1

#### 3. Database connected

- **Build:** connect to local PostgreSQL through SQLAlchemy. Set up Alembic (the tool that changes tables) with an empty first step. `/health` also reports the database.
- **Done when:** PostgreSQL running → `/health` says the database is ok. PostgreSQL stopped → it says the database is down.
- **From:** stack (20 Dec)

#### 4. The dashboard starts

- **Build:** a React + Vite page that asks the backend for `/health` and shows the company name and the answer.
- **Done when:** I open the dashboard and see "Veridian Insights · gateway ok". With the backend stopped, it shows a clear error.
- **From:** stack (20 Dec), HLD "the dashboard goes through the backend"

#### 5. Model list and price lists in the settings file

- **Build:** for each model: its name, its company, its backup model at the other company, and its input and output price in the real list and the demo list. One line says which price list is in use.
- **Done when:** at start the gateway prints the models it loaded. An unknown price-list name, or a backup model that isn't in the list → it refuses to start and says why.
- **From:** 18 Dec (model list in the settings file), 20 Dec (backup pairs), HLD (price list picked before start)
- **Note:** the models are in section 5. Q1 (which models) is answered.

#### 6. Fake provider: Northwind AI, normal mode

- **Build:** the fake company (`northwind-1`), called the same way the real ones will be. It sends back a made-up reply in pieces, with tokens in and out.
- **Done when:** a small script sends it "Hi" and prints one full reply plus the token counts.
- **From:** US-08a, 20 Dec (name), HLD

#### 7. One endpoint

- **Build:** one address that takes a request in OpenAI's format, picks the company from the model name, calls it and returns the reply in OpenAI's format. No key and no checks yet.
- **Done when:** curl with `northwind-1` and a message → a reply. No model, no message, or a model that isn't in the list → "bad request" saying what's wrong, and nothing is sent to a company.
- **From:** US-01, US-02, 20 Dec (the model name decides the company)
- **Note:** also refuses streaming, and accepts a list of text parts (22 Dec).

#### 8. Tables: Companies, Apps, Keys

- **Build:** the three tables with their keys and rules from the schema: app name unique, a key belongs to an app, a key says if it's cancelled. Companies are filled from the settings file.
- **Done when:** in the database, a second app with a taken name is refused, and a key for an app that doesn't exist is refused.
- **From:** schema (Apps, Keys, Companies), US-07 [DBMS foreign key]
- **Note:** the name rule ignores capitals, spaces, hyphens and other symbols (22 Dec).

#### 9. Locked keys and a seed script (test helper)

- **Build:** keys are stored locked (encrypted) with a secret from `.env`. A seed script adds one app with one working key and prints the key. `.env.example` gets the new secret's name.
- **Done when:** I run the seed → the app and key rows exist, and the key in the database isn't readable. The printed key isn't in the database as plain text.
- **From:** US-04a, 18 Dec (encrypted, not a hash)

### What changed in round 0

These tasks were built before my 22 Dec picks. `main` and PR 1 are review-only, so the changes are on `pr-2-keys-log-cost`, one commit each (F1 to F6).

| # | Now | Before |
|---|---|---|
| 1 | OpenAI's model is `gpt-6-luna`, also as Haiku's and Northwind's backup | `gpt-4.1-nano`, which OpenAI [shut down](https://developers.openai.com/api/docs/deprecations) on 23 Oct 2026 |
| 2 | Accept a list of text parts | Refused as a bad request |
| 3 | Refuse streaming | Ignored, and a full reply is sent |
| 4 | App names ignore capitals, spaces, hyphens and other symbols, and need at least one letter or number | Only an exact match is refused |
| 5 | Fill Companies once the database is back | Only at the next restart |
| 6 | The error state's text and **Try again** button | "Cannot reach the gateway. Make sure the backend is running." |

## 11. Testing

### Automated

`./test.sh` runs everything. On `main` on 22 Dec: 31 backend tests and 3 dashboard tests, all passing.

| What | Checked by |
|---|---|
| `/health` with the database up and down | `test_health_and_settings.py` |
| Port read from the settings file, missing file stops cleanly | `test_health_and_settings.py` |
| Models load and are printed, bad price list and bad backup refused | `test_batch2_endpoint.py` |
| Northwind answers in pieces with token counts | `test_batch2_endpoint.py` |
| A reply in OpenAI's format; 4 kinds of bad request, and nothing is sent to a company | `test_batch2_endpoint.py` |
| Name, key and one-working-key rules; companies filled once | `test_batch3_tables.py` |
| Keys locked and unlocked; bad or missing secret; the seed | `test_batch3_keys.py` |
| Dashboard: ready, database down, gateway stopped | `App.test.tsx` |

Added in round 0:

| What | Checked by |
|---|---|
| Text parts accepted and joined with a line break; a part that isn't text refused | `test_batch2_endpoint.py` |
| Streaming refused, saved, nothing sent | `test_batch5_request_log.py` |
| "Survey chat" / "survey-chat" / "SURVEY CHAT!" are one name; "!!!" and "invalid" refused, also by the database | `test_app_names.py` |
| Companies filled after the database comes back | `test_batch3_tables.py` |
| **Try again** loads the page | `App.test.tsx` |

### By hand

Start the gateway, from `backend/`:

```bash
uv run alembic upgrade head
```

```bash
uv run python -m app.main
```

Start the dashboard, from `frontend/`:

```bash
npm run dev
```

| Task | Do | See |
|---|---|---|
| 1 | Open `http://127.0.0.1:8000/health` | `"status":"ok"` |
| 2 | Change `port`, restart. Then rename the file and restart | The new port. Then a clear message |
| 3 | `brew services stop postgresql@17`, reload `/health`, then `start` it again | "down", then "ok" |
| 4 | Open `http://localhost:5173`. Stop the gateway and reload | The company name and "gateway ok". Then the error with **Try again**. *(From PR 5 on: the Login page. Then the same error)* |
| 5 | Set `price_list: abc` and restart | It refuses and says why |
| 7 | The curl below. Then remove the model from it | A reply. Then "model is required" |
| 8 | In `psql llm_gateway`: `insert into apps(name) values ('App 1');` when App 1 exists, then `insert into keys(key, app_id) values ('x', 9999);` | Both refused |
| 9 | `uv run python -m scripts.seed --name "My app"`, then `select key from keys;` | A printed `gw_…` key. The database shows different, unreadable text |

```bash
curl http://127.0.0.1:8000/v1/chat/completions -H "Content-Type: application/json" -d '{"model":"northwind-1","messages":[{"role":"user","content":"Hi"}]}'
```

## 12. What I have to do

**Decisions:** none left for these tasks. My 16 picks from 22 Dec are used here.

**Keys:** `GATEWAY_KEY_SECRET` in `.env`. `.env.example` has the command that makes one. No real company keys or credits are needed yet.

**Checks:** the "By hand" table, after the six changes are made.

**Be ready to explain in review:**

- Why keys are encrypted and not hashed: a developer added later had no way to get the key when it was shown once.
- Why the price list is picked before starting: totals never mix real and demo prices.
- Why the fake company is called like a real one: tests use the real path.
- Why an app has an id and not just its name: the name can change.
- Why the database enforces the rules too: no reason is recorded for "one working key per app". Have my own answer ready.
