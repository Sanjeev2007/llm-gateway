# Key check, request log and cost (tasks 10–15)

> **Phase 1.** Written 22 Dec 2026 by AI from my notes. Requirements, stories and "Done when" lines are copied word for word.
> If this file and the [decisions log](../../log/02-decisions-log.md) disagree, the log wins.
> **Status:** built on the branch `pr-2-keys-log-cost` (draft PR 2), not on `main` yet.
> All questions for these tasks are answered (22 Dec). The picks are in section 9.
>
> **Changed 24 Dec, built 25 Dec** ([file 11](11-phase-1-feedback-tasks-114-144.md)). This file describes the app as it was before. Where it differs, these points win:
> - A key is found by a fingerprint, not by decrypting every key (120)
> - "Company" becomes "provider" everywhere (115, 116), and tables and columns get new names, listed in [07-schema-table-format](../07-schema-table-format.md) (118–123)
> - The backend files move into folders by type (114)

## 1. Goal

Every request needs a working gateway key. Every request is saved, also the refused ones, with its ID, tokens and exact cost. Every error says what happened. The fake company can fail in seven ways, so each failure can be tested for free.

## 2. Scope

| In | Not in, and where it is |
|---|---|
| Checking the key before anything else | Creating and cancelling keys on the dashboard (tasks 46 and 48) |
| Saving every request: started, done, failed, refused | Showing requests on the dashboard (tasks 65 and 66) |
| One part per try at a company, with tokens, prices and real cost | The demo cost (task 21) and charging a budget (task 19) |
| One shape for every error, with the request ID | Retry and backup (tasks 67–70) |
| Northwind's other 7 modes, set through one address | Making that address admin-only (task 31) and in the audit (task 60) |
| | Giving up on a silent company after 10 seconds (tasks 71 and 72) |
| | Charging a half-written reply (task 73) |

## 3. Requirements and user stories

### Requirements

| # | Feature | It must | Test |
|---|---|---|---|
| 4 | Gateway key per app | Only an admin can create or cancel a key. The key is stored locked (encrypted), not as a hash, and an admin can see it at any time (changed 19 Dec: was "shown once"; decided 18 Dec). A cancelled or wrong key is refused | Cancel a key, and the next request fails |
| 5 | Cost per request | Work out cost from tokens in, tokens out and that model's price. Keep all the decimals. Two price lists, real and demo: the one in use counts towards budgets, and a request shows both costs | The real cost matches one worked out by hand (changed 18 Dec: the demo cost isn't checked by hand), and a $0.0002 request isn't saved as $0 |
| 7 | Request log | Save every request, including blocked and failed ones: ID, app, model, status, tokens, cost, time taken, plus the full prompt and reply | Send 10 mixed requests, find 10 rows |
| 8 | Fake provider | Act like a real one and, on command, answer normally, be slow, never start, stop halfway, give errors, say "too many requests", say "out of money" or say the request is written wrong. Costs no real money: it has a pretend price and its own budget per app, so budgets can be tested on it (changed 20 Dec: was "costs nothing", 6 modes). A switch makes the gateway treat a real company as down | Switch to each mode and see that behaviour. Mark OpenAI as down, and the real Anthropic answers |

How well it should work:

- **Clear:** every error says what happened, e.g. "over budget", not just "error"
- **Safe:** passwords and keys are never stored or shown in plain form where they don't need to be
- **If the database is down:** requests are blocked with a clear error
- **If the gateway is down:** the app shows "AI is unavailable, try again", and the gateway is restarted
- **Fast:** the gateway's own checks add less than 100 ms

Database topic used here:

| # | Database topic | What it means for this project |
|---|---|---|
| 7 | Indexing | Indexes on the columns that are searched or joined often |

| # | Built in this file | Built elsewhere |
|---|---|---|
| 4 | Refusing wrong and cancelled keys | Storing keys: task 9. Create, see and cancel: tasks 46–48 |
| 5 | The real cost of each part | Price lists: task 5. Demo cost: task 21 |
| 7 | Saving everything | Showing it: tasks 65 and 66 |
| 8 | The 7 other modes | Normal mode: task 6. Mode on the dashboard: tasks 60 and 64. Outage switch: task 61 |

### User stories

#### US-04c: Wrong key

**As an** app developer, **I want** a clear error when my key is wrong, **so that** I can tell a key problem from an AI problem.

- **Given** a request with a missing or made-up key, **when** it reaches the gateway, **then** it's refused with "invalid key", before any limit or budget check.

- **US-04b** **Given** a working key, **when** I cancel it, **then** the next request with that key is refused with "key cancelled".

*Cancelling from the dashboard is task 48. Here a key is marked cancelled in the database by hand.*

#### US-05 Cost per request

**As an** admin, **I want** each request's cost worked out from its tokens and the model's price, **so that** I know what every app is spending.

- **Given** a reply with known tokens in and out, **when** the cost is saved, **then** it matches (tokens in × input price) + (tokens out × output price), worked out by hand.
- **Given** a request that costs $0.0002, **when** it's saved, **then** it's stored with all its decimals, not as $0. It's only rounded when shown on screen.
- **Given** the operator chose the demo price list in the settings file, **when** a request finishes, **then** the demo cost counts towards the budget, and the request shows both the demo cost and the real cost.
- **Given** the demo price list is in use, **when** anyone opens the dashboard, **then** it says "Demo prices".
- **Given** the gateway is running, **when** anyone looks on the dashboard, **then** there's no way to switch price list (only the operator can, in the settings file, before starting).

*Here: the first two lines, for the real cost. The demo price list is task 21. The "Demo prices" label is on the pages in tasks 58, 65 and 66.*

#### US-07 Log of every request

**As an** admin, **I want** every request saved, including blocked and failed ones, **so that** I can see exactly what happened to any request.

- **Given** 10 requests (some fine, some blocked, some failed), **when** I look at the request log, **then** there are 10 rows.
- **Given** a request comes in, **when** it gets its ID, **then** the ID looks like `app1_20261217_163045_8f3k` (app, date, time, random part).
- **Given** a request is about to be sent to a company, **when** it's saved, **then** its status is "started". It changes to "done" or "failed" when the reply is saved.
- **Given** a finished request, **when** I open it, **then** I see its ID, app, company, model, status, tokens, cost, time taken, and the full prompt and reply.
- **[DBMS: foreign key]** **Given** an app or key that doesn't exist, **when** something tries to save a request for it, **then** the database refuses it.
- **[DBMS: update anomaly]** **Given** an admin renames an app, **when** I open its old requests, the usage page and the audit, **then** they all show the new name, because the name is stored in one place. Only the old request IDs keep the old name, since an ID never changes. *(Changed 19 Dec: renaming was confirmed on 18 Dec, so the "?" is gone.)*

*Here: everything except opening a request on screen (task 66) and renaming (task 45).*

#### US-08a: Fake provider

**As an** app developer testing the gateway, **I want** a fake company that misbehaves on command, **so that** I can test every failure without spending real credit.

- **Given** the fake provider is set to a mode (normal, slow, never starts, stops halfway, error, "too many requests", "out of money", "written wrong"), **when** a request goes to it, **then** it behaves that way. *(Changed 20 Dec: "out of money" and "written wrong" added, so every line of US-13 can be tested on it.)*
- **Given** any request to the fake provider, **when** it's done, **then** it costs no real money. It has a pretend price in the price lists, and each app has a Northwind AI budget, so every budget rule can be tested on it. *(Changed 20 Dec: was "it costs nothing".)*
- **Given** the fake provider, **when** the gateway calls it, **then** it's called the same way as OpenAI and Anthropic, so tests use the real path.
- **Given** I'm an admin, **when** I open the Companies page on the dashboard, **then** the fake provider has its own box, where I pick a mode and press Save. *(Added 19 Dec, from the 19 Dec decisions "The admin sets the fake provider's mode on the dashboard" and "The Companies page has two boxes".)*
- **Given** I change the fake provider's mode, **when** I press Save, **then** the change goes in the audit. *(Added 19 Dec, from the 19 Dec decision "pick a mode, then press Save; the change goes in the audit".)*
- **Given** I'm a viewer, **when** I open the Companies page, **then** I see the fake provider's mode, but no buttons. *(Added 19 Dec, from the 19 Dec decision "Viewers see it without buttons".)*
- **Given** the fake provider is set to any mode, **when** the gateway restarts, **then** the mode isn't kept and it goes back to answering normally. *(Added 19 Dec, from the 18 Dec decisions "The fake provider's mode isn't kept: after a restart it goes back to its default mode" and "The fake provider's default mode, after a restart, is to answer normally".)*

*Here: the modes, and going back to normal after a restart. The Companies page and the audit: tasks 60 and 64. The budget: task 16.*

#### US-NF2 Clear errors

**As an** app developer, **I want** every error to say what happened, **so that** I know what to fix.

- **Given** any refused or failed request, **when** the app gets the error, **then** it says why ("over budget", "too many requests", "too many at once", "invalid key"…) and includes the request ID.

#### US-NF3 When the gateway or database is down

**As an** app user, **I want** a plain message when the AI can't be reached, **so that** I know to try again instead of waiting.

- **Given** the gateway is down, **when** the app tries to call it, **then** the app shows "AI is unavailable, try again".
- **Given** the database is down, **when** a request comes in, **then** it's refused with a clear error and not sent to a company.

*The database line is built in task 96 (Phase 2). The gateway line was built with Survey chat (task 102).*

#### US-NF4 Fast

**As an** app user, **I want** the gateway to add almost no delay, **so that** the app feels as fast as calling the AI directly.

- **Given** a normal request, **when** I measure the time spent in the gateway's own checks, **then** it's under 100 ms.

*Measured in task 97 (Phase 2).*

## 4. How it works

```mermaid
flowchart TD
    R[Request arrives, the time is noted] --> K{Key found?}
    K -->|no| A[Saved as refused: invalid key<br/>ID starts with invalid_]
    K -->|yes| C{Key cancelled?}
    C -->|yes| B[Saved as refused: key cancelled]
    C -->|no| V{Request written correctly?}
    V -->|no| D[Saved as refused: bad request, what's wrong]
    V -->|yes| S[Saved as started, with its first part]
    S --> P[Call the company]
    P -->|full reply| E[Part gets tokens and cost<br/>Request is done]
    P -->|fails| F[Part gets the error<br/>Request is failed: provider failed]
    E --> G[Reply to the app]
    F --> H[Error to the app, with the request ID]
```

1. **Key first.** The app sends `Authorization: Bearer gw_…`, the header OpenAI's own libraries send. The stored keys are encrypted, so the database can't look one up. Every key is unlocked and compared. **From task 120** the key is found by a fingerprint with one lookup, and nothing is decrypted.
2. **Then the request itself:** a model, a message, no streaming, a model from the list.
3. **Save as `started` before calling the company.** A crash still leaves a record.
4. **Call the company** and collect the reply in pieces.
5. **Save the end in one step:** the part's tokens and cost, and the request's status, reply and time.
6. **Answer the app** with the reply or the error.

### Request ID

`survey-chat_20261221_101500_8f3k`: app, date, time, 4 random characters.

- The app's name is in lowercase with hyphens. Anything that isn't a letter or a number becomes a hyphen. Symbols don't count when names are compared either, so "Survey chat!" is refused when "Survey chat" exists, and no two apps' IDs start the same.
- Date and time are the laptop's own.
- A made-up key gives `invalid_20261221_101500_8f3k`. No app can be called "invalid".
- If an ID is taken, another random part is tried.
- An ID never changes, even if the app is renamed.

### Statuses

| Status | Meaning |
|---|---|
| `started` | Sent on, waiting for the reply |
| `done` | Answered |
| `failed` | The company couldn't answer |
| `refused` | Stopped by a check. No company was called |

### Cost of a part

`(tokens in × input price) + (tokens out × output price)`, with prices per 1 million tokens. All decimals are kept. Example: 1,000 in and 500 out on `northwind-1` = 1,000 × 0.10 / 1,000,000 + 500 × 0.40 / 1,000,000 = **$0.0003**.

The prices are copied onto the part, so a later price change never changes an old request.

### Northwind's modes

| Mode | What it does | What the app sees in Phase 1 |
|---|---|---|
| normal | Answers | The reply |
| slow | Up to 2 seconds before each word, 20 seconds at most | The reply, late |
| never starts | Says nothing, ever | Nothing, until the app gives up. Fixed by task 71 |
| stops halfway | Half the words, then silence | The same. Fixed by task 72 |
| error | Fails at once: server error | provider failed |
| too many requests | Fails at once | provider failed |
| out of money | Fails at once | provider failed |
| written wrong | Fails at once | provider failed. Task 70 changes it to "written wrong" |

The mode is kept in memory only. After a restart it's normal.

## 5. Data

### `requests`

| Column | What it holds |
|---|---|
| `request_id` | Primary key |
| `key_id` | The key that sent it. Must exist. Empty for a made-up key |
| `status` | started, done, failed or refused. The database refuses anything else |
| `reason` | Why it was refused or failed, in plain words. Empty otherwise |
| `prompt` | The full request the app sent |
| `reply` | The full reply. Empty if there was none |
| `sent_at` | When it reached the gateway |
| `received_at` | When the reply came back. Empty if none did |

`reserved_amount` is added in task 18.

Not stored, because it can be read or worked out:

- **App:** read through the key.
- **Time taken:** `received_at` − `sent_at`.
- **Model, tokens and cost:** on the parts.

`status` and `reason` are deliberate copies: quicker to show and search. They're written once, at the end.

Indexes: `status`; `key_id` with `sent_at`; `sent_at`.

### `parts`

One row per try at a company.

| Column | What it holds |
|---|---|
| `id` | Primary key |
| `request_id` | Must exist |
| `company` | Must exist |
| `started_at`, `ended_at` | When this try ran |
| `failed` | Yes or no |
| `error` | The company's error. Empty if it worked |
| `model` | The model used |
| `tokens_in`, `tokens_out` | What the company counted |
| `input_price`, `output_price` | The real prices at that time, in dollars per 1 million tokens |
| `real_cost` | Worked out once, all decimals kept |

`demo_cost` is added in task 21. Index: `request_id`.

| How the try ended | Model and prices | Tokens and cost |
|---|---|---|
| Full reply | Filled | Filled |
| Failed before any word | Empty | Zero |
| Broke off halfway | Filled | Empty, meaning unknown, until task 73 |

## 6. API

### `POST /v1/chat/completions`

The request is the same as before, plus the key:

```
Authorization: Bearer gw_…
```

The reply's `id` is now the request ID. Every error has one shape:

```json
{ "error": { "type": "invalid_key", "message": "invalid key", "request_id": "invalid_20261221_101500_8f3k" } }
```

| Error | Code | Saved as |
|---|---|---|
| bad request: what's wrong | 400 | refused |
| invalid key (missing or made up) | 401 | refused |
| key cancelled | 401 | refused |
| provider failed | 502 | failed |
| provider '…' is not implemented yet (until tasks 25 and 26) | 501 | refused |
| database down, try again | 503 | Can't be saved |

The message is the same text as `reason` on the row.

### Northwind's mode

| | |
|---|---|
| Address | `PUT /api/companies/northwind/mode` |
| In | `{ "mode": "error" }`: one of `normal`, `slow`, `never_starts`, `stops_halfway`, `error`, `too_many_requests`, `out_of_money`, `written_wrong` |
| Out | `{ "mode": "error" }` |
| Error | An unknown mode is refused and changes nothing |

**Known gap:** anyone who can reach the gateway can set the mode until task 31 makes it admin-only.

## 7. UI

Doesn't apply. There are no screens in these tasks: I test with curl and look in the database.

## 8. Failures and edge cases

| What happens | Result |
|---|---|
| Part of a real key | invalid key |
| A wrong key and a broken request together | invalid key: the key is checked first |
| A stored key locked with another secret | It's skipped and a warning goes in the server log. Other apps still work |
| Odd characters in a message | Cleaned so the row can be saved |
| Two requests in the same second from one app | Different random part, so different IDs |
| Saving a request for a key that doesn't exist | The database refuses it |
| The company fails before any word | Part failed, zero tokens, zero cost. Request failed, "provider failed" |
| The gateway crashes mid-reply | The row stays `started` until task 20 cleans it up |
| The database is down | Refused with 503, "database down, try again". Nothing sent to a company. Built in task 96 (Phase 2). **Known gap until then:** the app gets a plain server error |
| Many keys | Every key is unlocked on each request, so the check slows as keys grow. Measured in task 97 (under 100 ms). **From task 120** this is one lookup |

## 9. Decisions that apply

A blank "Why" means none was recorded.

| Date | Decision | Why |
|---|---|---|
| 17 Dec | Request log keeps the full prompt and reply, plus the useful info saved separately | To get meaningful info out of it |
| 18 Dec | One working gateway key per app. The Keys table still keeps cancelled ones | Simpler, and a leaked key is cancelled first anyway |
| 18 Dec | If the database is down, requests are blocked with a clear error | |
| 18 Dec | Old requests show the app and the key that sent them (kept, as in US-04b and to-do fix 3) | |
| 18 Dec | A request keeps the cost it had at the time. A later price change in the settings file doesn't change old requests | It cost what it cost when it was sent |
| 18 Dec | With the real price list in use, requests have no demo cost. Both costs only when the demo price list is in use | The demo cost is only there for the demo |
| 18 Dec | A request shows its tokens in, tokens out and model, and the model's input and output prices at the time, so its cost can be checked by hand even after prices change | Test for feature 5: costs match a sum done by hand |
| 18 Dec | Only the real cost is checked by hand. Requirement 5's test changed from "both costs" | The demo cost is only for the showcase |
| 18 Dec | A refused request shows it was refused and why. The reason is stored as plain words, like "out of money" | Simple to read |
| 18 Dec | "Invalid key" is just another refusal reason, not its own mark | One place for every reason |
| 18 Dec | A failed request also has a reason in plain words, like "provider failed". Which company failed and how is left to the trace (feature 16) | |
| 18 Dec | A request stores when it was sent and when the reply came back. Time taken is worked out as the difference, not stored | Each fact in one place |
| 18 Dec | The fake provider's mode isn't kept: after a restart it goes back to its default mode | It's only for tests |
| 18 Dec | The key itself says whether it's cancelled, so the gateway can check it on every request without searching the audit | Checks must take under 100 ms |
| 18 Dec | A request that used two companies keeps how much each one used. The total is worked out from the parts, not stored | Each part can be checked by hand and charged to its own budget |
| 18 Dec | Each company's part of a request keeps its model, tokens in, tokens out, prices at that time, and how much it used | Can be checked by hand |
| 18 Dec | Model, tokens, prices and cost are kept only in each company's part of a request, not on the request itself, even when only one company was used | Each fact in one place |
| 18 Dec | Each part of a request keeps when it started; the earlier part went first | Order of parts can be told later |
| 18 Dec | A part is one try: a retry at the same company is a part of its own. When it was retried is read from the next part's start time | |
| 18 Dec | A try that failed before writing anything shows model and prices empty, tokens zero, cost zero | |
| 18 Dec | Status and reason stay on the request as deliberate copies (denormalization), even though the checks and parts could give them | Clearer and faster to show and search. Written once, never changed, so they can't drift |
| 18 Dec | Each part keeps when it ended; how long it took is worked out | |
| 18 Dec | Demo cost is kept on each part, like the real cost; the request's demo total is added up from the parts | Each fact in one place |
| 18 Dec | Made-up-key request IDs start with the word invalid (invalid_20261217_163045_8f3k). "invalid" is a reserved app name | Works in links (no #, %, $); can't clash with a real app |
| 18 Dec | A request doesn't store its app; it's read from the key | The key always tells the app (3NF: no app → key → request copy) |
| 18 Dec | Apps can be renamed; old request IDs keep the old name (a snapshot) | IDs never change |
| 18 Dec | The fake provider's default mode, after a restart, is to answer normally | |
| 18 Dec | Requests with a made-up key are saved too, marked as "invalid key" | Requirement 7: save every request, including blocked ones |
| 18 Dec | Requests with a made-up key get an ID with an "invalid" marker where the app normally goes, then date, time and random part (exact marker still open) | There's no app to start the ID with, but the ID should still make sense when searching |
| 20 Dec | The fake provider has a pretend price in the price lists, and each app gets a Northwind AI budget, so every budget rule can be tested for free. No real money is spent. Replaces "a request to the fake provider costs nothing" (US-08a) | |
| 20 Dec | Fake provider modes: normal, slow, never starts, stops halfway, error, too many requests, out of money, written wrong (8). The v4 dropdown's wording changes to match | |
| 22 Dec | One price per model in the settings file. Known limit: very long prompts really cost more (Claude Haiku 5.5 above 100,000 tokens, `gpt-6-luna` above 272,000) | |
| 22 Dec | Northwind's pretend price is $0.10 in / $0.40 out per 1M tokens (demo $50 / $200) | |
| 22 Dec | Apps call `/v1/chat/completions`. A bad request gets error code 400 | |
| 22 Dec | Until tasks 25 and 26, a model whose company isn't connected yet gets error 501, "not implemented yet" | |
| 22 Dec | Two app names are the same if they differ only in capitals, spaces or hyphens: "Survey chat" and "survey-chat" can't both exist. Closes clash 11 in `notes/work/tasks.md` for names; the request ID form is still open | |
| 22 Dec | A gateway key is `gw_` + 43 random characters | |
| 22 Dec | Apps send their key in the header `Authorization: Bearer gw_…` | |
| 22 Dec | A bad key gets error code 401, whether it's missing, made up or cancelled | |
| 22 Dec | When the AI company fails, the app gets error code 502 | |
| 22 Dec | Symbols don't count in app names either: only letters and numbers are compared, so "Survey chat!" is refused when "Survey chat" exists. In the request ID, everything that isn't a letter or a number becomes a hyphen. Closes the rest of clash 11 in `notes/work/tasks.md` | |
| 22 Dec | Request IDs and budget dates use the laptop's own time | |
| 22 Dec | When the database is down, a request gets error code 503, "database down, try again" | |
| 22 Dec | Prices on a request's part are saved per 1 million tokens, as in the settings file | |
| 22 Dec | Northwind's slow mode waits up to 2 seconds before each word, 20 seconds at most in total | |
| 22 Dec | A "not implemented yet" request (501) is saved as refused, because no company was called | |

## 10. Tasks

#### 10. Key check

- **Build:** every request must carry a gateway key. The gateway finds the key and its app before anything else.
- **Done when:** the seeded key → a reply. No key or a made-up key → "invalid key". A key I mark cancelled in the database → "key cancelled".
- **From:** US-04c, US-04b

#### 11. Request log: ID, started, done

- **Build:** the Requests table. Each request gets an ID (app, date, time, random part). It's saved as "started" before the company is called, then "done" or "failed" with the reply and both times.
- **Done when:** one request → one row, an ID like `survey-chat_20261221_101500_8f3k`, status "done", full prompt and reply. Saving a request for a key that doesn't exist is refused by the database.
- **From:** US-07, schema (Requests)

#### 12. Refused requests are saved too

- **Build:** status "refused" with the reason in plain words. A made-up key gets an ID starting with `invalid_` and no key. "invalid" can't be used as an app name.
- **Done when:** a made-up key → a row `invalid_…`, refused, "invalid key". A cancelled key → a row, refused, "key cancelled". A request with no model → a row, refused, "bad request". 3 requests of mixed kinds → 3 rows.
- **From:** US-07, 18 Dec (invalid IDs, reasons in plain words)

#### 13. Parts and cost

- **Build:** the Parts table. Each try at a company is one part: company, model, tokens in and out, the prices at that time, the real cost, start and end. Costs keep all their decimals.
- **Done when:** after one request, its part's cost equals (tokens in × input price) + (tokens out × output price), worked out by hand. A $0.0002 request isn't saved as $0. I change a price in the settings file and restart → the old part still shows its old prices and cost.
- **From:** US-05, schema (Parts), 20 Dec (the fake provider has a pretend price)

#### 14. Clear errors with the request ID

- **Build:** one shape for every error the app gets: the reason and the request ID.
- **Done when:** each error so far (bad request, invalid key, key cancelled) comes back with its reason and request ID, and the same reason is on the saved row.
- **From:** US-NF2

#### 15. Fake provider: the other modes

- **Build:** the modes slow, never starts, stops halfway, error, too many requests, out of money, written wrong. One backend address sets the mode (the Companies page will use it later). The mode isn't saved: after a restart it's back to normal.
- **Done when:** I set each mode and send a request → I see that behaviour. I restart → it answers normally again.
- **From:** US-08a, 20 Dec (8 modes), 18 Dec (mode isn't kept)

### What changed in round 0

| # | Now | Before |
|---|---|---|
| 1 | The six changes from tasks 1–9 | See that file's section 10 |
| 2 | A company that isn't connected yet: "not implemented yet", 501, saved as refused (22 Dec) | "provider failed", 502 |

## 11. Testing

### Automated

| What | Test |
|---|---|
| A working key gets a reply; missing, made-up, partial and cancelled keys are refused and nothing is sent | Key check tests |
| Saved as started before the company is called; one done row with prompt and reply | Request log tests |
| 3 mixed requests give 3 rows with the same reason as the error | Request log tests |
| A taken ID gets another random part; IDs are lowercase and in local time | Request log tests |
| The database refuses an unknown status and a missing key | Request log tests |
| Cost equals the sum by hand; tiny costs keep all decimals; a price change leaves old parts alone | Parts tests |
| A failed try has no model, no prices and zero cost; a half-written one has unknown cost | Parts tests |
| Each mode behaves as named; an unknown mode is refused; a restart goes back to normal | Mode tests |
| A company that isn't connected yet: 501, saved as refused, no part | Request log tests |

The database being down is tested in task 96.

### By hand

In `backend/`, make a key first:

```bash
uv run python -m scripts.seed --name "Survey chat"
```

```bash
curl http://127.0.0.1:8000/v1/chat/completions -H "Authorization: Bearer YOUR_KEY" -d '{"model":"northwind-1","messages":[{"role":"user","content":"Hi"}]}'
```

| Task | Do | See |
|---|---|---|
| 10 | Send with the key, with no key, with a made-up key. Then `update keys set cancelled = true;` and send again | A reply, invalid key, invalid key, key cancelled |
| 11, 12 | `select request_id, status, reason from requests;` | One row per request, with the same reasons |
| 13 | `select tokens_in, tokens_out, input_price, output_price, real_cost from parts;` Work one out. Change a price, restart, look again | The same cost. The old part didn't change |
| 14 | Compare each error's `request_id` with the rows | They match |
| 15 | Set each mode with the curl below and send a request. Restart | Each behaviour. Then normal |

```bash
curl -X PUT http://127.0.0.1:8000/api/companies/northwind/mode -H "Content-Type: application/json" -d '{"mode":"error"}'
```

*From PR 5 on (task 31), only an admin can change the mode. Log in first with `curl -c /tmp/admin-cookie.txt http://127.0.0.1:8000/api/login -H "Content-Type: application/json" -d '{"username":"…","password":"…"}'`, add `-b /tmp/admin-cookie.txt` to the curl above, and delete the file afterwards: it holds a working login.*

## 12. What I have to do

**Decisions:** none left for these tasks. My picks from 22 Dec are used here.

**Keys and credits:** none needed. Northwind is free.

**Checks:** the "By hand" table, after the code changes in section 10, then mark PR 2 ready.

**Be ready to explain in review:**

- Why the request is saved before the company is called: a crash still leaves a record.
- Why every key is unlocked and compared: encrypted keys can't be looked up. The cost is that it gets slower with many keys. (Until task 120. Then: why a fingerprint, in file 11.)
- Why the app isn't stored on the request: the key always tells the app.
- Why prices are copied onto the part, though facts are normally stored once: prices change, and the part must show what was paid then.
- Why status and reason are copies on purpose: clearer and faster to show and search.
