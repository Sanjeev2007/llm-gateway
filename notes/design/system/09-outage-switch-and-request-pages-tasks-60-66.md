# Outage switch and request pages (tasks 60–66)

> **Phase 1.** Written 22 Dec 2026 by AI from my notes. Requirements, stories and "Done when" lines are copied word for word.
> If this file and the [decisions log](../../log/02-decisions-log.md) disagree, the log wins.
> **Status:** built, reviewed and joined on the branch `phase-1` (23 Dec), not on `main` yet. Task 62 was tried with both real keys (23 Dec). This is the last part of Phase 1.
> All questions for these tasks are answered (22 Dec). The picks are in section 9.
>
> **Changed 24 Dec, built 25 Dec** ([file 11](11-phase-1-feedback-tasks-114-144.md)). This file describes the app as it was before. Where it differs, these points win:
> - Requests can be searched by ID and by their messages (131)
> - The Companies page is called Providers (116)
> - The look is v6 now, not v5 (125–128)
> - "Company" becomes "provider" everywhere (115, 116), and tables and columns get new names, listed in [07-schema-table-format](../07-schema-table-format.md) (118–123)
> - The backend files move into folders by type (114)

## 1. Goal

An admin can mark OpenAI or Anthropic as down, and requests go straight to the other one. The fake company's mode is set on the dashboard. Every request can be seen in a list and opened: what was asked, what came back, what it cost.

## 2. Scope

| In | Not in, and where it is |
|---|---|
| Outage switch and going to the backup while it's on | Switching by itself when a company fails (tasks 67–73, Phase 2) |
| "Found down" records in the audit | The switch on the live map (task 93) |
| The fake mode: admins only, and in the audit | The modes themselves (task 15) |
| Companies page | Search and filters on requests (tasks 81 and 82) |
| Requests page and a request's page | The step-by-step picture of a request (tasks 78 and 80) |

## 3. Requirements and user stories

### Requirements

| # | Feature | It must | Test |
|---|---|---|---|
| 7 | Request log | Save every request, including blocked and failed ones: ID, app, model, status, tokens, cost, time taken, plus the full prompt and reply | Send 10 mixed requests, find 10 rows |
| 8 | Fake provider | Act like a real one and, on command, answer normally, be slow, never start, stop halfway, give errors, say "too many requests", say "out of money" or say the request is written wrong. Costs no real money: it has a pretend price and its own budget per app, so budgets can be tested on it (changed 20 Dec: was "costs nothing", 6 modes). A switch makes the gateway treat a real company as down | Switch to each mode and see that behaviour. Mark OpenAI as down, and the real Anthropic answers |
| 14 | Backup | If the first company still fails, send the request to the other one. If both fail, return a clear error | Fail OpenAI, and Anthropic answers |

*Requirement 14 is Phase 2. Only going to the other company while one is marked down is built here.*

### User stories

#### US-08a: Fake provider

**As an** app developer testing the gateway, **I want** a fake company that misbehaves on command, **so that** I can test every failure without spending real credit.

- **Given** the fake provider is set to a mode (normal, slow, never starts, stops halfway, error, "too many requests", "out of money", "written wrong"), **when** a request goes to it, **then** it behaves that way. *(Changed 20 Dec: "out of money" and "written wrong" added, so every line of US-13 can be tested on it.)*
- **Given** any request to the fake provider, **when** it's done, **then** it costs no real money. It has a pretend price in the price lists, and each app has a Northwind AI budget, so every budget rule can be tested on it. *(Changed 20 Dec: was "it costs nothing".)*
- **Given** the fake provider, **when** the gateway calls it, **then** it's called the same way as OpenAI and Anthropic, so tests use the real path.
- **Given** I'm an admin, **when** I open the Companies page on the dashboard, **then** the fake provider has its own box, where I pick a mode and press Save. *(Added 19 Dec, from the 19 Dec decisions "The admin sets the fake provider's mode on the dashboard" and "The Companies page has two boxes".)*
- **Given** I change the fake provider's mode, **when** I press Save, **then** the change goes in the audit. *(Added 19 Dec, from the 19 Dec decision "pick a mode, then press Save; the change goes in the audit".)*
- **Given** I'm a viewer, **when** I open the Companies page, **then** I see the fake provider's mode, but no buttons. *(Added 19 Dec, from the 19 Dec decision "Viewers see it without buttons".)*
- **Given** the fake provider is set to any mode, **when** the gateway restarts, **then** the mode isn't kept and it goes back to answering normally. *(Added 19 Dec, from the 18 Dec decisions "The fake provider's mode isn't kept: after a restart it goes back to its default mode" and "The fake provider's default mode, after a restart, is to answer normally".)*

*Here: the Companies page, admins only, and the audit. The modes: task 15.*

#### US-08b: Outage switch

**As an** admin, **I want** a switch that makes the gateway treat a real company as down, **so that** when a company is having problems, every request goes straight to the other one without waiting for timeouts.

- **Given** I'm an admin, **when** I mark OpenAI as down on the dashboard's Companies page (or on the live map, US-21), **then** the next OpenAI request goes to the real Anthropic. *(Changed 19 Dec: was "on the dashboard". Companies page: decided 19 Dec.)*
- **Given** I'm an admin, **when** I open the Companies page, **then** it has two boxes: OpenAI and Anthropic, each up or down with Mark down / Mark up, and the fake provider's mode (US-08a). *(Added 19 Dec, from the 19 Dec decisions "The outage switch has its own page, Companies" and "The Companies page has two boxes".)*
- **Given** I'm an admin, **when** I open the switch, **then** it lists only the real companies (OpenAI and Anthropic), not the fake provider. The fake provider is only for testing and the demo, and has its own modes (US-08a).
- **Given** OpenAI is marked down, **when** I mark it up again, **then** the next OpenAI request goes to OpenAI.
- **Given** I'm a viewer, **when** I try to use the switch, **then** I'm refused.
- **Given** I'm a viewer, **when** I open the Companies page, **then** I see whether OpenAI and Anthropic are up or down, but no buttons. *(Added 19 Dec, from the 19 Dec decision "Viewers see it without buttons".)*
- **Given** anyone uses the switch, **when** it's turned on or off, **then** the audit records who did it and when.

*The live map is task 93.*

#### US-07 Log of every request

**As an** admin, **I want** every request saved, including blocked and failed ones, **so that** I can see exactly what happened to any request.

- **Given** 10 requests (some fine, some blocked, some failed), **when** I look at the request log, **then** there are 10 rows.
- **Given** a request comes in, **when** it gets its ID, **then** the ID looks like `app1_20261217_163045_8f3k` (app, date, time, random part).
- **Given** a request is about to be sent to a company, **when** it's saved, **then** its status is "started". It changes to "done" or "failed" when the reply is saved.
- **Given** a finished request, **when** I open it, **then** I see its ID, app, company, model, status, tokens, cost, time taken, and the full prompt and reply.
- **[DBMS: foreign key]** **Given** an app or key that doesn't exist, **when** something tries to save a request for it, **then** the database refuses it.
- **[DBMS: update anomaly]** **Given** an admin renames an app, **when** I open its old requests, the usage page and the audit, **then** they all show the new name, because the name is stored in one place. Only the old request IDs keep the old name, since an ID never changes. *(Changed 19 Dec: renaming was confirmed on 18 Dec, so the "?" is gone.)*

- **US-05** **Given** the demo price list is in use, **when** anyone opens the dashboard, **then** it says "Demo prices".
- **US-05** **Given** the operator chose the demo price list in the settings file, **when** a request finishes, **then** the demo cost counts towards the budget, and the request shows both the demo cost and the real cost.
- **US-07** **[DBMS: delete anomaly]** **Given** a deleted app with past requests, **when** I open those requests, **then** they still show the app's name and that it was deleted.
- **US-11** **Given** a company is marked down with the outage switch, **when** a request finds it down, **then** an audit record saves what happened and when, with "who" left empty. An empty "who" means a company was found down, since no person did it. *(Added 19 Dec, decided 18 Dec.)*
- **US-11** **Given** one outage, **when** many requests find the company down, **then** only the first 2 go in the audit: the first shows it's down, the second confirms it. The rest don't.
- **US-11** **Given** a company was marked up and then down again, **when** requests find it down, **then** this new outage gets its own 2 audit records.
- **US-14** **Given** OpenAI fails, **when** the app doesn't have enough Anthropic budget, **then** the app gets "over budget for Anthropic" and the request isn't sent.

## 4. How it works

### A request while a company is down

```mermaid
flowchart TD
    R[OpenAI request passes the key and request checks] --> D{OpenAI marked down?}
    D -->|no| O[Reserve from the OpenAI budget, call OpenAI]
    D -->|yes| A[Audit: found down, first 2 only]
    A --> E{Backup's company down too?}
    E -->|yes| X[503 both companies are down]
    E -->|no| B{Enough Anthropic budget?}
    B -->|no| Y[402 over budget for Anthropic, nothing sent]
    B -->|yes| C[Call the backup model at Anthropic]
```

- The backup model comes from the settings file: `gpt-6-luna` ↔ `claude-haiku-5-5`.
- **One reservation, not two:** the company that's down gets nothing reserved, because it's never called. The part says which company, so settling and crash recovery know which budget to use. Two reservations on one request only come up with failures (task 69).
- The reply's `model` is the one that really answered.
- Northwind AI can't be marked down. It has its own modes.
- Both real companies marked down: refused at once.

### "Found down" in the audit

1. A request finds a company down.
2. Count the "found down" records since the last "marked down" record for that company.
3. Fewer than 2: add one, with "who" empty. Otherwise add nothing.

It's counted in the audit, so a restart in the middle of an outage adds nothing extra. Marked up and down again starts a new count. Many requests at the same moment still give exactly 2, because the count and the record are one step.

### Request pages

Everything is read from the saved request and its parts. Nothing new is stored. The app's name is read through the key, so a renamed app shows its new name.

## 5. Data

No new tables or columns.

| Table | Used here |
|---|---|
| `companies` | `name`, `is_down` |
| `audit_records` | `who`, `what`, `company`, `from`, `to`, `when` |
| `requests` | `request_id`, `key_id`, `status`, `reason`, `prompt`, `reply`, `reserved_amount`, `budget_month_id`, `sent_at`, `received_at` |
| `parts` | `company`, `model`, `started_at`, `ended_at`, `failed`, `error`, `tokens_in`, `tokens_out`, `input_price`, `output_price`, `real_cost`, `demo_cost` |

| Shown | Worked out from |
|---|---|
| App | request → key → app. No key: "unknown key" |
| Took | `received_at` − `sent_at`. Nothing if no reply came |
| Tokens and cost | The parts, added up |
| "backup" mark | The company that answered isn't the one the app asked for. The asked model is in the saved prompt |
| Why it went to the backup | The audit: that company was marked down at that time |

| Audit record | who | from → to |
|---|---|---|
| Marked down or up | The admin | up → down, or back |
| Found down | Empty | Empty |
| Fake mode | The admin | Old mode → new mode |

## 6. API

Exact addresses are chosen when building.

| Action | Who | In | Out | Errors |
|---|---|---|---|---|
| List companies | All | | Each company: up or down, its models, the fake mode | 401 |
| Mark down or up | Admin | company, down or up | The company | 403 for a viewer; 400 for Northwind AI |
| Set the fake mode | Admin | mode | The mode | 403; 400 unknown mode |
| List requests | All | where to continue from | Newest first, 50 at a time | 401 |
| Open a request | All | request ID | The request and its parts | 404 |

For apps, one new error:

| Error | Code | Saved as |
|---|---|---|
| both companies are down | 503 | refused |

## 7. UI

### Companies page

Title **Companies**: "Mark a company down to send every request to the backup. Changes go in the audit."

**AI companies**

| Shows | Button |
|---|---|
| OpenAI, up, `gpt-6-luna` | **Mark down**, asks first |
| Anthropic, down, `claude-haiku-5-5` | **Mark up**, straight away |

The box says: requests to this company will go to the other one, and be charged to that budget, until you mark it up.

**Fake provider**, labelled "fake": Northwind AI, model `northwind-1`, a pick, and **Save**.

| Pick | v4's old words, not used |
|---|---|
| Normal, Slow, Never starts, Stops halfway, Error, Too many requests, Out of money, Written wrong | "Works normally", "Fails every request", "Fails half the time" and so on |

Below it: "For testing. Goes back to normal after a restart." Viewers see both boxes with no buttons and no pick, only the current state.

### Requests page

Title **Requests**: "Every request, including refused ones. Newest first." With "Demo prices" when in use.

| Column | Shows |
|---|---|
| Request | The app's name, "deleted" if it was deleted, or "unknown key". Under it the request ID, cut in the middle, the full ID on hover |
| Status | done, refused, failed or started. A "backup" mark. The reason, if there is one |
| Tokens | in → out, or "—" |
| Cost | Four decimals. "Cost (demo)" when demo prices are in use |
| Took | Seconds or milliseconds, or "—" while running |
| Time | "2 min ago", the full time on hover |

Clicking a row opens it. 50 rows, then **Load more**. The search box and the picks come in task 82.

### A request's page

**Box at the top**, as in v5: Request ID with a copy button, App, start of the key, Time, Status, Answered by (company and model), Took, Cost.

**Reason:** for refused and failed requests, in plain words. For the backup: which company and why, like "OpenAI was marked down".

**Prompt and Reply**, side by side. The prompt shows each message with its role. No reply: "No reply:" and the reason.

**Tokens and cost**, one block per part, with its company and model:

| | Tokens | Demo | Real |
|---|---|---|---|
| Input | 994 | $0.0497 | $0.0001 |
| Output | 426 | $0.1065 | $0.0002 |
| **Total** | **1,420** | **$0.1562** | **$0.0003** |

The Demo column shows only when demo prices were used for this request. With no company called: "No tokens used: the request stopped before reaching an AI company."

The steps are added in task 80. v4's bars were chosen over the earlier boxes.

### States

| State | Companies | Requests | A request |
|---|---|---|---|
| Empty | Can't happen: companies come from the settings file. v4's "Add company" button is left out | **No requests yet**, "Every request an app sends, including refused ones, will be listed here." | "Request not found", with a link to Requests |
| Loading | v5's grey loading look | Same | Same |
| Error | "Can't reach the gateway" with **Try again** | Same | Same |

Task 99 checks these on every page (Phase 2).

## 8. Failures and edge cases

| What happens | Result |
|---|---|
| OpenAI is marked down while an OpenAI request is running | It finishes there. The next one goes to Anthropic |
| Anthropic answers for OpenAI, then fails | "provider failed". In Phase 1 there's no second try |
| The app has no Anthropic budget at all, or $0 a month and nothing left | "no budget for Anthropic", 402, nothing sent |
| 50 requests find it down at once | Exactly 2 records |
| The gateway restarts during an outage | Still down, no extra records |
| Saving the audit record fails | The switch doesn't change |
| A request is still running | Status "started", no reply, no cost yet |
| Very long prompts and replies | They scroll inside their box |
| Tiny costs | Four decimals on screen, all decimals saved. A real cost below $0.0001 shows as "<$0.0001" |

## 9. Decisions that apply

A blank "Why" means none was recorded.

| Date | Decision | Why |
|---|---|---|
| 17 Dec | A switch that treats a real company as down | OpenAI can't be made to fail on demand |
| 17 Dec | Only admins can use the outage switch, on the dashboard | |
| 17 Dec | Using the outage switch goes in the audit | |
| 18 Dec | The outage switch only lists the real companies (OpenAI and Anthropic), not the fake provider. It's a product feature, not only for the demo | The fake provider is only there for the demo |
| 18 Dec | Old requests show the app and the key that sent them (kept, as in US-04b and to-do fix 3) | |
| 18 Dec | With the real price list in use, requests have no demo cost. Both costs only when the demo price list is in use | The demo cost is only there for the demo |
| 18 Dec | A request shows its tokens in, tokens out and model, and the model's input and output prices at the time, so its cost can be checked by hand even after prices change | Test for feature 5: costs match a sum done by hand |
| 18 Dec | A refused request shows it was refused and why. The reason is stored as plain words, like "out of money" | Simple to read |
| 18 Dec | "Invalid key" is just another refusal reason, not its own mark | One place for every reason |
| 18 Dec | A failed request also has a reason in plain words, like "provider failed". Which company failed and how is left to the trace (feature 16) | |
| 18 Dec | A request stores when it was sent and when the reply came back. Time taken is worked out as the difference, not stored | Each fact in one place |
| 18 Dec | Using the outage switch goes in the audit after all (who and when), as decided 17 Dec. Also, when a request finds a company down, that goes in the audit. Only whether each company is down right now is kept on the company | The gateway needs the audit to tell one outage from the next |
| 18 Dec | When a request finds a company down, its audit record has no "who" (empty). Empty "who" means a company was found down | No person did it |
| 18 Dec | During one outage, only the first 2 requests that find the company down go in the audit: the first shows it's down, the second confirms it. The rest don't. Each new outage (marked up, then down again) gets its own 2 | Not 500 records for one outage |
| 18 Dec | The fake provider's mode isn't kept: after a restart it goes back to its default mode | It's only for tests |
| 18 Dec | A request that switched to the backup shows which company it switched to and why | |
| 18 Dec | A request that used two companies keeps how much each one used. The total is worked out from the parts, not stored | Each part can be checked by hand and charged to its own budget |
| 18 Dec | Model, tokens, prices and cost are kept only in each company's part of a request, not on the request itself, even when only one company was used | Each fact in one place |
| 18 Dec | The company a request switched to isn't stored on the request; it's read from its parts and shown | Each fact in one place |
| 18 Dec | No switch reason stored on the request. Normal switch: read the failed part's error. Outage switch: worked out from the audit (company marked down at that time) | Each reason in one place |
| 18 Dec | Status and reason stay on the request as deliberate copies (denormalization), even though the checks and parts could give them | Clearer and faster to show and search. Written once, never changed, so they can't drift |
| 18 Dec | A request doesn't store its app; it's read from the key | The key always tells the app (3NF: no app → key → request copy) |
| 19 Dec | A viewer doesn't see admin buttons at all (hidden, not greyed out) | |
| 19 Dec | The outage switch has its own page, Companies (OpenAI and Anthropic with Mark down / Mark up), as well as on the live map | |
| 19 Dec | The admin sets the fake provider's mode on the dashboard | |
| 19 Dec | The Companies page has two boxes: OpenAI and Anthropic up or down, and the fake provider's mode. Viewers see it without buttons | |
| 19 Dec | Every final action (delete app, cancel key, remove developer, reject a sign-up, remove a person, mark a company down) first shows an "Are you sure?" box saying what will happen, with Confirm and Cancel | |
| 19 Dec | The "Demo prices" label shows only on the money pages (Usage, Requests, a request's page, an app's Budgets section), and says clearly the prices are demo | |
| 19 Dec | Fake provider mode on the Companies page: pick a mode, then press Save; the change goes in the audit | |
| 19 Dec | "Are you sure?" also before Remove from blocked list, but not before marking a company back up | "not for company back up but for removing someone from the blocked list" |
| 20 Dec | **UI design locked: v4 (`notes/ui/ui-prototype-v4.html`) is the final design.** The "trying in the prototype" picks that v4 shows are now final: pure black, green option C, one colour per app on Usage, green/red KPI trend lines, research-based layout. Font settled the same day: Geist | "i wanna lock in v4 as the final design" |
| 20 Dec | The settings file pairs each model with its backup model at the other company | |
| 20 Dec | The fake provider has a pretend price in the price lists, and each app gets a Northwind AI budget, so every budget rule can be tested for free. No real money is spent. Replaces "a request to the fake provider costs nothing" (US-08a) | |
| 20 Dec | Fake provider modes: normal, slow, never starts, stops halfway, error, too many requests, out of money, written wrong (8). The v4 dropdown's wording changes to match | |
| 22 Dec | OpenAI's model is `gpt-6-luna` ($0.10 in / $0.50 out per 1M tokens), the cheapest one still running. `gpt-4.1-nano` was shut down by OpenAI on 23 Oct 2026 | |
| 22 Dec | `northwind-1`'s backup is the OpenAI model, `gpt-6-luna`. Closes Q6 in `notes/work/tasks.md` (gap G5). Backup tests cost a little real money | |
| 22 Dec | If OpenAI and Anthropic are both marked down, the request is refused at once with "both companies are down", error code 503. Closes gap G6 and the rest of gap G12 for Phase 1 | |
| 22 Dec | The fake company's box says "For testing. Goes back to normal after a restart." | |
| 22 Dec | A request's page shows the prompt message by message, each with its role | |
| 22 Dec | v4's "Add company" button is left out | |
| 22 Dec | Costs show with four decimals. A real cost below $0.0001 shows as "<$0.0001" | |
| 22 Dec | **UI design locked: v5 (`notes/ui/ui-prototype-v5.html`) is the final design. Replaces v4.** Font Inter instead of Geist, 8px corners on buttons and boxes, tables in a thin box inside a card, two-line rows. Green buttons and dark by default stay (replaced 24 Dec: v6 is final, tasks 125–128) | |

The requests list uses v5's columns. The 19 Dec list (with company and model as columns) was replaced when v4 was locked on 20 Dec, and v5 keeps those columns, with the ID under the app's name. Company and model are on the request's own page.

## 10. Tasks

#### 60. Fake provider's mode: admins only, in the audit

- **Build:** lock the mode address from task 15 to admins, and record each change in the audit.
- **Note:** the lock itself is already there from task 31 (22 Dec). What's left here is the audit record.
- **Done when:** a viewer is refused. An admin's change shows in the audit with the old and new mode.
- **From:** US-08a, US-11

#### 61. Outage switch

- **Build:** each company has "down" yes or no. An admin marks OpenAI or Anthropic down or up. It can't be used on the fake provider. Each use goes in the audit.
- **Done when:** mark down and up are saved and in the audit with who and when. Trying it on Northwind AI is refused. A viewer is refused.
- **From:** US-08b

#### 62. Requests go to the other company while one is down

- **Build:** a request for a company marked down goes straight to its backup model. Money is reserved from the app's budget at the backup company first. If both are marked down, it's refused with "both companies are down" (22 Dec).
- **Done when:** OpenAI marked down → an OpenAI request is answered by Anthropic, charged to the Anthropic budget. Not enough Anthropic budget → "over budget for Anthropic" and nothing is sent. Marked up again → OpenAI answers.
- **From:** US-08b, US-14, 17 Dec (reserve before switching)
- **Note:** the reservation is only at the backup company, because the other one isn't called.

#### 63. "Found down" in the audit

- **Build:** when a request finds a company down, the audit gets a record with no "who". Only the first 2 requests of one outage are recorded.
- **Done when:** 5 requests during one outage → exactly 2 such records. Marked up, then down again → 2 more. After a restart during the same outage → no extra records.
- **From:** US-11, 18 Dec

#### 64. Companies page

- **Build:** two boxes. One with OpenAI and Anthropic, each up or down, with Mark down (asks "Are you sure?") and Mark up (straight away). One with Northwind AI, labelled fake: pick a mode, then Save.
- **Done when:** I mark OpenAI down and up, and change the fake mode, all from this page. Viewers see both boxes with no buttons.
- **From:** US-08a, US-08b, 19 Dec, v5

#### 65. Requests page: the list

- **Build:** every request, newest first, with v5's columns: app with the request ID under it, status with the reason, tokens in → out, cost, how long it took, time. A "backup" mark when the backup answered. The "Demo prices" label when in use.
- **Done when:** 10 mixed requests (fine, refused, failed) → 10 rows, each matching the database. A made-up-key request shows as an unknown key.
- **From:** US-07, v5 (columns)
- **Note:** the columns are v5's (clash 4).

#### 66. Request page

- **Build:** one request's page: a summary strip (ID with copy, app, key start, status, time taken, time), the full prompt and reply, and a table of tokens and cost per part, demo and real. A refused or failed request shows its reason. A deleted app is marked deleted. The steps come in task 80.
- **Done when:** clicking a row opens it. The cost table adds up to the request's cost by hand. A request that used the backup shows both parts.
- **Note:** the page shows every part there is. In Phase 1 a request that went to the backup has one part, plus the line "OpenAI was marked down". Two parts come with retries and backups in Phase 2 (22 Dec).
- **From:** US-07, US-05, 19 Dec, v5

## 11. Testing

### Automated

| Task | Tests |
|---|---|
| 60 | A viewer is refused. Old and new mode in the audit |
| 61 | Down and up saved with who. Northwind refused. A viewer refused |
| 62 | Anthropic answers and only its budget is charged. Not enough: refused and nothing sent. Up again: OpenAI. Both down: refused |
| 63 | 5 requests: 2 records. A new outage: 2 more. Many at once: 2. Restart: none extra |
| 64 | The box before Mark down, none before Mark up. No buttons for a viewer |
| 65 | 10 mixed requests, 10 rows, each matching the database. Unknown key. Deleted app |
| 66 | Costs add up. A backup shows its company and why. Refused, failed and running requests |

Stand-ins play the real companies, so the tests cost nothing.

### By hand

| Task | Do | See |
|---|---|---|
| 60, 64 | Change the fake mode on the page | The new mode, and an audit record |
| 61 | Mark OpenAI down | A box first. Then "down", and an audit record |
| 62 | Send a `gpt-6-luna` request (spends a little credit) | Anthropic's reply, charged to the Anthropic budget |
| 63 | Send 4 more. Look in the audit | 2 "found down" records |
| 62 | Mark it up and send again | OpenAI's reply |
| 65 | Send a normal, a refused and a failed request | A row for each |
| 66 | Open each one and add up the cost | It matches |
| All | Look at the pages as a viewer | No buttons |

**This finishes tasks 1–66.** Survey chat (task 102) comes after it and is the last part of Phase 1 (22 Dec). Before the demo on Thu 24 Dec, run `./test.sh` and go through files 1–10's "By hand" tables once.

## 12. What I have to do

**Decisions:** none left for these tasks. My picks from 22 Dec are used here.

**Keys and credits:** both real keys, already set up for tasks 25–27. A few short requests cost far less than 1 cent.

**Checks:** the "By hand" table.

**Be ready to explain in review:**

- Why there's a switch at all: OpenAI can't be made to fail on demand.
- Why the outage is simulated in the demo: say so to the mentor.
- Why only 2 records per outage: not 500 records for one outage.
- Why "found down" has no name: no person did it.
- Why the budget of the company that answers pays: no company has one subscription that covers both.
