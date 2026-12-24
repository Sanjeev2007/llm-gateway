# Budgets (tasks 16–24)

> **Phase 1.** Written 22 Dec 2026 by AI from my notes. Requirements, stories and "Done when" lines are copied word for word.
> If this file and the [decisions log](../../log/02-decisions-log.md) disagree, the log wins.
> **Status:** not built. Tasks 16–19 were tried on the branch `backup-undone-22-dec`, with choices I never approved.
> All questions for these tasks are answered (22 Dec). The picks are in section 9.
>
> **Changed 24 Dec, built 25 Dec** ([file 11](11-phase-1-feedback-tasks-114-144.md)). This file describes the app as it was before. Where it differs, these points win:
> - "Company" becomes "provider" everywhere (115, 116), and tables and columns get new names, listed in [07-schema-table-format](../07-schema-table-format.md) (118–123)
> - The backend files move into folders by type (114)

## 1. Goal

Each app has its own budget at each company. Money is set aside before a request is sent and the real cost is charged after. Two requests with money for one: exactly one passes. All of it is built and tested on Northwind AI, so no real money is spent. **This is where ACID is used (the mentor's must).**

## 2. Scope

| In | Not in, and where it is |
|---|---|
| Budgets and their months | Setting a budget from the dashboard (task 52) |
| Short replies unless the app asks for a long one | Seeing budgets on the app's page (task 58) |
| Check and reserve, settle, crash recovery | Reserving at the backup company (tasks 62 and 69) |
| Charging demo prices | Charging a half-written reply (task 73, Phase 2) |
| Monthly top-up, stop after 3 months, start again | Budget alerts and the 3-month alert (tasks 88–90, Phase 2) |

## 3. Requirements and user stories

### Requirements

| # | Feature | It must | Test |
|---|---|---|---|
| 5 | Cost per request | Work out cost from tokens in, tokens out and that model's price. Keep all the decimals. Two price lists, real and demo: the one in use counts towards budgets, and a request shows both costs | The real cost matches one worked out by hand (changed 18 Dec: the demo cost isn't checked by hand), and a $0.0002 request isn't saved as $0 |
| 6 | Budget per app (ACID) | Give each app a separate monthly budget per company. Once one is spent, block that app from that company with a clear error, without affecting other apps. The app can choose the other company | Two requests together, money for one: exactly one passes |

How well it should work:

- **Correct:** spending stays right even when requests arrive together
- **Fast:** the gateway's own checks add less than 100 ms
- **Clear:** every error says what happened, e.g. "over budget", not just "error"

Database topic used here:

| # | Database topic | What it means for this project |
|---|---|---|
| 8 | Transactions and ACID | Changes that belong together (e.g. a request and its spending) succeed or fail together, so spending stays right |

### User stories

#### US-06a: Set a budget

**As an** admin, **I want** to give each app its own budget for each company, **so that** one app can't use up everyone's money.

- **Given** I'm an admin, **when** I set an app's OpenAI monthly amount to $50 and its Anthropic monthly amount to $20, **then** both are saved separately and go in the audit.
- **Given** an app has $20 of its OpenAI budget left at the end of a month, **when** the next month's top-up comes, **then** the monthly $50 is added on top, so it has $70. Unspent money carries over. *(Changed 19 Dec: was "spending starts again from $0". Decided 18 Dec.)*
- **Given** I set a new budget on 15 December, **when** its next top-up comes, **then** it comes on 15 January: the same day each month, counted from the day the budget was set. *(Added 20 Dec.)*
- **Given** a month has ended, **when** I open the app's budget, **then** I still see that month's spending and what was added that month.
- **Given** an app has $35 left in March, **when** I change its monthly amount from $50 to $20, **then** what's left stays $35, the new $20 is added at the next top-up ($55 in April), and March still shows $50 added.
- **Given** an app was given $50 this month and has $35 left, **when** I raise its monthly amount to $80, **then** $65 is left at once and this month shows $80 added. Lowering it and raising it again adds nothing more. *(Added 23 Dec.)*
- **Given** an app's budget for a company hasn't been used for 3 months, **when** the 3 months pass, **then** the admins get an alert, on the dashboard and by email, and the monthly top-up for that budget stops by itself. *(Dashboard and email: decided 19 Dec.)*
- **Given** an app's top-up has stopped, **when** it sends requests, **then** it can still spend what's left.
- **Given** an app's top-up has stopped, **when** what's left reaches $0 (say on 10 May), **then** the top-up starts again, the $50 is added straight away, and from then on it comes on that date each month (10 June, not 1 June). So a budget's month doesn't always start on the 1st. "Reaches $0" means the money left can't cover a request: the $50 is added straight away and that request goes through. *(Decided 20 Dec.)*
- **Given** I open an app's budget, **when** requests are still waiting for a reply, **then** I see the money left and, separately, the money reserved by those requests.
- **Given** an admin deletes an app (US-07), **when** its next top-up date comes, **then** nothing is added: a deleted app's budgets stop topping up. *(Added 19 Dec, decided 18 Dec.)*

*Here: the top-up rules. Setting amounts and the audit: task 52. Seeing them: task 58. Deleted app: task 51. The 3-month alert itself: tasks 88–90.*

#### US-06b: Blocked when it runs out

**As an** admin, **I want** an app to be blocked from a company once its budget there is spent, **so that** spending never goes over the limit I set.

- **Given** an app has no OpenAI budget left, **when** it sends an OpenAI request, **then** it gets "over budget for OpenAI", the request is not sent, and it's told it can choose Anthropic.
- **Given** an app has no budget at all at Anthropic, or $0 a month and nothing left, **when** it sends an Anthropic request, **then** it gets "no budget for Anthropic" and the request is not sent. *(Added 22 Dec.)*
- **Given** one app is over budget, **when** another app sends a request, **then** the other app isn't affected.
- **Given** an app has money left for exactly one request, **when** two requests arrive at the same moment, **then** exactly one passes and the other is refused (the check and the reserve are one step in the database).

#### US-06c: Reserve, then charge the real cost

**As an** admin, **I want** money reserved before a request is sent and the real cost charged after, **so that** the budget is always right even while replies are still coming.

- **Given** a request passes the budget check, **when** it's sent to the company, **then** the expected cost is reserved from the app's budget.
- **Given** a reply is complete, **when** the real cost is known, **then** the real cost is charged and the rest of the reserved money is released.
- **Given** a reply stopped halfway, **when** it's given up on, **then** it's charged at an estimate from the words received.
- **Given** the gateway crashed with requests still marked "started", **when** it restarts, **then** their reserved money is released and they're marked "failed", so the money isn't released twice.
- **[DBMS: ACID, insert/update anomaly]** **Given** an app's spending shown on the dashboard, **when** I add up the charged and reserved amounts in its request log by hand, **then** they match exactly.
- **[DBMS: ACID]** **Given** the gateway crashes in the middle of charging a request, **when** it restarts, **then** either the whole charge is saved or none of it, never half.

*A reply that stopped halfway is charged from task 73.*

- **US-02** **Given** a request that doesn't ask for a long reply, **when** the gateway sends it on, **then** it asks the company for a short reply.
- **US-05** **Given** the operator chose the demo price list in the settings file, **when** a request finishes, **then** the demo cost counts towards the budget, and the request shows both the demo cost and the real cost.
- **US-05** **Given** the gateway is running, **when** anyone looks on the dashboard, **then** there's no way to switch price list (only the operator can, in the settings file, before starting).
- **US-08a** **Given** any request to the fake provider, **when** it's done, **then** it costs no real money. It has a pretend price in the price lists, and each app has a Northwind AI budget, so every budget rule can be tested on it. *(Changed 20 Dec: was "it costs nothing".)*

## 4. How it works

### Where it sits

```mermaid
flowchart LR
    K[Key check] --> V[Request check] --> B[Check and reserve] --> C[Call the company] --> S[Settle] --> R[Reply]
```

### The money in a budget month

| Word | Meaning |
|---|---|
| Added | What was put in this month |
| Carried over | What was free from the month before, plus what its waiting requests didn't use |
| Spent | What finished requests cost |
| Reserved | Money held by requests still waiting |
| **Left** | carried over + added − spent |
| **Free** | left − reserved. This is what a new request is checked against |

### How long a reply can be

| | Tokens |
|---|---|
| Short, when the app doesn't ask | 500 |
| Long, when the app asks with `max_tokens` | What it asks for, up to 4,000. More than that is treated as 4,000 |

Both numbers are in the settings file.

### Check and reserve (task 18)

The most a request can cost = the most tokens in × input price + the most tokens out × output price.

- **Tokens in** are counted high on purpose: one token per byte of the messages, plus a small margin. So it's never too low, but more is reserved than needed until the reply is done. The real count is only known after the reply.
- **Tokens out** is the reply limit above.

```mermaid
sequenceDiagram
    participant A as Request A
    participant B as Request B
    participant D as Budget row
    A->>D: lock, free is $0.03, needs $0.03
    B->>D: wants the same row, has to wait
    A->>D: reserve $0.03, save A as started, unlock
    D->>B: your turn, free is now $0
    B->>B: refused: over budget
```

1. Lock the budget's row. A second request for the same budget waits here.
2. Bring the budget up to date: is a top-up due?
3. Is the most it can cost ≤ free? If not, refuse at once. Nothing is sent.
4. Add it to `reserved`, and save the request as started with `reserved_amount`.
5. Unlock. Steps 1–5 all happen or none do.

Other apps aren't held up, because only this one budget row is locked.

### Settle (task 19)

In one database step: add the cost to `spent`, take the request's `reserved_amount` off `reserved`, fill in the part, and write the status. The month is the one the request was sent in. A request that failed before any word costs $0, and all its reserved money is released.

### Crash recovery (task 20)

When the gateway starts, for every request still `started`: status becomes failed with "gateway crashed", its reserved money is released, and its unfinished part is marked failed with tokens and cost left empty. Running it twice changes nothing.

### Which price is charged (task 21)

| Price list in use | On the part | Charged to the budget |
|---|---|---|
| Real | Real cost. Demo cost is empty | Real cost |
| Demo | Real cost and demo cost | Demo cost |

### Top-up (tasks 22–24)

```mermaid
flowchart TD
    D{Top-up date passed?} -->|no| N[Nothing to do]
    D -->|yes| U{Used in the last 3 months?}
    U -->|yes| T[New month: carry over what's left,<br/>add the monthly amount]
    U -->|no| X[Stopped: no new month]
    X --> Q{Request comes in<br/>and free money covers it?}
    Q -->|yes| P[Spend what's left]
    Q -->|no| Z[New month starts today:<br/>monthly amount added, request goes through]
```

- There is no background job. A missing month is added whenever the budget is used: before a request, when the gateway starts, and when a page shows the budget (22 Dec).
- A budget's month runs from the day it was set: 15 Dec, then 15 Jan. Never moved to the 1st.
- Set on the 31st: the top-up comes on the last day of a shorter month, then on the 31st again.
- The gateway was off for more than one top-up date: each missed month is added when it's back.
- "Used" means a request passed the budget check at this company. Never used at all: counted from the day it was set.
- **Stopped isn't stored.** A budget is stopped when its top-up date has passed and no new month was added. Using what's left doesn't restart it. Only running out does.
- **A request waiting while a new month starts is paid by the old month**, the one it was sent in:
  1. At the top-up, only the free money (left − reserved) carries over. The reserved money stays in the old month, so nobody can spend it twice.
  2. When the reply is done, the old month pays the cost. The unused part of the reserved money is added to the new month's carried over. All in one database step.
  3. If it failed and cost $0, all of its reserved money goes to the new month.
  - "Reserved" on a month always equals the waiting requests sent in that month, added up.

| 14 Jan: $20 left, $3 of it reserved. $50 a month | Old month | New month |
|---|---|---|
| Top-up on 15 Jan | $3 reserved | carried over $17, added $50 |
| The reply is done and cost $1 | spent goes up by $1, reserved $0 | carried over $19, added $50 |

Example with nothing waiting: $50 monthly, $20 left on 14 Jan. On 15 Jan: carried over $20, added $50, **$70 to spend**. December's row still shows what was added and spent.

## 5. Data

### `budgets`

| Column | What it holds |
|---|---|
| `id` | Primary key |
| `app_id` | Must exist |
| `company` | Must exist. OpenAI, Anthropic or Northwind AI |
| `monthly_amount` | Added every month, in dollars |
| `alert_amount` | Warn when the money left is this or less. Used from task 88 |

Only one budget per app per company: the database refuses a second.

### `budget_months`

| Column | What it holds |
|---|---|
| `id` | Primary key |
| `budget_id` | Must exist |
| `starts_on` | The day this month's money was added |
| `added` | What was added. Stays even if the monthly amount changes |
| `carried_over` | What came over from the month before. Can still change until the requests that were waiting at the top-up are done |
| `spent` | What was spent this month |
| `reserved` | Held by waiting requests sent in this month |
| `alert_sent` | Yes or no. Used from task 90 |

Only one month per budget per start date. `carried_over` and `reserved` are deliberate copies: working them out on every request would be slow. `reserved` and the request's `reserved_amount` always change in the same database step, so they can't drift apart.

### Changes to other tables

| Table | New column |
|---|---|
| `requests` | `reserved_amount`: how much this request reserved |
| `requests` | `budget_month_id`: which budget month holds that money. Empty if nothing was reserved (22 Dec) |
| `parts` | `demo_cost`: empty when the real price list is in use |

### Settings file

| Field | Meaning |
|---|---|
| Short and long reply limits | 500 and 4,000 tokens |
| A test-only "today" | The gateway uses it instead of the real date. Only for testing months passing (22 Dec) |

## 6. API

No new addresses. `POST /v1/chat/completions` changes:

- **In:** `max_tokens` is optional. It asks for a longer (or shorter) reply.
- **Two new errors**, in the same shape:

```json
{ "error": { "type": "over_budget", "message": "over budget for OpenAI", "hint": "You can choose another company: Anthropic.", "request_id": "survey-chat_20261221_101500_8f3k" } }
```

| Error | Code | Saved as |
|---|---|---|
| over budget for … | 402 | refused, with the same words as the reason |
| no budget for … (the app has no budget at that company, or its monthly amount there is $0 and nothing is left) | 402 | refused, with the same words as the reason |

- The other company is named, but never Northwind, because it's fake.
- No address can change the price list.

## 7. UI

Doesn't apply. Budgets are shown on the app's page (task 58) and set in tasks 52 and 54. Here I look in the database.

## 8. Failures and edge cases

| What happens | Result |
|---|---|
| Two requests together, money for one | One passes, one is refused |
| One app is over budget | Other apps, and this app at other companies, still work |
| Refused, then earlier requests finish and release money | Trying again goes through if the money is there |
| The gateway crashes while settling | All of the charge is saved or none of it |
| The gateway crashes mid-reply | Money released. **Known limit:** the budget shows slightly less than was really spent |
| Stops halfway | The part's cost is unknown and nothing is charged until task 73. **Known gap in Phase 1** |
| The real cost is above what was reserved | The real cost is charged, so "left" can go a little below $0 |
| A very long prompt | The company charges more than our one price. Known limit (22 Dec) |
| Monthly amount changed mid-month | Raised: this month gets the difference at once (23 Dec). Lowered: nothing changes now, the new amount comes at the next top-up |
| Stopped budget, and even a new top-up can't cover the request | Refused as over budget. Nothing is added, and it stays stopped |
| The app has no budget at that company, or $0 a month and nothing left | Refused: "no budget for Anthropic". Nothing is sent |
| A request is waiting when the new month starts | The old month pays. See the example in section 4 |
| The database refuses a second budget or month | As designed |

## 9. Decisions that apply

A blank "Why" means none was recorded.

| Date | Decision | Why |
|---|---|---|
| 17 Dec | Demo on real keys with a labelled demo price list, showing both costs | Real spending is a few cents, which looks too small to show budgets working |
| 17 Dec | OpenAI is the default for now, but an app can ask for a company. Budget has the final say: if that company has none left, tell the app, and it can choose the other one | |
| 17 Dec | Each app has a separate budget for each company | No company has one subscription that covers both |
| 17 Dec | Short replies by default, unless the app asks for a long one | |
| 17 Dec | Reserve money from the budget before sending. Whoever comes first gets it | |
| 17 Dec | When the reply is complete, charge the real cost and release the rest of the reserved money | |
| 17 Dec | A reply that stops halfway is charged at our own estimate, from the words received | Something must be charged. The estimate may be a bit under or over |
| 18 Dec | The gateway's own checks add under 100 ms | |
| 18 Dec | With the real price list in use, requests have no demo cost. Both costs only when the demo price list is in use | The demo cost is only there for the demo |
| 18 Dec | Only the real cost is checked by hand. Requirement 5's test changed from "both costs" | The demo cost is only for the showcase |
| 18 Dec | Unspent budget carries over: each month the monthly amount is added on top of what's left (e.g. $20 left + $50 = $70). Replaces "budgets reset every month" | |
| 18 Dec | Each month's spending stays visible after the month ends | It's the main thing an admin looks back at |
| 18 Dec | If an app's budget isn't used for 3 months, the admins get an alert, and the monthly top-up stops by itself, since the top-up is automatic too | Unused money shouldn't pile up for a year |
| 18 Dec | An app with a stopped top-up can still spend what's left. When it reaches $0, the top-up starts again and the $50 is added straight away | It shouldn't lose money it already has |
| 18 Dec | After a restart, the top-up follows the new date: restarted on 10 May, the next $50 comes on 10 June, not 1 June. So a budget's month doesn't always start on the 1st | |
| 18 Dec | An app's budget page shows the money left and, separately, the money reserved by requests still waiting for a reply | |
| 18 Dec | A request is checked straight away against the money that isn't reserved. Not enough: refused at once. If the app tries again after earlier requests finish and their extra is released, it goes through if the money is there | Matches "whoever comes first gets it" (17 Dec) and the under-100 ms checks |
| 18 Dec | Changing an app's monthly amount mid-month doesn't touch what's left now; the new amount is added from the next top-up (e.g. $35 left + new $20 = $55 in April) | |
| 18 Dec | Each past month keeps what was added that month, even after the monthly amount changes (March still shows $50) | |
| 18 Dec | After a gateway crash, requests still "started" are marked failed on restart, reason "gateway crashed", and their reserved money goes back to the budget | They don't block the app's cap forever |
| 18 Dec | Crash mid-reply: the part is failed with "gateway crashed", tokens and cost empty (unknown). Nothing is counted while a reply arrives. Known limit: the budget can come out slightly under | Crashes are rare and the loss is tiny; counting live costs a write per piece and slows every reply |
| 18 Dec | Budget alert level is a dollar amount, set by an admin per app per company. It goes off when the money left (carry-over included) is that amount or less | |
| 18 Dec | "Alert email sent" is kept on the budget month, yes or no | A new budget month starts at each top-up, so it resets on its own |
| 18 Dec | Demo cost is kept on each part, like the real cost; the request's demo total is added up from the parts | Each fact in one place |
| 18 Dec | Carried-over money is stored on each budget month (deliberate copy) | Working it out means going back through every month since the start |
| 18 Dec | Reserved money is stored on the budget month, changed as requests start and finish | |
| 18 Dec | Each request keeps how much it reserved | Needed to release it at the end or after a crash |
| 18 Dec | The budget month's reserved stays as a deliberate copy of the waiting requests' reserved amounts, both updated in one transaction | Fast budget check on every request |
| 19 Dec | The alert after 3 months without use shows on the dashboard and is emailed to the admins, like budget alerts | |
| 20 Dec | The fake provider has a pretend price in the price lists, and each app gets a Northwind AI budget, so every budget rule can be tested for free. No real money is spent. Replaces "a request to the fake provider costs nothing" (US-08a) | |
| 20 Dec | A new budget tops up on the same day each month, counted from the day it was set (set 15 Dec, next 15 Jan). One rule for every budget, the same as a restarted top-up | |
| 20 Dec | A stopped top-up "reaches $0" when the money left can't cover a request: the monthly amount is added straight away and that request goes through | |
| 22 Dec | Testing "a month passes" / "3 months unused" uses a test-only "today" in the settings file, which the gateway uses instead of the real clock. Closes Q3 (tasks 22–24) | |
| 22 Dec | One price per model in the settings file. Known limit: very long prompts really cost more (Claude Haiku 5.5 above 100,000 tokens, `gpt-6-luna` above 272,000) | |
| 22 Dec | Demo prices are 500 times the real prices | |
| 22 Dec | Northwind's pretend price is $0.10 in / $0.40 out per 1M tokens (demo $50 / $200) | |
| 22 Dec | A short reply is 500 tokens, when the app doesn't ask for a length. In the settings file. Closes Q2 in `notes/work/tasks.md` and gap G3, with the next three rows | |
| 22 Dec | A long reply is up to 4,000 tokens. In the settings file | |
| 22 Dec | An app asks for a long reply with `max_tokens`, a field OpenAI's format already has | |
| 22 Dec | Asking for more than the long limit is cut to the limit, and the request goes through | |
| 22 Dec | The most a request can cost is counted high: one token per byte of the messages plus a margin, and the reply limit for tokens out. Closes gap G2 | |
| 22 Dec | A budget set on the 31st tops up on the last day of a shorter month, then on the 31st again | |
| 22 Dec | If the gateway was off for more than one top-up date, every missed month is added | |
| 22 Dec | For the 3 months, "used" means a request passed the budget check | |
| 22 Dec | That a top-up has stopped isn't stored. It's worked out: the top-up date has passed and no new month was added | |
| 22 Dec | A request still waiting when a new budget month starts is paid by the old month, the one it was sent in | |
| 22 Dec | At a top-up, only the free money (left minus reserved) carries over. When a waiting request is done, the old month pays its cost and the unused part of its reserved money is added to the new month's carried over. This changes the schema line "carried over is stored once at the top-up and never changed" | |
| 22 Dec | "Over budget" gets error code 402 | |
| 22 Dec | An app with no budget at all at a company gets its own error, "no budget for Anthropic", not "over budget" | |
| 22 Dec | "No budget for …" gets error code 402 too | |
| 22 Dec | If a stopped budget can't cover a request even with the top-up, the request is refused as over budget and nothing is added | |

Where two rows differ, the later one is used: "OpenAI is the default" (17 Dec) became "the model name decides the company" (20 Dec), "budgets reset every month" (17–18 Dec) became "unspent money carries over", and the 18 Dec schema note that the real cost is charged applies only when the real price list is in use.

## 10. Tasks

#### 16. Budgets and Budget months tables

- **Build:** one budget per app per company (monthly amount, alert amount) and one row per budget per month (starts on, added, carried over, spent, reserved, alert sent). The seed gives the test app a Northwind budget and its first month.
- **Done when:** in the database, a second budget for the same app and company is refused, and so is a second month with the same start date.
- **From:** schema (Budgets, Budget months), US-06a

#### 17. Short replies by default

- **Build:** the gateway asks the company for a short reply unless the app asks for a long one. This gives the most a request can cost.
- **Done when:** a request that doesn't ask for a length → the reply stops at the short limit. A request that asks for a long reply → it's allowed to run longer.
- **From:** US-02, 17 Dec
- **Note:** short is 500 tokens, long is up to 4,000, asked for with `max_tokens`. More is cut to 4,000 (22 Dec).

#### 18. Check and reserve in one step

- **Build:** before calling the company, work out the most the request can cost, check it against the money left minus what's reserved, reserve it and save the reserved amount on the request. All in one database step. An app with no budget at that company gets "no budget for …" (22 Dec).
- **Done when:** a budget with money for exactly one request, two requests sent at the same moment → exactly one passes. The other is refused with "over budget for Northwind AI" and told it can choose another company, and it's saved as refused. The month's "reserved" equals the waiting request's reserved amount. An app with no budget at Northwind AI → "no budget for Northwind AI".
- **From:** US-06b, US-06c, schema (transactions)
- **Note:** this is the ACID task. The hardest one in Phase 1.

#### 19. Settle after the reply

- **Build:** when the reply is complete, add the cost to "spent", take the request's reserved amount off "reserved" and write the status. All in one database step.
- **Done when:** after a request, spent went up by exactly its cost and reserved is back to 0. The costs in the request log, added up by hand, equal spent. I force an error in the middle of settling → neither half is saved.
- **From:** US-06c [DBMS ACID]

#### 20. Crash recovery

- **Build:** when the gateway starts, every request still "started" becomes "failed" with "gateway crashed", its reserved money is released, and its unfinished part is marked failed with tokens and cost left empty.
- **Done when:** fake provider on slow, I send a request and kill the gateway mid-reply, then restart → that request is failed with "gateway crashed" and reserved is back to 0. A second restart changes nothing more.
- **From:** US-06c, 18 Dec (crash rules)

#### 21. Demo price list

- **Build:** with the demo price list in use, each part also keeps a demo cost, and the budget is charged the demo cost. With the real list, there's no demo cost.
- **Done when:** demo list in use → the part has both costs and spent went up by the demo cost. Real list in use → demo cost is empty and spent went up by the real cost. No address can change the price list while the gateway runs.
- **From:** US-05, 18 Dec

#### 22. Monthly top-up with carry-over

- **Build:** when a budget's month ends, a new month starts: the monthly amount is added and what was left is carried over. The old month stays as it was, except that it pays for a request still waiting at that moment: only the free money carries over, and what that request doesn't use is added when it's done (22 Dec).
- **Done when:** $20 left at the end of a month with $50 monthly → the new month shows $20 carried over, $50 added, $70 to spend. The old month still shows what was added and spent. A budget set on 15 Dec gets its next top-up on 15 Jan, not 1 Jan. A request still waiting at the top-up → the old month pays its cost, and what it didn't use shows up in the new month.
- **From:** US-06a, 18 Dec (carry-over), 20 Dec (same day each month)

#### 23. Unused for 3 months: the top-up stops

- **Build:** a budget with no requests for 3 months gets no more top-ups. The app can still spend what's left.
- **Done when:** a budget unused for 3 months → no new month is added on the next top-up date. A request still goes through on the money left.
- **From:** US-06a

#### 24. Stopped top-up starts again when the money runs out

- **Build:** when a stopped budget can't cover a request any more, the monthly amount is added straight away, that request goes through, and the next top-up comes one month after that day.
- **Done when:** a stopped budget with a few cents left gets a request it can't cover → the monthly amount is added that day and the request passes. The next month starts on the same date a month later, not on the 1st.
- **From:** US-06a, 18 Dec, 20 Dec ("reaches $0" = can't cover a request)

## 11. Testing

### Automated

| Task | Tests |
|---|---|
| 16 | A second budget for the same app and company is refused. So is a second month with the same date |
| 17 | No length asked: stops at the short limit. Long asked: runs longer. More than the maximum: capped |
| 18 | Two at the same moment, money for one: exactly one passes. Many at once: never overspent. Reserved equals the waiting requests' amounts. Another app isn't affected. No budget at all: "no budget for …" |
| 19 | Spent goes up by exactly the cost, reserved goes back to 0. An error in the middle saves neither half. The log's costs added up equal spent. A failed request releases everything |
| 20 | A started request becomes failed and its money is released. A second restart changes nothing |
| 21 | Demo list: both costs, demo charged. Real list: demo cost empty, real charged |
| 22 | $20 left + $50 = $70. The old month is unchanged. 15 Dec to 15 Jan. The 31st. Two missed months. A request waiting across the date: the old month pays, the rest moves to the new one, and no money is lost or spent twice |
| 23 | Unused for 3 months: no new month. What's left can still be spent |
| 24 | A request it can't cover: added that day, the request passes, the next month is one month later. Not enough even with the top-up: refused, nothing added |

### By hand

| Task | Do | See |
|---|---|---|
| 16 | Run the seed, then `select * from budgets;` and `select * from budget_months;` | A Northwind budget and its first month |
| 17 | Send without `max_tokens`, then with a big one | A short reply, then a longer one |
| 18 | Set the budget so only one request fits. Mode slow. Send two at the same moment | One reply, one "over budget for Northwind AI" |
| 19 | After a request, compare `real_cost` with `spent` | Equal, and `reserved` is 0 |
| 20 | Mode slow, send, stop the gateway hard mid-reply, start it | The request is failed, "gateway crashed", `reserved` is 0 |
| 21 | Set `price_list: demo`, restart, send | The part has both costs. `spent` went up by the demo cost |
| 22 | Set the test "today" a month ahead, restart, send | A new month with the carry-over |
| 23 | Set "today" more than 3 months ahead, restart | No new month. A small request still works |
| 24 | Then send one it can't cover | Added today, and it goes through |

## 12. What I have to do

**Decisions:** none left for these tasks. My picks from 22 Dec are used here.

**Keys and credits:** none.

**Checks:** the "By hand" table. Tasks 18, 19 and 20 matter most.

**Be ready to explain in review:**

- Why the check and the reserve are one step: arriving apart isn't enough, both could check before either reserves.
- Why PostgreSQL: it locks only the one budget row.
- Each letter of ACID, with an example from here: all or nothing in settle, the rules on the tables, two requests at once, still there after a restart.
- Why money is reserved at all: like a hotel holding money on a card. Whoever comes first gets it.
- Why nothing is counted while a reply arrives: crashes are rare and the loss is tiny, and counting live costs a write per piece.
- Why the old month pays for a request that was waiting at the top-up: I picked it, no reason is recorded. Have my own answer ready.
