# Scope (updated 17 Dec 2026)

> **20 features + a demo app**, in two phases. A general product: any company can run it and connect its own apps.
> Dates, phase split and the cuts are Claude's suggestion, accepted by me.

## How it works
- **One copy per company.** Each company runs the same code with its own address, database and settings file (company name, port, database). No company sign-up, login or picker.
- **Pages start empty.** Each company adds its own apps. "New app" registers an app that already exists and gives it a gateway key.
- **To connect an app,** its developers swap the OpenAI address and key for the gateway's.
- **People:** the first account becomes the admin. Everyone else signs up and waits for an admin to approve them.

**Must (mentor):** ACID used somewhere. Planned for budgets (6) and audit (11).

## Phase 1: it works and it's controlled (by 23 Dec)

| # | Feature | Size | From |
|---|---|---|---|
| 1 | One endpoint all apps call | M | First 15 |
| 2 | OpenAI and Anthropic support | M | First 15 |
| 3 | Real provider keys hidden on the server | S | First 15 |
| 4 | A gateway key for each app | M | First 15 |
| 5 | Cost per request, with a real and a demo price list | S | First 15 + demo |
| 6 | Budget per app for each company, blocked when it runs out (ACID) | M | First 15 |
| 7 | Log of every request | S | First 15 |
| 8 | Fake provider that fails on command, plus a switch to treat a real company as down | S | First 15 + demo |
| 9 | Sign up and login (username + password, plus an email at sign-up for alerts. Admin approves) | M | Mentor |
| 10 | Roles: admin and viewer only | M | Mentor |
| 11 | Audit: who did what and when, who has access (ACID) | S-M | Mentor |

**Phase 1 feedback (24 Dec):** 31 tasks (114–144) from my mentor's review and mine, done before Phase 2 starts. The points are in `notes/work/phase-1-feedback.md`.

## Phase 2: it survives and explains itself (by 27 Dec)

| # | Feature | Size | From |
|---|---|---|---|
| 12 | Early timeout: switch if the reply doesn't start or stops midway | S-M | First 15, design: my idea |
| 13 | One retry after a small hiccup | S | First 15 |
| 14 | Switch to a backup model or company | M | First 15 |
| 15 | Request and token limits per minute | M | First 15 |
| 16 | Trace one request through every step | M | First 15 |
| 17 | Usage page: one line chart, one bar chart, a table | M | First 15 |
| 18 | Search requests by ID (own format), app and status | S | Mentor (requests list: my idea) |
| 19 | Cap on simultaneous requests per app | S | Me, moved in from "maybe after" |
| 20 | Budget alerts, on the dashboard and by email | S | Me, moved in from "maybe after" |

**Locked 24 Dec.** The main parts (tasks 67–113 in `notes/work/tasks.md`, without 100, 102, 103, 105 and 106):

1. **Handles failures:** retries once, then switches to the backup provider. Gives up on a provider that goes silent.
2. **Limits and protection:** caps on requests and tokens for each app. Blocks floods and break-in attempts.
3. **Shows what happened:** search requests and trace each one step by step, a full Usage page, a Live map that updates by itself.
4. **Alerts and emails:** budget warnings, an email when someone waits for approval (only if it's free), forgot password.
5. **Streaming and model choice:** replies appear word by word. A default model for each app, which the app can change.
6. **Demo and final checks:** Survey chat and a flood script, checks on speed and viewer access, a README.

**If time permits:** more features, with LiteLLM as inspiration. None picked yet.

**Added 24 Dec** (tasks 108–113 in `notes/work/tasks.md`, not started. What runs side by side is under "Rounds" there): limits against floods and break-in attempts, streaming, an email to admins when someone waits for approval (only if free), changing the model in the dashboard (one default per app) and in Survey chat, and forgot password. The Usage page also shows numbers by model.

**Confirmed 26 Dec:** this scope stays. The ideas in the product brief come later. Four of the tasks were already built with the Phase 1 feedback, and 168–172 are new: parts of this scope without a task of their own, the real database, and a last check. The alerts show in a notification center instead of a bar.

28-29 Dec: testing, fixes and the report.

## Demo: Veridian Insights, a pharma research company (decided 20 Dec)
> Made-up company. One small real app, Survey chat, plus a flood script (24 Dec). Before: three small real apps (20 Dec).
- **Survey chat:** you type a doctor's answer, AI asks the next question. Built in Phase 1, after task 66, so the 24 Dec demo has a real app (22 Dec).
- **Flooding the gateway on command:** a script sends 50 requests as a second app in the dashboard (24 Dec, replaces the button on the summariser page). Not the survey chat, which must keep working during the flood.
- **Main part:** survey in use, another app floods the gateway, survey keeps working, OpenAI "fails" (fake provider, say it's simulated), Anthropic takes over, open the request's steps, show the audit.

## Money and the demo
- **Real credit:** $5 each in OpenAI and Anthropic, auto-reload off. Build and test on the fake provider.
- **App budget:** only a limit stored in the gateway. It holds no money and doesn't have to match the real credit.
- **The demo runs on real keys, replies and tokens.** Only the price list is pretend, so budgets like $50 visibly fill up.
- **Always labelled:** "Demo prices" on the dashboard, and each request shows both the demo cost and the real cost.
- **The outage is simulated:** the switch makes OpenAI fail, then the real Anthropic answers. Tell the mentor.

## Cut for now
- **Streaming to the user:** (back in Phase 2 since 24 Dec, task 109) first to bring back if there's time (the gateway still receives replies in pieces for 12)
- **Forgot password:** (back in Phase 2 since 24 Dec, task 113) an admin resets passwords instead. Could be free with a Gmail app password

- **Response summariser, market report writer, and the second copy (QuickBites):** dropped 24 Dec. One copy per company stays the design

## Not in scope
- **Maybe after:** one shared website for many companies, model nicknames, cheapest/fastest pick, pick model by question, reuse identical answers, block harmful content, saved prompts, playground
- **Out:** model limits per key, teams, company single sign-on

## Still open
- Nothing for the demo

**Decided in the HLD:** the dashboard pages, the request ID format, and a live map page (extra, on top of the 20).

---

# History: the earlier scope (17 Dec, before the meeting)

Numbers come from the original 38-item menu. S/M/L are rough guesses.
Rule: start the next item only when the current one is tested and I can explain it.

## Round 1: the 15

| # | Item | Size | My reason |
|---|---|---|---|
| 1 | One endpoint all apps call | M | |
| 2 | Support for 2+ AI companies | M | |
| 3 | Streaming (word by word replies) | M | |
| 4 | Real provider keys hidden on the server | S | |
| 5 | Your own keys for each app | M | |
| 10 | Cost per request | S | |
| 11 | Budget per key, blocked when it runs out | M | |
| 12 | Request and token limits per minute | M | |
| 15 | Timeouts | S | |
| 16 | Retries with increasing waits | S | |
| 17 | Switch to a backup model or company | M | |
| 19 | Fake provider that fails on command | S | |
| 27 | Log of every request | S | |
| 28 | Usage page | M | |
| 29 | Trace one request through every step | M | |

## Round 2: only after round 1 works

| # | Item | Size |
|---|---|---|
| 13 | Cap on simultaneous requests | S |
| 14 | Alerts near the budget limit | S |
| 20 | Model nicknames | S |
| 22 | Pick the cheapest or fastest model | M |
| 24 | Pick a model from the question | L |
| 25 | Reuse the answer for an identical request | S |
| 32 | Block harmful prompts or replies | M |
| 34 | Saved prompt templates | S |
| 35 | Playground to try models | M |

## Out: access extras
Model limits per key (6), teams (7), admin login and roles (8), company single sign-on (9). Not necessary for this version.
If it ever goes online, the dashboard needs at least a password.

## UI ideas (nothing confirmed)
- **Map:** live view of apps, gateway and companies
- **Keys:** like Supabase's form, plus a table of keys
- **Usage:** charts and a table, like Artificial Analysis
- **Requests:** table, one row per request
- **Request detail:** timeline of steps
