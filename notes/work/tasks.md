# Tasks (draft, 20 Dec 2026)

> **Draft for my review. Nothing is built until I accept this list.**
> Written by AI only from my notes: scope, requirements, user stories, schema, decisions log, UI flows and the locked UI (v5). No features of AI's own.
> This file says **what** to build and how I'll know it works. **How** to build each task goes in the implementation plan, written after this list is final.
> Where two notes disagreed, my latest pick was used. Where v4 was only drawn differently from something I picked, I was asked (20 Dec). Every such case is listed at the bottom under "Clashes and recommendations".

## How to read this

- **One task = one small change** I can review in about 15 minutes.
- **Done when** = the check I run myself. If it fails, the task isn't done.
- **From** = where the task comes from (US-07 = user story 7; a date = a row in the decisions log; v5 = the UI prototype Phase 1 was built from. Since 24 Dec the final look is v6, `notes/ui/ui-prototype-v6.html`: where they differ, v6 wins).
- **Numbers aren't the order.** 114–144 were added on 24 Dec, 145–167 on 25 Dec, and both come before 67. 168–172 were added on 26 Dec and belong to Phase 2. 173–182 were added on 27 Dec, from my test of Phase 2. The order is under "Rounds".
- **Stages run in order.** The next stage starts only when every task in the current one is done and tested (mentor's rule).
- **(v5 extra)** = it's in the locked v5 design but in no user story. Still in the list, but the first to cut if time runs short.
- **Open Qn** = an open question at the bottom that this task waits on.
- **Model · Effort** = which AI model builds the task and how hard it thinks (added 20 Dec). Opus where a quiet bug costs money, leaks a key or lets the wrong person in. Sonnet for the rest. Haiku for near copies. If a task's tests fail twice, redo it one step up (effort first, then model).
- **Batch · Mode** = tasks are built and tested in batches. Each batch runs in one mode: learning, ai or ai-screen (added 20 Dec). The table is under "Batches and modes".

## Stages at a glance

| Stage | What | Tasks | Features |
|---|---|---|---|
| **Phase 1: it works and it's controlled (by 23 Dec)** | | | |
| A | Setup | 1–4 | |
| B | Dumbest version, end to end | 5–15 | 1, 4, 5, 7, 8 |
| C | Budgets, on the fake provider | 16–24 | 5, 6 |
| D | Real companies | 25–27 | 2, 3 |
| E | Sign-up, login, roles, audit | 28–43 | 9, 10, 11 |
| F | Apps, developers, keys | 44–59 | 4, 6, 7 |
| G | Outage switch and request pages | 60–66 | 7, 8 |
| **Phase 1 feedback (24 Dec): before Phase 2 starts** | | | |
| P | Folders and names | 114–116 | |
| R | Database | 117–124 | |
| S | The v6 look | 125–129 | |
| T | Search, timeframes and big lists | 130–141 | |
| U | Clean-up and last check | 142–144 | |
| V | What I found in my test (25 Dec) | 145–155 | 17, live map |
| W | Look and movement (25 Dec) | 156–159 | |
| X | Ideas from my review (25 Dec) | 160–167 | 17, 18, live map |
| **Phase 2: it survives and explains itself (by 27 Dec)** | | | |
| H | Retry, backup, early timeout | 67–73 | 12, 13, 14 |
| I | Limits | 74–77 | 15, 19 |
| J | Trace and search | 78–82 | 16, 18 |
| K | Usage, alerts, live map | 85, 87–94 (83, 84, 86 and 95 are done) | 17, 20, live map |
| L | Checks on the whole thing | 96–99 | non-functional |
| M | Demo: Veridian Insights | 101, 104 | demo |
| N | Finish | 107 | |
| O | Added 24 Dec (done before 107) | 108–113 | new |
| Y | Added 26 Dec: other alerts, by model, the real database, last check | 168–172 | 20, 17, 18 |
| Z | What my Phase 2 test found (27 Dec) | 173–182 | 2, 7, 9, 17, 20 |

## Batches and modes

> **Replaced 22 Dec** for tasks 16–66 and 102: the groups and order are in `building-workflow.md`. **Replaced 24 Dec** for Phase 2, by "Rounds" below. The model and effort on each task still count.

Added 20 Dec, with the hybrid decision. The rules are in `notes/work/working-with-ai-blueprint.md`. 71 batches: **12 learning, 16 ai-screen, 43 ai** (6 of the ai ones are AI-only by my choice). Batches run in task order. `/apprentice task N` runs batch N.

| # | Tasks | Batch | Mode | My check |
|---|---|---|---|---|
| 1 | 1–4 | Setup, and the one test command | ai | results |
| 2 | 5–7 | First request, end to end | ai | results |
| 3 | 8–9 | Tables and locked keys | learning | full loop |
| 4 | 10 | Key check | learning | full loop |
| 5 | 11, 12, 14 | Request log and errors | ai | results |
| 6 | 13 | Parts and cost | ai | test list |
| 7 | 15 | Fake provider modes | ai | results |
| 8 | 16–17 | Budget tables, short replies | ai | results |
| 9 | 18 | Check and reserve | learning | full loop |
| 10 | 19 | Settle | learning | full loop |
| 11 | 20 | Crash recovery | learning | full loop |
| 12 | 21 | Demo price list | ai | test list |
| 13 | 22 | Monthly top-up | ai | test list |
| 14 | 23–24 | Top-up stops and restarts | ai | AI-only: test names, 2 min |
| 15 | 25 | OpenAI | ai | test list |
| 16 | 26–27 | Anthropic, keys never leak | ai | test list |
| 17 | 28 | Sign-up | ai | test list |
| 18 | 29–30 | Login and log out | learning | full loop |
| 19 | 31 | Role check | learning | full loop |
| 20 | 32–34 | Login screens, shell, shared pieces | ai-screen | click |
| 21 | 35–36 | Audit helper, approve | ai | test list |
| 22 | 37–38 | Blocked list | ai | AI-only: none |
| 23 | 39 | Change a role, the last admin | ai | test list |
| 24 | 40 | Remove a person, bring them back | ai | test list |
| 25 | 41 | New password | ai | AI-only: none |
| 26 | 42–43 | People, Person, Audit pages | ai-screen | click |
| 27 | 44 | Add an app | ai | test list |
| 28 | 45, 49 | Rename, add a developer | ai | AI-only: none |
| 29 | 46 | Create a key | ai | test list |
| 30 | 47 | See a key | ai | test list |
| 31 | 48 | Cancel a key | ai | test list |
| 32 | 50 | Remove a developer | ai | test list |
| 33 | 51 | Delete an app | ai | test list |
| 34 | 52 | Change budgets | ai | test list |
| 35 | 53–54 | Apps list, New app form | ai-screen | click |
| 36 | 55 | Key search | ai | AI-only: test names, 2 min |
| 37 | 56–57 | App page: details, key, developers | ai-screen | click |
| 38 | 58–59 | App page: budgets, deleted app | ai-screen | click |
| 39 | 60–61 | Fake mode, outage switch | ai | results |
| 40 | 62 | Other company while one is down | ai | test list |
| 41 | 63 | Found-down audit | ai | AI-only: none |
| 42 | 64 | Companies page | ai-screen | click |
| 43 | 65–66 | Requests list, request page | ai-screen | click |
| 44 | 67–68 | Error kinds, one retry | learning | full loop |
| 45 | 69 | Switch to backup (waits on Q6) | learning | full loop |
| 46 | 70 | Both fail, written wrong | learning | full loop |
| 47 | 71 | Timeout: never starts | ai | test list |
| 48 | 72 | Timeout: stops, too long | ai | test list |
| 49 | 73 | Half reply paid | ai | test list |
| 50 | 74–75 | Per-minute limits | learning | full loop |
| 51 | 76–77 | Cap at once, Limits section | learning | full loop |
| 52 | 78 | Save each check | ai | results |
| 53 | 79, 81 | Seed 100,000, search | ai | results |
| 54 | 80, 82 | Request steps, search and filters | ai-screen | click |
| 55 | 83 | Usage numbers | ai | test list |
| 56 | 84–85 | Usage page: pick, chart, bars, table | ai-screen | click |
| 57 | 86–87 | Usage page: errors, reply time, tiles | ai-screen | click |
| 58 | 88 | Budget alerts | ai | test list |
| 59 | 89 | Warning bar | ai-screen | click |
| 60 | 90 | Alert emails | ai | test list |
| 61 | 91, 93 | Live map: picture, company box | ai-screen | click |
| 62 | 92 | Live map: moves | ai | results |
| 63 | 94–95 | Live map: status, attention, landing | ai-screen | click |
| 64 | 96–97 | Database down, under 100 ms | ai | results |
| 65 | 98 | Viewer sweep | ai | test list |
| 66 | 99 | Empty, loading, error screens | ai-screen | click |
| 68 | 101 | Demo data | ai | results |
| 70 | 104 | Flood script | ai | results |
| 71 | 107 | README | ai | results |

- **learning** = my full loop: predict, approve the approach, break-it ideas, read the code, run the tests, hunt bugs myself.
- **ai** = the AI builds and tests. "results" = I see the test results in one line. "test list" = the batch touches something risky, so I read the test list and add one break-it case if one is missing.
- **ai-screen** = screens only. I click through the "Done when" lines.
- **AI-only** = no prediction and no careful read. "none" = nothing to check. "test names, 2 min" = I read the test names. Batch 36 (task 55) must have a "viewer is refused" test.
- Every ai and ai-screen batch still gets my explain question.
- Batches 18, 44 and 50 each hold two risky tasks that share one mechanism, and batch 14 holds tasks 23 and 24. Kept as one batch each (my pick, 20 Dec).
- The one test command doesn't exist yet. It's built in batch 1.

---

## Rounds: what can run side by side (tasks 114–144 and Phase 2)

> Asked for on 24 Dec, for the orchestrator and subagents in [[notes/work/building-workflow|building-workflow]]. The numbers go on from its rounds 0 to 5. **No round starts until I say so.**
> **All of the Phase 1 feedback comes first (my rule, 24 Dec).** Rounds run in the order of their numbers. Round 10, the first of Phase 2, can't start before every task from 114 to 167 is done and tested, and I've gone through the code and my own part of the feedback file. No Phase 2 task is pulled forward to fill a gap. *(26 Dec: 114–167 are done and merged. I started Phase 2 before finishing my walk through the code.)*
> For rounds 6–9, the files, tests and stops are in [[notes/work/implementation-plan-phase-1-feedback|implementation-plan-phase-1-feedback]].
> Each **lane** is one line of work, built in the order shown. Lanes in the same round run at the same time, because they change different files.
> When the model changes inside a lane, the next task gets a new subagent.

**First: Phase 1 feedback (rounds 6–9)**

| Round | Lane | Tasks, in order | Mostly changes |
|---|---|---|---|
| 6. Names | Backend | 114 → 115 | `backend/` |
| | Pages | 116 | `frontend/` |
| 7. Tables and look | Database | 117 → 118 → 119 → 120 → 121 → 122 → 123, **then 124 when I say so** | tables, `backend/`, then the real database |
| | Look | 125, then 126, 127 and 128 side by side, then 129 | `frontend/` |
| | Timeframe | 132 | new files only |
| 8. Search and pages | Dummy data | 130 | a script |
| | Requests | 131 | Requests page |
| | Audit | 133 → 134 | Audit page |
| | People | 135 → 136 → 137 | People page, menu |
| | Apps | 138 | Apps page |
| | Live map | 139, then 140 → 141 after 138 | Live map |
| 9. Clean-up | Backend | 142 | `backend/` |
| | Pages | 143 | `frontend/` |
| | Last check | 144, after both | everything |

- **The database lane is the longest part and can't be split:** each migration follows the one before, and they all change the same models. That's why all the frontend-only work runs next to it.
- **124 ends round 7, and is the one stop** (24 Dec): round 8 works on the new tables, so the real database gets them first.
- 127 waits for 117, because both change the person page.
- 130 is short and its data is what 136, 138 and 140 are checked with, so it's joined first in round 8.
- 140 and 141 wait for 138, because the map finds apps and adds up the spending with the Apps page's code.
- Round 8 starts with one small commit: the new addresses and field names, because all its lanes use `frontend/src/api.ts`, and the pieces four of them share (searching after a pause, "Load more", and `%` and `_` as plain characters).

**Then: what I found in my test (round 9b, 25 Dec)**

| Lane | Tasks, in order | Mostly changes |
|---|---|---|
| Searches | 145 → 146 → 147 → 148 | The search box, Requests, Apps, People and Audit pages |
| Live map | 149 → 150 | Live map |
| Alert slider | 151 | The budget forms |
| Usage | 152 → 153 → 154 | Usage page, app page |
| Last check | 155, after all | everything |

- It's "9b" because 10–13 are Phase 2's. The files, tests and risks are in [[notes/work/implementation-plan-test-findings|implementation-plan-test-findings]].
- No task changes a table.

**Then: Phase 2 (rounds 10–13)**

> Gone through again on 26 Dec. The files, table changes and risks are in [[notes/work/implementation-plan-phase-2|implementation-plan-phase-2]]. **Round 10 starts only when I say so.**

| Round | Lane | Tasks, in order | Mostly changes |
|---|---|---|---|
| 10. It survives | Failures | 67 → 68 → 69 → 70 → 71 → 72 → 73 | the path of a request |
| | Limits | 74 → 75 → 76 → 108 | limits, in files of their own |
| | Requests search | 79 → 81 → 82 | Requests page |
| | Usage | 87 → 85 | Usage page |
| | Emails | 110 → 113 | sign-up, login |
| 11. It shows it | Steps | 78 → 80 | the path of a request, request page |
| | Default model | 77 → 111 → 112 | app page, then Survey chat |
| | Alerts | 88 → 89 → 168 → 90 | alerts, the side bar |
| | Live map | 91 → 93 → 92 | Live map |
| 12. Streaming and demo | Streaming | 109 | the path of a request, Survey chat |
| | Live map and models | 94 → 169 | Live map, then Requests and Usage |
| | Demo | 101 → 104 | scripts |
| 13. Checks | Speed and outage | 96 → 97 | the path of a request |
| | Viewer | 98 | `backend/` |
| | Screens | 99 | `frontend/` |
| | Last check | 172, after all of those, then 107 | everything, README |
| 14. My test | Survey chat first | 173 → 174 | `demo/survey_chat/`, the path of a request |
| | Then side by side | 175–177, 179 → 178, 180, then 181 | the dashboard |
| When I say so | Real database | 171 → 170 | `llm_gateway_phase1` |

- Failures and Limits both hook into the path of a request. The round's first commit adds the place where the limits are called, so that the two lanes don't change the same file.
- Only one lane at a time adds a table change (rule 5 of the workflow). In round 10 that's the Failures lane (67, 68), in round 11 first 78, then 111. The new audit actions for 77, 111 and 113 come together in round 10's first commit.
- 113 waits for 108, whose count of wrong tries it uses, and both change the login. 111 waits for 78: both change the path of a request and add a table change.
- 168 waits for 91, because "keeps failing" is one rule for the map and the alert.
- 78 comes after 67–76, because it saves the limits check and each try's reserve. 109 comes after 73 and 78.
- 90 no longer waits for 78 (26 Dec): the emails are sent by a check that runs once a minute, not in the path of a request.
- Every open question is answered (26 Dec), so no lane waits for me.

---

# Phase 1: it works and it's controlled

## Stage A: Setup

**1. The backend starts**
- Build: a FastAPI app with one address, `/health`.
- Done when: I start the gateway, open `/health` and see "ok".
- From: stack (20 Dec)
- Model: Sonnet · Effort: low

**2. Settings file**
- Build: one settings file with the company name, port and database address. The gateway reads it when it starts. Secrets stay in `.env`.
- Done when: I change the port in the settings file and restart → it runs on the new port. I remove the file → it stops with a clear message, not a crash.
- From: scope "one copy per company", US-NF1
- Model: Sonnet · Effort: medium

**3. Database connected**
- Build: connect to local PostgreSQL through SQLAlchemy. Set up Alembic (the tool that changes tables) with an empty first step. `/health` also reports the database.
- Done when: PostgreSQL running → `/health` says the database is ok. PostgreSQL stopped → it says the database is down.
- From: stack (20 Dec)
- Model: Sonnet · Effort: high

**4. The dashboard starts**
- Build: a React + Vite page that asks the backend for `/health` and shows the company name and the answer.
- Done when: I open the dashboard and see "Veridian Insights · gateway ok". With the backend stopped, it shows a clear error.
- From: stack (20 Dec), HLD "the dashboard goes through the backend"
- Model: Sonnet · Effort: medium

## Stage B: Dumbest version, end to end

One request goes in, the fake provider answers, and it's saved with its cost. No dashboard yet: I test with curl and look in the database.

**5. Model list and price lists in the settings file**
- Build: for each model: its name, its company, its backup model at the other company, and its input and output price in the real list and the demo list. One line says which price list is in use.
- Done when: at start the gateway prints the models it loaded. An unknown price-list name, or a backup model that isn't in the list → it refuses to start and says why.
- From: 18 Dec (model list in the settings file), 20 Dec (backup pairs), HLD (price list picked before start)
- Open Q1
- Model: Sonnet · Effort: medium

**6. Fake provider: Northwind AI, normal mode**
- Build: the fake company (`northwind-1`), called the same way the real ones will be. It sends back a made-up reply in pieces, with tokens in and out.
- Done when: a small script sends it "Hi" and prints one full reply plus the token counts.
- From: US-08a, 20 Dec (name), HLD
- Model: Sonnet · Effort: medium

**7. One endpoint**
- Build: one address that takes a request in OpenAI's format, picks the company from the model name, calls it and returns the reply in OpenAI's format. No key and no checks yet.
- Done when: curl with `northwind-1` and a message → a reply. No model, no message, or a model that isn't in the list → "bad request" saying what's wrong, and nothing is sent to a company.
- From: US-01, US-02, 20 Dec (the model name decides the company)
- Model: Sonnet · Effort: medium

**8. Tables: Companies, Apps, Keys**
- Build: the three tables with their keys and rules from the schema: app name unique, a key belongs to an app, a key says if it's cancelled. Companies are filled from the settings file.
- Done when: in the database, a second app with a taken name is refused, and a key for an app that doesn't exist is refused.
- From: schema (Apps, Keys, Companies), US-07 [DBMS foreign key]
- Model: Sonnet · Effort: medium

**9. Locked keys and a seed script (test helper)**
- Build: keys are stored locked (encrypted) with a secret from `.env`. A seed script adds one app with one working key and prints the key. `.env.example` gets the new secret's name.
- Done when: I run the seed → the app and key rows exist, and the key in the database isn't readable. The printed key isn't in the database as plain text.
- From: US-04a, 18 Dec (encrypted, not a hash)
- Model: Opus · Effort: medium

**10. Key check**
- Build: every request must carry a gateway key. The gateway finds the key and its app before anything else.
- Done when: the seeded key → a reply. No key or a made-up key → "invalid key". A key I mark cancelled in the database → "key cancelled".
- From: US-04c, US-04b
- Model: Opus · Effort: medium

**11. Request log: ID, started, done**
- Build: the Requests table. Each request gets an ID (app, date, time, random part). It's saved as "started" before the company is called, then "done" or "failed" with the reply and both times.
- Done when: one request → one row, an ID like `survey-chat_20261221_101500_8f3k`, status "done", full prompt and reply. Saving a request for a key that doesn't exist is refused by the database.
- From: US-07, schema (Requests)
- Model: Sonnet · Effort: medium

**12. Refused requests are saved too**
- Build: status "refused" with the reason in plain words. A made-up key gets an ID starting with `invalid_` and no key. "invalid" can't be used as an app name.
- Done when: a made-up key → a row `invalid_…`, refused, "invalid key". A cancelled key → a row, refused, "key cancelled". A request with no model → a row, refused, "bad request". 3 requests of mixed kinds → 3 rows.
- From: US-07, 18 Dec (invalid IDs, reasons in plain words)
- Model: Sonnet · Effort: low

**13. Parts and cost**
- Build: the Parts table. Each try at a company is one part: company, model, tokens in and out, the prices at that time, the real cost, start and end. Costs keep all their decimals.
- Done when: after one request, its part's cost equals (tokens in × input price) + (tokens out × output price), worked out by hand. A $0.0002 request isn't saved as $0. I change a price in the settings file and restart → the old part still shows its old prices and cost.
- From: US-05, schema (Parts), 20 Dec (the fake provider has a pretend price)
- Model: Opus · Effort: medium

**14. Clear errors with the request ID**
- Build: one shape for every error the app gets: the reason and the request ID.
- Done when: each error so far (bad request, invalid key, key cancelled) comes back with its reason and request ID, and the same reason is on the saved row.
- From: US-NF2
- Model: Sonnet · Effort: low

**15. Fake provider: the other modes**
- Build: the modes slow, never starts, stops halfway, error, too many requests, out of money, written wrong. One backend address sets the mode (the Companies page will use it later). The mode isn't saved: after a restart it's back to normal.
- Done when: I set each mode and send a request → I see that behaviour. I restart → it answers normally again.
- From: US-08a, 20 Dec (8 modes), 18 Dec (mode isn't kept)
- Model: Sonnet · Effort: medium

## Stage C: Budgets, on the fake provider (ACID)

**16. Budgets and Budget months tables**
- Build: one budget per app per company (monthly amount, alert amount) and one row per budget per month (starts on, added, carried over, spent, reserved, alert sent). The seed gives the test app a Northwind budget and its first month.
- Done when: in the database, a second budget for the same app and company is refused, and so is a second month with the same start date.
- From: schema (Budgets, Budget months), US-06a
- Model: Sonnet · Effort: medium

**17. Short replies by default**
- Build: the gateway asks the company for a short reply unless the app asks for a long one. This gives the most a request can cost.
- Done when: a request that doesn't ask for a length → the reply stops at the short limit. A request that asks for a long reply → it's allowed to run longer.
- From: US-02, 17 Dec
- Q2 answered 22 Dec: short is 500 tokens, long is up to 4,000, asked for with `max_tokens`. More is cut to 4,000
- Model: Sonnet · Effort: low

**18. Check and reserve in one step**
- Build: before calling the company, work out the most the request can cost, check it against the money left minus what's reserved, reserve it and save the reserved amount on the request. All in one database step. An app with no budget at that company gets "no budget for …" (22 Dec).
- Done when: a budget with money for exactly one request, two requests sent at the same moment → exactly one passes. The other is refused with "over budget for Northwind AI" and told it can choose another company, and it's saved as refused. The month's "reserved" equals the waiting request's reserved amount. An app with no budget at Northwind AI → "no budget for Northwind AI".
- From: US-06b, US-06c, schema (transactions)
- Model: Opus · Effort: xhigh

**19. Settle after the reply**
- Build: when the reply is complete, add the cost to "spent", take the request's reserved amount off "reserved" and write the status. All in one database step.
- Done when: after a request, spent went up by exactly its cost and reserved is back to 0. The costs in the request log, added up by hand, equal spent. I force an error in the middle of settling → neither half is saved.
- From: US-06c [DBMS ACID]
- Model: Opus · Effort: high

**20. Crash recovery**
- Build: when the gateway starts, every request still "started" becomes "failed" with "gateway crashed", its reserved money is released, and its unfinished part is marked failed with tokens and cost left empty.
- Done when: fake provider on slow, I send a request and kill the gateway mid-reply, then restart → that request is failed with "gateway crashed" and reserved is back to 0. A second restart changes nothing more.
- From: US-06c, 18 Dec (crash rules)
- Model: Opus · Effort: high

**21. Demo price list**
- Build: with the demo price list in use, each part also keeps a demo cost, and the budget is charged the demo cost. With the real list, there's no demo cost.
- Done when: demo list in use → the part has both costs and spent went up by the demo cost. Real list in use → demo cost is empty and spent went up by the real cost. No address can change the price list while the gateway runs.
- From: US-05, 18 Dec
- Model: Sonnet · Effort: high

**22. Monthly top-up with carry-over**
- Build: when a budget's month ends, a new month starts: the monthly amount is added and what was left is carried over. The old month stays as it was, except that it pays for a request still waiting at that moment: only the free money carries over, and what that request doesn't use is added when it's done (22 Dec).
- Done when: $20 left at the end of a month with $50 monthly → the new month shows $20 carried over, $50 added, $70 to spend. The old month still shows what was added and spent. A budget set on 15 Dec gets its next top-up on 15 Jan, not 1 Jan. A request still waiting at the top-up → the old month pays its cost, and what it didn't use shows up in the new month.
- From: US-06a, 18 Dec (carry-over), 20 Dec (same day each month)
- Q3 answered 22 Dec: tests use a test-only "today" in the settings file
- Model: Opus · Effort: high

**23. Unused for 3 months: the top-up stops**
- Build: a budget with no requests for 3 months gets no more top-ups. The app can still spend what's left.
- Done when: a budget unused for 3 months → no new month is added on the next top-up date. A request still goes through on the money left.
- From: US-06a
- Q3 answered 22 Dec: tests use a test-only "today" in the settings file
- Model: Opus · Effort: high

**24. Stopped top-up starts again when the money runs out**
- Build: when a stopped budget can't cover a request any more, the monthly amount is added straight away, that request goes through, and the next top-up comes one month after that day.
- Done when: a stopped budget with a few cents left gets a request it can't cover → the monthly amount is added that day and the request passes. The next month starts on the same date a month later, not on the 1st.
- From: US-06a, 18 Dec, 20 Dec ("reaches $0" = can't cover a request)
- Q3 answered 22 Dec: tests use a test-only "today" in the settings file
- Model: Opus · Effort: high

## Stage D: Real companies

Needs the $5 credits bought first (it's on my to-do list).

**25. OpenAI**
- Build: OpenAI behind the same provider shape as the fake one. The real key comes from `.env`. The reply is received in pieces and returned to the app as one full reply.
- Done when: a request with an OpenAI model → a real reply, and the tokens saved on the part match what OpenAI reported.
- From: US-02, requirement 12 (replies received in pieces)
- Model: Sonnet · Effort: high

**26. Anthropic**
- Build: Anthropic behind the same shape. The gateway turns the request into Anthropic's format and the reply back into the same format the app always gets.
- Done when: I change only the model name from an OpenAI model to an Anthropic model → I get a reply in the same format.
- From: US-02
- Model: Sonnet · Effort: high

**27. Provider keys never leak**
- Build: make sure the real keys are never returned, saved or logged.
- Done when: after a few requests, including failed ones, I search the replies, the request log and the server log for both real keys → nothing found.
- From: US-03
- Model: Opus · Effort: high

## Stage E: Sign-up, login, roles, audit

**28. People table and sign-up**
- Build: the People table and a sign-up address taking a username, password and email. The first account becomes an approved admin; everyone after is "waiting". Passwords are stored as a hash.
- Done when: first sign-up → admin. Second → waiting. A username or email already used → "already taken", even when two people try at the same moment. No password is readable in the database.
- From: US-09a, schema (People)
- Model: Opus · Effort: medium

**29. Login**
- Build: the Logins table and a login address. A person can be logged in on several devices at once.
- Done when: the right details → logged in. A wrong password → "wrong username or password". A waiting person → "Your account is still waiting for approval". Logged in on two browsers → both work.
- From: US-09c, 19 Dec
- Model: Opus · Effort: high

**30. Log out, and logins that end**
- Build: log out. A login ends one day after it was last used.
- Done when: after logging out, the old login is refused. A login I age by more than a day in the database is refused. One used an hour ago still works.
- From: 18 Dec (a day without use), US-09c
- Model: Opus · Effort: medium

**31. Role check on the backend**
- Build: one check that every dashboard address uses: logged in? approved? admin where needed?
- Done when: with no login, every dashboard address refuses me. As a viewer, I call an admin-only address directly → refused.
- From: US-10
- Model: Opus · Effort: high

**32. Login, Sign-up and Waiting screens**
- Build: the three screens with their messages and links: "Sign up" and "Already have an account? Log in", the waiting message with Log out, and "This username or email is blocked" (it shows once task 37 exists). The Waiting screen checks every few seconds and lets the person in once they're approved (22 Dec).
- Done when: someone not logged in always lands on Login. The first person signs up and goes straight in. The second lands on the Waiting screen and can't open any other page. I approve someone on the Waiting screen → the dashboard opens for them without reloading.
- From: US-09a, US-09c, 19 Dec (screens)
- Model: Sonnet · Effort: medium

**33. Dashboard shell**
- Build: the left sidebar in the order Live map, Usage, Requests, Apps, Companies, People, Audit, with Log out at the bottom, the light/dark toggle, v5's colours and Inter font. Each page is an empty placeholder for now, except the Live map: it shows v5's map with the prototype's made-up numbers and a small label, "Preview: example numbers", and everyone lands on it (22 Dec). Viewers don't get Audit.
- Done when: as an admin I can click through all 7 pages; as a viewer I see 6 and typing the Audit address doesn't show it. Log out works. A login that the gateway ended sends me to Login with "You've been logged out". After logging in I land on the Live map preview, with its label.
- From: 19 Dec (menu, landing page), v5, 20 Dec (theme), 22 Dec (font)
- Model: Sonnet · Effort: high

**34. Shared pieces: pop-up messages and the "Are you sure?" box**
- Build: pop-up messages that fade away by themselves and never pile up, and one confirm box that says what will happen, with Confirm and Cancel.
- Done when: on a test page, three messages in a row each fade by themselves. The confirm box runs the action only on Confirm.
- From: 20 Dec (toasts), 19 Dec (confirm box)
- Model: Sonnet · Effort: medium

**35. Audit records and "change and record together"**
- Build: the Audit records table and one helper that saves a change and its audit record together or not at all. The database refuses to edit or delete an audit record.
- Done when: I force the audit save to fail → the change isn't saved either. Trying to change or delete an audit row in the database is refused.
- From: US-11, schema (Audit records), requirement 11
- Model: Opus · Effort: high

**36. Approve a person**
- Build: an admin approves a waiting person, who becomes a viewer. The audit records it with the person's username.
- Done when: after approval they can log in and see the viewer's dashboard. The audit shows who approved whom and when. A viewer calling the address directly is refused.
- From: US-09b
- Model: Sonnet · Effort: medium

**37. Reject a person: the blocked list**
- Build: an admin rejects a waiting person. Their username and email are then blocked from signing up.
- Done when: the rejected person logging in gets "wrong username or password". Signing up with that username, or a new username with that email → "This username or email is blocked". The audit records the rejection.
- From: US-09b, 18–19 Dec
- Model: Sonnet · Effort: medium

**38. Remove from the blocked list**
- Build: an admin removes someone from the blocked list. Their old sign-up is deleted.
- Done when: afterwards the same username and email can sign up again and wait for approval. The audit records it and still shows the earlier rejection.
- From: US-09b, 18 Dec
- Model: Haiku · Effort: medium

**39. Change a role, and the last admin**
- Build: an admin makes a viewer an admin or an admin a viewer. There must always be one admin.
- Done when: the change is saved and in the audit. The only admin trying to become a viewer is refused.
- From: US-10
- Model: Opus · Effort: medium

**40. Remove a person, and bring them back**
- Build: removing sets the status to "removed" and ends all their logins at once. Their username and email stay taken. An admin can bring them back, always as a viewer.
- Done when: a logged-in person I remove can't open another page. Signing up with their username or email → "already taken". Brought back → they log in as a viewer. The only admin can't be removed. Their old audit records still show their username.
- From: US-10, 18 Dec
- Model: Sonnet · Effort: high

**41. An admin sets a new password**
- Build: an admin sets a new password for a person. All of that person's logins end (22 Dec).
- Done when: the person logs in with the new password and the old one fails. The audit records that it was changed, never the password. The person's open logins end.
- From: US-09c (no "forgot password" page)
- Model: Opus · Effort: medium

**42. People page and Person page**
- Build: the People page with three lists (Waiting, People, Blocked), removed people marked "removed". Clicking a person opens their page with the buttons that fit their status: Approve, Reject, change role, new password, Remove, Bring back, Remove from blocked list. Final actions ask "Are you sure?". The Person page also lists "Recent changes" about that person from the audit, for admins only (22 Dec).
- Done when: I do each action from the Person page and the lists update. As a viewer I see both pages with no buttons.
- From: US-09b, US-10, 19 Dec, v5
- Model: Sonnet · Effort: medium

**43. Audit page**
- Build: the list of audit records with filters for who, kind of change and dates. Admins only, checked on the backend. No way to edit or delete.
- Done when: the changes from tasks 36–41 are all listed with who, what, when, old and new value. Each filter narrows the list. A viewer calling the audit address directly is refused.
- From: US-11, 19 Dec (filters), v5
- Model: Sonnet · Effort: medium

## Stage F: Apps, developers, keys

**44. Add an app**
- Build: the Developers table and the link between developers and apps. An admin adds an app with everything in one go: a name, at least one developer (name and email), a monthly amount and alert level for OpenAI, Anthropic and Northwind AI ($0 = can't use it), and the limits and cap (60 requests a minute, 60,000 tokens a minute and 5 at once unless changed). The app starts with no key. All of it saves together or not at all.
- Done when: an app with no developer is refused. A taken name, "invalid", or a name another app used before → "app name already taken". A saved app has its developers, its budgets with a first month each, and its limits. The audit records the new app and its developer.
- From: US-04e, US-06a, US-07, US-15, US-19, 19 Dec (the form has everything, confirmed 20 Dec), schema (Apps, Developers)
- Model: Opus · Effort: medium

**45. Rename an app**
- Build: an admin renames an app. Its old names stay taken (read from the audit). Old request IDs don't change.
- Done when: after a rename, old requests show the new app name but keep their old IDs. A new app can't take the old name.
- From: US-07 [DBMS update anomaly], 18 Dec
- Model: Haiku · Effort: medium

**46. Create a key**
- Build: an admin creates an app's key. One working key per app. The full key is returned so it can be copied.
- Done when: an app with no working key → I get a full key and a request with it works. An app that already has one → refused. A viewer calling it directly → refused. The audit records it by key id, never the key itself.
- From: US-04a, 19 Dec (audit stores the key id)
- Model: Opus · Effort: high

**47. See a key**
- Build: an admin can ask for the full key at any time. Each look is an audit record. The app's data also gives when the key was last looked at and by whom. A viewer only ever gets the start of the key.
- Done when: I look twice → two audit records, and "last looked at" shows my name and the time. As a viewer I get only `gw_8f3k…`, and calling the full-key address directly is refused.
- From: US-04d
- Model: Opus · Effort: medium

**48. Cancel a key**
- Build: an admin cancels an app's key. Nothing new is made: the app has no working key until an admin creates one (task 46). Cancelled keys stay listed with who cancelled them and when.
- Done when: the next request with the old key → "key cancelled". After I create a new key, only the new one works. The cancelled key is still listed. Old requests still show the app and the key that sent them.
- From: US-04b [DBMS delete anomaly], 17 Dec (cancel first, then create; confirmed 20 Dec)
- See clash 2
- Model: Opus · Effort: medium

**49. Add a developer to an app**
- Build: an admin types a name and email. If the email is already a developer's, that same developer is linked, and their name changes to the typed one. An admin can also change a developer's email: once, and every app shows it (22 Dec).
- Done when: a new developer is listed on the app, and the audit keeps their name and email as typed. Adding the same email to a second app creates no second developer. A different name with a known email → the name changes, and the audit records it. I change a developer's email → every app they're on shows the new one, and an email that's taken is refused.
- From: US-04e [DBMS candidate key]
- Model: Sonnet · Effort: medium

**50. Remove a developer from an app**
- Build: removing a developer cancels the app's key and makes a new one, in one database step. A developer left on no apps is dropped from the developer list. If the app has no working key, no new one is made (22 Dec).
- Done when: after removing one, the old key is refused, a new key exists and the audit shows the removal with their name and email. Removing the only developer still makes the new key, and I can add a new developer later. A developer on no apps is gone from the list but still in the audit.
- From: US-04e, schema (transactions)
- Model: Sonnet · Effort: high

**51. Delete an app**
- Build: deleting marks the app deleted, cancels its key (no new one), stops its top-ups and takes its developers off, in one database step. It can't be undone.
- Done when: the app's next request → "app deleted". Its old requests still show its name, marked deleted. No top-up is added at its next date. Its name can't be reused. A viewer calling it directly is refused.
- From: US-07 (deleting an app), US-04b, US-06a
- Model: Opus · Effort: medium

**52. Set budgets and alert levels**
- Build: an admin changes each company's monthly amount and alert level for an existing app, as dollar amounts. Changing the monthly amount doesn't touch what's left now.
- Done when: OpenAI $50 and Anthropic $20 are saved separately and in the audit, with old and new values. With $35 left, I change $50 to $20 → still $35 left now, $20 is added at the next top-up, and the current month still shows $50 added.
- From: US-06a, US-20, 18 Dec
- Model: Opus · Effort: high

**53. Apps page: the list**
- Build: the Apps page with the list from v5 (app with the start of the key under it, status, developers, requests in 7 days, spent this month, last used) and a search box that filters app names while typing. Deleted apps stay, marked deleted. "Demo prices" shows next to the spending when that list is in use (22 Dec).
- Done when: all apps show, a deleted one is marked, and typing part of a name narrows the list. A viewer sees the same list.
- From: US-07, 19 Dec (search), v5 (columns: v5 extra)
- Model: Sonnet · Effort: medium

**54. New app form**
- Build: the New app button and form with everything: name, developer name and email, add another developer, each company's monthly amount and alert level, and the limits and cap filled in at 60, 60,000 and 5. After saving, the app's page opens. Viewers don't see the button.
- Done when: I add an app with two developers and budgets, and land on its page, which shows them and says it has no key yet. The refusals from task 44 show as messages on the form.
- From: US-04e, 19 Dec (the form has everything; saved with no key), v5 (look)
- See clash 3
- Model: Sonnet · Effort: high

**55. Key search on the Apps page**
- Build: in the same search box, admins can type any part of a key and press Enter. At least 3 characters after `gw_` are needed (22 Dec). Nothing about keys shows while typing. The result is the app with a "key match" mark, not the full key. Each match counts as a look.
- Done when: part of a key + Enter → the matching app shows, with a new audit record for that look. While typing, only app names filter. As a viewer, Enter finds no keys, and calling the key search directly is refused.
- From: US-04d, 19 Dec
- Model: Opus · Effort: medium

**56. App page: Details and Key sections**
- Build: the app's name with Save, Delete app, and the key section: Create key (full key shown once with Copy), then hidden with Show and Copy, "last looked at", Cancel key, and the list of cancelled keys.
- Done when: I rename, create a key, show it, cancel it and delete an app from this page, each final action asking "Are you sure?". Viewers see the name and only the start of the key, with no buttons.
- From: US-04a, US-04b, US-04d, 19 Dec (one page with sections), v5
- Model: Sonnet · Effort: medium

**57. App page: Developers section**
- Build: the list of current developers with Remove, and the name and email boxes with Add developer. Each row's email can be changed with Save (22 Dec).
- Done when: I add and remove a developer here. Remove asks "Are you sure?" and says a new key will be made. Viewers see the list with no buttons. I can change a developer's email here.
- From: US-04e, v5
- Clash 9 answered 22 Dec: build it
- Model: Sonnet · Effort: medium

**58. App page: Budgets section**
- Build: for each company: monthly amount and alert level with Save, money left, money reserved by waiting requests, and each past month's added and spent. The "Demo prices" label shows when the demo list is in use.
- Done when: the numbers match the database. While a slow request is waiting, "reserved" shows its amount, then goes back to 0. Viewers see values only.
- From: US-06a, 19 Dec (demo label), v5
- Model: Sonnet · Effort: medium

**59. Deleted app page**
- Build: a deleted app opens look-only for everyone: its name marked deleted, its cancelled key, its past months, no developers, no buttons.
- Done when: clicking a deleted app in the list opens this page, and there's no way to bring the app back.
- From: 19 Dec, US-07
- Model: Haiku · Effort: medium

## Stage G: Outage switch and request pages

**60. Fake provider's mode: admins only, in the audit**
- Build: lock the mode address from task 15 to admins, and record each change in the audit.
- Done when: a viewer is refused. An admin's change shows in the audit with the old and new mode.
- From: US-08a, US-11
- Model: Sonnet · Effort: medium

**61. Outage switch**
- Build: each company has "down" yes or no. An admin marks OpenAI or Anthropic down or up. It can't be used on the fake provider. Each use goes in the audit.
- Done when: mark down and up are saved and in the audit with who and when. Trying it on Northwind AI is refused. A viewer is refused.
- From: US-08b
- Model: Sonnet · Effort: medium

**62. Requests go to the other company while one is down**
- Build: a request for a company marked down goes straight to its backup model. Money is reserved from the app's budget at the backup company first. If both are marked down, it's refused with "both companies are down" (22 Dec).
- Done when: OpenAI marked down → an OpenAI request is answered by Anthropic, charged to the Anthropic budget. Not enough Anthropic budget → "over budget for Anthropic" and nothing is sent. Marked up again → OpenAI answers.
- From: US-08b, US-14, 17 Dec (reserve before switching)
- Model: Opus · Effort: high

**63. "Found down" in the audit**
- Build: when a request finds a company down, the audit gets a record with no "who". Only the first 2 requests of one outage are recorded.
- Done when: 5 requests during one outage → exactly 2 such records. Marked up, then down again → 2 more. After a restart during the same outage → no extra records.
- From: US-11, 18 Dec
- Model: Sonnet · Effort: high

**64. Companies page**
- Build: two boxes. One with OpenAI and Anthropic, each up or down, with Mark down (asks "Are you sure?") and Mark up (straight away). One with Northwind AI, labelled fake: pick a mode, then Save.
- Done when: I mark OpenAI down and up, and change the fake mode, all from this page. Viewers see both boxes with no buttons.
- From: US-08a, US-08b, 19 Dec, v5
- Model: Sonnet · Effort: medium

**65. Requests page: the list**
- Build: every request, newest first, with v5's columns: app with the request ID under it, status with the reason, tokens in → out, cost, how long it took, time. A "backup" mark when the backup answered. The "Demo prices" label when in use.
- Done when: 10 mixed requests (fine, refused, failed) → 10 rows, each matching the database. A made-up-key request shows as an unknown key.
- From: US-07, v5 (columns)
- See clash 4
- Model: Sonnet · Effort: medium

**66. Request page**
- Build: one request's page: a summary strip (ID with copy, app, key start, status, time taken, time), the full prompt and reply, and a table of tokens and cost per part, demo and real. A refused or failed request shows its reason. A deleted app is marked deleted. The steps come in task 80.
- Done when: clicking a row opens it. The cost table adds up to the request's cost by hand. A request that used the backup shows both parts.
- From: US-07, US-05, 19 Dec, v5
- Model: Sonnet · Effort: medium

## First demo app (moved from Stage M, 22 Dec)

**102. Survey chat**
- Build: one page: I type a doctor's answer and the AI asks the next question, through the gateway. The page talks to its own small server, which holds the gateway key and calls the gateway (22 Dec).
- Done when: I type an answer and get a next question, and the request shows up in the dashboard under Survey chat.
- From: scope (demo)
- Q10 answered 22 Dec: its own small server
- Moved to Phase 1 on 22 Dec, after task 66. The app itself is added in the dashboard, so it doesn't need task 101
- Model: Sonnet · Effort: medium

---

# Phase 1 feedback: before Phase 2 starts

> Written 24 Dec from [[notes/work/phase-1-feedback|phase-1-feedback]] and my picks. **All of 114–144 is built and merged into `main` with PR 35 (25 Dec).** My test found nine things (25 Dec): stage V, tasks 145–155, built and merged with it.
> A code like "A3" is the point in that file. Tables, columns, unique rules and indexes are in [[notes/design/07-schema-table-format|07-schema-table-format]].
> **How** it works is in the design file, `notes/design/system/11-phase-1-feedback-tasks-114-144.md`.
> The order below was left to the AI (24 Dec). What can run side by side is under "Rounds" at the top.

## Stage P: Folders and names

**114. Backend folders by type**
- Build: move the files of `backend/app/` into `routers/`, `services/`, `models/`, `schemas/` and `core/`. Only moves and imports, no change in behaviour.
- Done when: all tests pass, with only their imports changed, and the gateway and dashboard work as before.
- From: E1
- Model: Sonnet · Effort: medium

**115. "Providers" in the backend**
- Build: "company" becomes "provider" in the code, the settings file and the dashboard's addresses and field names. The table names follow in 118, and the audit's stored actions in 123.
- Stays "company": the company that runs the gateway (`company_name: Veridian Insights`).
- Done when: a search for "company" in `backend/app` and the settings file finds only that one, table and column names, stored audit actions, and names like "Company" for the tables until 118. Old migrations keep the word. All tests pass.
- From: D8
- Model: Sonnet · Effort: medium

**116. "Providers" on the pages**
- Build: the same in the frontend: the menu, the page's address, every text, and the code. Also where v6 still says Companies.
- Done when: no page says "company" for OpenAI, Anthropic or Northwind AI. Marking a provider down and up works from the Providers page.
- From: D8
- Joined together with 115, because the addresses change on both sides
- Model: Sonnet · Effort: medium

## Stage R: Database

> Each task changes the existing tables with a new migration and keeps the data. **The real database, `llm_gateway_phase1`, is changed in place** (24 Dec), in 124: the same database, no new one next to it. Before that, 118–123 are tried on a throwaway copy, called "the copy" below. It's only a rehearsal.
> Every table in 118–123 gets: a number `id`, the new names and column order, links by ID, `created_at` and `modified_at`, `is_`/`has_` names, and its unique rules and indexes.
> **`created_at` on old rows** (24 Dec): from the audit where it knows (apps, keys, developers). A budget gets its app's date. Where nothing is known, like the providers: the moment of the change. A budget month: the day it starts.
> **`modified_at`** is set by the database, also for a change typed by hand (24 Dec). On old rows it equals `created_at`.

**117. People and developers are never deleted**
- Build: unblocking puts someone back to "waiting", and an admin approves them again. They log in with the password they had. A developer taken off their last app stays in the database, on no app (24 Dec). The page's text and the tests that say otherwise change too.
- Done when: I unblock someone → they're under "Waiting for approval", and after approval they log in with their old password. I remove a developer from their only app → their row is still there, and adding the same email again uses that row.
- From: A6, 24 Dec
- Before 123: the audit can only point at rows that exist
- Model: Opus · Effort: high

**118. Tables: providers, apps, developers**
- Build: `ai_providers`, `apps`, `developers` and `app_developers`. Also the rule in the database that sets `modified_at`, which every later table reuses.
- Done when: on the copy, every row is still there with the same values, "survey-chat" is refused when "Survey chat" exists, and a developer can't be on the same app twice. All tests pass.
- From: A1–A5, A7
- Model: Opus · Effort: high

**119. Tables: dashboard users and logins**
- Build: `dashboard_users` with enums for role and status, and `logins` with the cookie's secret in a column of its own.
- Done when: on the copy, everyone logs in with the password they had, and someone who was logged in still is. "Raj" and "raj" are still one person.
- From: A1–A5, A7
- Model: Opus · Effort: high

**120. Table: gateway keys, found by fingerprint**
- Build: `gateway_keys` with `key_fingerprint`. An app's request finds its key with one lookup and decrypts nothing. The migration fills the column for existing keys. The admin's search for any part of a key stays as it is.
- A key that can't be decrypted stays empty and its ID is printed. If none can be, the migration stops.
- Done when: on the copy, every existing key still works, a made-up and a cancelled key are refused, and a test shows that an app's request decrypts no key. An admin can still see a key, and find it by a part.
- From: B1, A1–A4, A7
- Model: Opus · Effort: high

**121. Tables: budgets**
- Build: `budgets` and `budget_months`.
- Done when: on the copy, every budget has the same amounts, spent and reserved as before. Reserve, settle, top-up and crash recovery still pass their tests.
- From: A1–A4, A7
- Model: Opus · Effort: high

**122. Tables: requests and attempts**
- Build: `requests`, with a number `id`, and the text ID that apps see as `request_code`. `request_attempts`, with the new index on `created_at`. An enum for the request status.
- Done when: on the copy, the number of requests and attempts and the total cost are the same as before. A request's page opens from the same address, and apps still get the same kind of request ID.
- From: A1–A5, A7
- Model: Opus · Effort: high

**123. Table: audit with IDs only**
- Build: `audit_records` with who, person, developer, app, provider and key as IDs, the action as an enum, then old value, new value and time. With the new index on `done_to_id`. An old record finds its developer also when their email changed later. The rule that refuses changes to records is lifted only while the old ones are converted, then put back.
- If an old record is about someone who isn't in the database, the migration stops and names the record. In `llm_gateway_phase1` there are none (checked 24 Dec).
- Done when: on the copy, the Audit page shows the same entries as before, with today's names. Changing or deleting a record in the database is refused.
- From: A6, A1–A3, A5, A7
- After 117–122
- Model: Opus · Effort: high

**124. Change the real demo database** (done 25 Dec)
- Build: a rehearsal on a copy, a backup of `llm_gateway_phase1`, then all the new migrations on it, in place. My demo files in `notes/review/` and the demo checklist get the new names. **Only when I say so.**
- From then on the demo runs from the feedback's branch, not from `main`, until that branch is merged: the code on `main` doesn't know the new tables.
- Done when: every table has as many rows as before, the total cost and every budget match the backup, and I can log in and send a request.
- From: section A of the feedback, 24 Dec (not touched until I say)
- After 123
- Model: Opus · Effort: high

## Stage S: The v6 look

> `notes/ui/ui-prototype-v6.html` is the final design. These tasks change only the frontend, so they can run while the database changes.

**125. v6: the frame and the lists**
- Build: what all pages share: one header line, one box instead of a box in a box, one-line rows, pages centred at 1280 px. In lists, "done", "active" and "approved" are plain text, and colour is only for what needs a look.
- Done when: Requests, Apps and People look like v6 at 1440×900 and 1920×1080, in light and dark.
- From: D1
- Model: Sonnet · Effort: high

**126. v6: the app page**
- Build: details, key and developers on the left, budgets on the right. Save shows only after a change, Remove is grey until pointed at, and repeated text is said once.
- Done when: the page looks like v6, and the budgets are visible without scrolling at 1440×900.
- From: D1
- After 125
- Model: Sonnet · Effort: medium

**127. v6: the request page and the person page**
- Build: a request: the prompt wide on the left, reply and cost on the right. A person: details on the left, recent changes on the right.
- Done when: both look like v6.
- From: D1
- After 125, and after 117 (it changes the person page's text)
- Model: Sonnet · Effort: medium

**128. v6: Audit, Providers, Usage, New app and the login screens**
- Build: the same look on these pages. The Audit gets one "Change" column (`$50.00 → $30.00`) instead of old and new value. The Live map's look is in 140 and 141.
- Done when: each page looks like v6, except what's only in Phase 2.
- From: D1
- After 125
- Model: Sonnet · Effort: medium

**129. Show what's invalid right away**
- Build: about a second after typing stops, a box shows what's wrong with it. On every form: New app (with its limits), login, sign-up, a person's new password, app details, developers, budgets. One shared piece of code. Login only shows what's wrong with the boxes, such as an empty one.
- Done when: on each of these forms I type something wrong and wait → the message shows without Save. Fixing it removes the message. The same for an app name, a developer's email, or a username or email at sign-up that's already taken (25 Dec).
- From: D6
- After 126–128, because it changes the same forms
- Model: Sonnet · Effort: medium

## Stage T: Search, timeframes and big lists

> Every search here is done by the gateway over **all** rows, not only the ones loaded on the page. It runs shortly after typing stops, only the key search waits for Enter (24 Dec).

**130. 1,000 dummy apps and 1,000 dummy people**
- Build: a script that adds them to the current database and removes them again. Each app has a developer, a key and budgets, and 100 of them share about 10,000 requests, spread over the last month. The people are a mix of roles and statuses (24 Dec). No audit entries.
- Realistic names with a mark, like "Invoice helper (dummy 0001)". All requests went to Northwind AI. Approved dummies can log in with one test password from `.env` (24 Dec).
- Done when: after adding, there are 1,000 more of each and the audit has no new entries. After removing, every table has as many rows as before, and my own data is unchanged.
- From: C1, 24 Dec
- Model: Sonnet · Effort: medium

**131. Search requests by ID or message**
- Build: a search box on the Requests page. It finds a request by its ID, or by any text in its input or output. The picks for app and status stay in 82 (24 Dec).
- Done when: an ID gives exactly that request. A word that's only in a reply finds that request, also when it isn't loaded on the page. No match says so.
- From: B2, US-18
- Model: Sonnet · Effort: high

**132. One timeframe picker**
- Build: a dropdown with last hour, 1 day, 3 days, 1 week, 1 month and custom, where I set From and To myself. One piece of code for the pages and one for the gateway. The choice is kept in the page's address, so a reload keeps it.
- Done when: each choice gives the right start and end, and a custom one where To is before From is refused with a clear message. A custom one that includes today ends now.
- From: D3, D4, 24 Dec (a dropdown)
- Model: Sonnet · Effort: medium

**133. Audit: timeframe**
- Build: the picker on the Audit page, opening on 1 week. It replaces today's From and To dates.
- Done when: the page opens on the last week, and each choice shows only the entries in it.
- From: D4
- After 132
- Model: Sonnet · Effort: medium

**134. Audit: search by "What"**
- Build: a text box that searches what the "What" column shows. That sentence isn't stored, so the search looks in the action and the names it's made from, and in the date a key was made when the sentence shows it.
- Done when: typing an app's name, a person's name or "marked down" gives the entries whose "What" shows it, together with the timeframe and the other filters.
- From: B3
- After 123
- Model: Sonnet · Effort: high

**135. Viewers don't get People**
- Build: People is off a viewer's menu, and the gateway refuses its addresses too.
- Done when: as a viewer, there's no People in the menu, typing its address doesn't open it, and calling the gateway's addresses directly is refused. An admin sees no difference.
- From: D5
- Model: Opus · Effort: medium

**136. People: search and "Load more"**
- Build: search by username, email, role and status, as the page shows them ("blocked", "waiting"). Each of the three lists shows 50 and has its own "Load more" (24 Dec). A search filters all three.
- Done when: with the dummy people, the page opens with 50, "Load more" adds 50, and typing "admin", "waiting" or part of an email finds the right ones, also ones not loaded yet.
- From: B4, C2, 24 Dec
- Model: Sonnet · Effort: medium

**137. How many people are waiting, in the menu**
- Build: a small number next to People, for admins. It's asked for every 30 seconds, which doesn't count as using the dashboard (24 Dec).
- Done when: someone signs up → within 30 seconds the number goes up. An open tab nobody uses is still logged out after a day. I approve them → it goes down. At 0 there's no number.
- From: D7
- After 135, because both change the menu
- Model: Sonnet · Effort: medium

**138. Apps: search by developer and "Load more"**
- Build: the search box that's there also finds an app by its developer's name or email. 50 at a time. What an admin types for a key search never goes into an address, as today.
- Done when: with the dummy apps, a developer's email finds all their apps, also ones not loaded yet. Searching by app name and by part of a key still works, and a viewer still can't search keys.
- From: B5, C2
- Model: Sonnet · Effort: high

**139. Live map: timeframe**
- Build: the picker on the Live map, opening on the last hour. The map's numbers follow it.
- Done when: a request from two days ago counts under "3 days" and not under "1 day".
- From: D3
- After 132
- Model: Sonnet · Effort: medium

**140. Live map: the 20 busiest apps**
- Build: the map draws the 20 apps with the most requests in the chosen timeframe (24 Dec), one line each as in v6, then "+980 more", and a search that adds another app to the map. With fewer than 20 busy apps, others fill it up by name. The added app is kept in the page's address (24 Dec).
- Done when: with the dummy apps, 20 are drawn, the number of the others is right, and searching for one of them shows it on the map with its requests.
- From: D2, D1, 24 Dec
- After 138 and 139
- Model: Sonnet · Effort: high

**141. Live map: the four tiles**
- Build: v6's tiles: requests per minute, answered, reply time and "Spent this month". The first three follow the timeframe and are compared with the period before. "Spent this month" stays monthly and shows its share of the budgets.
- Moved here from 94 (24 Dec). "Needs attention", the status line and the limit bars stay in 94, because they need Phase 2's limits and alerts.
- Done when: the tiles match what I count in the database for the last hour and for 1 week.
- From: D3, 24 Dec
- After 140
- Model: Sonnet · Effort: high

## Stage U: Clean-up and last check

**142. No duplicate code: backend**
- Build: find code that's there twice and keep one. No change in behaviour.
- Done when: all tests pass unchanged, and I get a list of what was joined and what was left, with the reason.
- From: E2
- After everything above
- Model: Sonnet · Effort: high

**143. No duplicate code: frontend**
- Build: the same for the pages and styles.
- Done when: the same as 142, and the pages look the same.
- From: E2
- After everything above
- Model: Sonnet · Effort: high

**144. Every page with 1,000 apps and people**
- Build: open every page with the dummy data, as an admin and as a viewer, and fix what breaks or is slow.
- Done when: every page opens and stays usable, every search answers in under 1 second, and there's a list of the measured times. The dummy data is removed again if I say so.
- From: C2
- After 142 and 143
- Model: Sonnet · Effort: medium

---

## Stage V: What I found in my test

> Written 25 Dec from my test of `phase-1-review`. The design is in `notes/design/system/12-what-my-test-found-tasks-145-155.md`, the order in `notes/work/implementation-plan-test-findings.md`. **I said go on 25 Dec, for all of it. All of it is built, tested by me and merged into `main` with PR 35 (25 Dec).**

**145. A search stays until I clear it**
- Build: on Requests, Apps, People and Audit, the search box and its results are still there when I come back to the page, also the audit's "Who" and "Kind of change". It's kept in the dashboard's memory, page by page, and never in an address, because on the Apps page it may be part of a key. Logging out, an ended login or a reload forgets it.
- Done when: I search "3" on Requests, open a request and go back by the menu or by Back → "3" is still in the box, with its results. I empty the box and come back → the full list. I log out and in → every box is empty.
- From: my test, 25 Dec
- Model: Sonnet · Effort: high

**146. Search people by field**
- Build: `name:`, `email:`, `role:` and `status:` in the People search, alone, several together, and next to a plain word. A plain word works as today. Values with a space go in quotes: `name:"raj iyer"`.
- Done when: `role:admin` gives only admins, `role:admin raj` only admins with "raj" in their username or email, `status:blocked` only the blocked ones, and "admin" finds what it finds today.
- From: my test, 25 Dec
- After 145
- Model: Sonnet · Effort: high

**147. People: only lists with a match, and lists that collapse**
- Build: while searching, only the lists with a match show, and "No one matches" shows once if there's none. Each of the three lists can be collapsed and expanded. All are open at first, and the choice is kept like a search.
- Done when: `role:admin` shows only the "People" list. A made-up name shows one "No one matches". I collapse "People", open a person and come back → it's still collapsed, with its number.
- From: my test, 25 Dec
- After 146
- Model: Sonnet · Effort: medium

**148. Search apps by field**
- Build: `name:`, `developer:` (their name or email) and `status:` (active, unused, deleted) in the Apps search, with the same rules as 146. The search in keys stays as it is: on Enter, for admins.
- Done when: `status:unused` gives exactly the apps whose status says "Unused 3 months", over all apps. `developer:raj status:active` gives only active apps Raj is on. A plain word and a part of a key work as before.
- From: my test, 25 Dec
- After 147
- Model: Sonnet · Effort: high

**149. Live map: numbers for every busy app (backend)**
- Build: the Live map's address also gives how many requests of each app failed, the numbers of every other app that sent something in the timeframe, and how many requests had an unknown key.
- Done when: the apps, the other busy apps, the unknown keys and the deleted apps' requests add up to the gateway's number. It's still a fixed number of queries.
- From: my test, 25 Dec (flow bands)
- Model: Sonnet · Effort: medium

**150. Live map: flow bands**
- Build: the map as in `notes/ui/live-map-flow-bands.html`: apps on the left, the gateway in the middle, the providers, "failed" and "refused" on the right. The thicker the band, the more requests. The 20 busiest apps (and an added one) have a band each, in five repeating colours, all other busy apps are one thin line each, and "Unknown key" is red. Pointing at a band says its numbers. The tiles stay as they are.
- A click on an app's name or band opens its page, also with the keyboard. A click on "other busy apps" opens the Apps page.
- Done when: it looks like the mockup with the real data, in dark and light, and every number on it equals the address's. Clicking a band opens that app. With no requests, the map still shows the apps and providers.
- From: my test, 25 Dec. Replaces the cards and lines of 139–141 (the tiles stay)
- After 149
- Model: Sonnet · Effort: high

**151. A slider for the alert amount**
- Build: under each budget's boxes a slider from "No alert" to the monthly amount, in steps of 1%. It and the box set the same dollar amount: moving one changes the other. It says "$1.00 · 20% of the monthly amount". On an app's page and in the New app form. What's saved stays a dollar amount.
- Done when: monthly $5, slider at 20% → the box says 1.00, and Save saves $1.00. I type 2.50 → the slider is at 50%. Slider at the left end → the box is empty and no alert is saved. I change the monthly amount → the dollar amount stays and the slider moves.
- From: my test, 25 Dec. The warnings themselves are 88–90
- Model: Sonnet · Effort: medium

**152. Usage numbers: a timeframe, by day, by model, and per app (backend)**
- Build: the Usage address takes a timeframe and gives the totals with reply times, the same numbers for each day (or hour, for a short timeframe), by model, and why requests were refused or failed. A second address gives the same for one app. Added up from the request log each time, nothing stored.
- Done when: for a timeframe and an app, every number equals what's added up from the request log by hand, the days add up to the total, and an app without requests gives zeros. Deleted apps still count.
- From: my test, 25 Dec, US-17. Part of 83
- Model: Opus · Effort: medium

**153. Usage page: the graphs**
- Build: the page as in `notes/ui/app-page-usage.html`: a timeframe, five tiles with trend lines, the Cost / Tokens / Requests pick with its line per day, refused and failed per day, reply time per day, by model, why refused or failed, and the "By app" table with the median reply time.
- Done when: it looks like the mockup with the real data, in dark and light. Pointing at a day shows its numbers, and each pick's line adds up to the tile. Another timeframe changes everything on the page.
- From: my test, 25 Dec, US-17. Part of 84–87
- After 152
- Model: Sonnet · Effort: high

**154. An app's page: Usage and Settings**
- Build: two tabs. **Usage** opens first: everything from 153 for this app alone, and "Budget this month". **Settings** has everything that's on the page today. The tab is in the page's address.
- Done when: a click on an app anywhere opens its Usage. The numbers equal the app's row on the Usage page for the same timeframe. A reload keeps the tab and the timeframe. A viewer sees both tabs and can change nothing. A new app opens on Settings, where its key is made.
- From: my test, 25 Dec
- After 153
- Model: Sonnet · Effort: high

**155. Last check of the findings**
- Build: open every changed page with the real data, as an admin and as a viewer, in dark and light, and go through every "Done when" line of 145–154. Fix what breaks or is slow.
- Done when: every line holds, every address answers in under 1 second with 1,000 apps, and all tests pass.
- From: my test, 25 Dec
- After 145–154
- Model: Sonnet · Effort: medium

**Changed after my second look (25 Dec), in the same tasks**

- **130:** the dummy apps without usage got some: 2,029 requests for 810 apps, 90 stay at zero (`scripts.dummy_data add-usage`).
- **132, 145:** every page keeps its own timeframe until I change it or log out. The Live map opens on 3 days. The picker is on the left, as the page's first row.
- **148:** also `email:`, `people:` and `key:` (admins). `name:` finds the app or its developer. A row says which developer it was found by. A field's word corrects itself (`name:` → `Name: `) and gets a small box, on Apps, People and the Live map's search.
- **150:** the bands are polished chrome with a light that flows along them, also while one is pointed at. The gateway box is "Waist". "Other busy apps" opens the Apps page with only those apps. The apps' names stand beside their band, bigger for busier apps.

## Stage W: Look and movement

> Asked for on 25 Dec, while I tested. **All built, reviewed by me and merged into `main` with PR 35 (25 Dec).** How it looks and works: section 7 of `notes/design/system/12-what-my-test-found-tasks-145-155.md`.

**156. Simple animations**
- Build: graphs and bars draw themselves when they appear. Short and quiet, and none for people who turned animations off.
- Done when: I open Usage or the Live map → the lines, bars and bands draw themselves once.
- From: me, 25 Dec

**157. The 3D look, and metal for every graph**
- Build: version C of the prototype on every page, in both themes. All bars, lines and small trend lines get the metal look of the Live map's bands.
- Done when: every page has the look, a card's top right edge shines under the pointer, also on the log-in, sign-up and waiting cards, and the graphs match the bands.
- From: me, 25 Dec

**158. Mona Sans, wide**
- Build: the font on every page, the side bar included, as in `notes/ui/type-options/2c-sized-by-traffic.html`.
- Done when: no page shows Inter any more, and nothing is cut that wasn't before at 1440 px.
- From: me, 25 Dec

**159. A light that circles**
- Build: a thin light goes around a selected text box, around a table's row after the pointer rests on it for 1.5 seconds, and around the log-in button. White in the dark theme, dark in the light one, without a gray outline.
- Done when: it does on every page and in every dialog. With animations turned off, a selected box has a still, bright edge.
- From: me, 25 Dec

## Stage X: Ideas from my review

> Asked for on 25 Dec, while I reviewed. **All built, reviewed by me and merged into `main` with PR 35 (25 Dec).** How it works: `notes/design/system/13-ideas-from-my-review-tasks-160-167.md`. The order: `notes/work/implementation-plan-review-ideas.md`. Everything by model stays in Phase 2, with 82, 111 and 112.

**160. From a request to its app**
- Build: in a request's details, the app's name opens the app's page.
- Done when: I click it → the app's Usage. A deleted app works too. "Unknown key" is no link.
- From: me, 25 Dec
- Model: Sonnet · Effort: medium

**161. People: tiles at the top**
- Build: three tiles: waiting for approval, people, blocked, each with its number. A click goes to that list and opens it.
- Done when: the numbers stay the same while I search. I collapse a list and click its tile → the page moves there, and it's open.
- From: me, 25 Dec
- Model: Sonnet · Effort: medium

**162. Usage: tokens in and out, and no "Answered" column**
- Build: In and Out as readable numbers in the Tokens tile, and a column each in "By app" and "By model". "By app" loses "Answered", and the Answered tile goes too.
- Done when: on the Usage page and on an app's page, In plus Out is the total.
- From: me, 25 Dec
- After 163
- Model: Sonnet · Effort: medium

**163. Usage by provider**
- Build: a pick for the provider beside the timeframe, on the Usage page and on an app's Usage tab. Every number, graph and table follows it.
- Done when: for one provider, every number equals what's added up by hand. The pick is kept like the timeframe, and an app opened from "By app" has it too.
- From: me, 25 Dec
- Model: Sonnet · Effort: high

**164. Requests in groups, and by developer**
- Build: a pick on the Requests page: all, by app, by provider. Groups show their number, and open to their requests. The search also takes `App:` and `Developer:`.
- Done when: the groups' numbers add up to all requests. A group opens to its newest 50, with "Load more". `Developer:raj` gives only requests of Raj's apps, also in groups. It's fast with 1,000 apps.
- From: me, 25 Dec
- After 160
- Model: Sonnet · Effort: high

**165. Live map: budget, spent or requests**
- Build: a pick in the map's card for what the thickness means. Budget opens first. The one that's on has another colour.
- Done when: each pick shows its own 20 biggest apps, and every number equals the address's. The budget total is the one in the tile. "Other apps" opens exactly those apps.
- From: me, 25 Dec. Changes 150: thickness was always requests
- Model: Opus · Effort: medium

**166. Live map by provider**
- Build: the pick of 163 on the Live map. The tiles, the bands and "other apps" follow it.
- Done when: I pick OpenAI → only OpenAI on the right, only apps that called it on the left, and the numbers equal Usage's for the same pick and timeframe.
- From: me, 25 Dec
- After 163 and 165
- Model: Opus · Effort: medium

**167. Last check of the ideas**
- Build: go through every "Done when" of 160–166 with the real data, in dark and light, as an admin and a viewer.
- Done when: every line holds, every address answers in under 1 second, and all tests pass.
- From: 25 Dec
- After 160–166
- Model: Sonnet · Effort: medium

---

# Phase 2: it survives and explains itself

> **Scope locked on 24 Dec, confirmed again on 26 Dec:** 42 tasks, 67–113 without 100, 102, 103, 105 and 106. The ideas in the product brief (`notes/design/00-product-brief.md`) are for later and not in this list.

> **Went through on 26 Dec**, against the code on `main`, my decisions since 24 Dec and what my mentor asked for:
> - **Already built: 4** (83, 84, 86, 95). They stay here, crossed off.
> - **Smaller than before: 8** (81, 82, 85, 87, 91, 94, 98, 99). Part of them came with tasks 114–167.
> - **Changed: 1** (89): the warning bar is now the notification center.
> - **New: 5** (168–172), in stage Y. None adds a feature: they're parts of the locked scope that had no task, and the last check.
> - **From my mentor: 108–112.** They were added on 24 Dec, and nothing else is missing.
>
> That leaves **43 tasks to build**. How each part works is in the [design file](../design/system/14-phase-2-tasks-67-113-168-172.md), the order in the [implementation plan](implementation-plan-phase-2.md).

> My rule of 24 Dec was that Phase 2 starts only when all of `notes/work/phase-1-feedback.md` is done. Everything the AI builds there is done (PR 35). My own part, going through the code flow by flow, is still open. On 26 Dec I started Phase 2 anyway.

> New tables and columns follow `notes/design/07-schema-table-format.md`. The look is v6, with what came on top on 25 Dec.

## Stage H: Retry, backup, early timeout

**67. Sort a provider's errors into kinds** ✔ built 27 Dec, on `phase-2`
- Build: every failed try is one of these kinds: small hiccup, too fast, out of money, written wrong, gone silent, our key refused. The kind and the error text are saved on the attempt.
- OpenAI and Anthropic both send "out of money" with the same number as "too fast" (429), so the code inside the error decides, not only the number *(26 Dec)*.
- Done when: with the fake provider in each error mode, the failed attempt shows the right kind and the error text. A real "out of money" answer of each provider, played back in a test, isn't taken for "too fast".
- From: US-13, 18 Dec (a failed try keeps its error)
- Model: Opus · Effort: medium

**68. One retry after a small hiccup, and each try reserves its own money** ✔ built 27 Dec, on `phase-2`
- Build: a small hiccup is tried once more at the same provider. Each try is its own attempt. The reserved money and the budget month move from the request to the attempt (my pick, 26 Dec), so that a second try can reserve from another budget.
- Done when: fake provider on "error" → the request has two failed attempts at the same provider before anything else happens. "Too many requests" and "out of money" → one attempt only, no retry. After each of them nothing is left reserved. A crash in the middle gives back exactly what the unfinished try had reserved.
- From: US-13, 18 Dec (an attempt is one try), 26 Dec
- Model: Opus · Effort: high

**69. Switch to the backup when a provider fails** ✔ built 27 Dec, on `phase-2`
- Build: after a failed retry, "too fast", "out of money" or "our key refused", the request goes to the backup model, reserving from that provider's budget first. **The backup gets one try, no retry** (my pick, 26 Dec), so a request has at most 3 tries. A provider that's marked down is never called, also not as a backup.
- Done when: the first provider fails → the backup answers and its attempt is charged to its own budget. Not enough backup budget → "over budget for …" and nothing is sent there. The request page shows which provider it switched to and the failed attempt's error.
- From: US-14, 18 Dec, 26 Dec
- Model: Opus · Effort: high

**70. Both fail, and "written wrong"** ✔ built 27 Dec, on `phase-2`
- Build: if the backup fails too, the app gets a clear error with the request ID. If the provider says the request itself is wrong, the gateway stops: no retry, no backup.
- Done when: both fail → the app's error has the request ID, and the request is saved as failed with "provider failed". Fake provider on "written wrong" → one attempt, an error to the app that says so, nothing sent to the backup.
- From: US-13, US-14, 18 Dec
- Model: Opus · Effort: high

**71. Early timeout: the reply never starts** ✔ built 27 Dec, on `phase-2`
- Build: if no words arrive within 10 seconds, give up on this try and go to the backup, with no retry.
- Done when: fake provider on "never starts" → the backup takes over after about 10 seconds, and the first attempt shows a timeout.
- From: US-12, US-13
- Model: Opus · Effort: high

**72. Early timeout: the reply stops, or runs too long** ✔ built 27 Dec, on `phase-2`
- Build: if the words stop for 10 seconds, or the reply is still being written after 60 seconds, give up and go to the backup. The 10 seconds start again with each new piece.
- Done when: fake provider on "stops halfway" → the backup takes over about 10 seconds after the last words. A slow reply that keeps sending pieces isn't cut off before 60 seconds, and is at 60.
- From: US-12, 17 Dec (the timer restarts)
- Model: Opus · Effort: xhigh

**73. A half-written reply is paid for** ✔ built 27 Dec, on `phase-2`
- Build: a reply that was given up on is charged at an estimate from the words received, to the first provider's budget. The app gets one complete reply from the backup, never a mix.
- Done when: after "stops halfway", the first attempt has an estimated cost above $0 charged to its own budget, and never more than it had reserved. The second attempt is charged to the backup's budget, the request's total is the two added, and the app's reply contains only the backup's words.
- From: US-06c, US-12, 18 Dec
- Model: Opus · Effort: high

## Stage I: Limits

**74. Requests per minute** ✔ built 27 Dec, on `phase-2`
- Build: each app's requests-per-minute limit is checked after the key and before the budget. Going over is refused with "too many requests", which limit was hit, and when to try again. **"Per minute" is the last 60 seconds** (my pick, 26 Dec), not a clock minute.
- Done when: an app set to 3 a minute → the 4th within a minute is refused with the reason "too many requests: requests per minute" and a time to try again. After that time it's accepted. Nothing is reserved for a refused one. Another app still works.
- From: US-15, 18 Dec, 26 Dec
- Model: Opus · Effort: high

**75. Tokens per minute** ✔ built 27 Dec, on `phase-2`
- Build: the same for the tokens the app used in the last 60 seconds.
- Done when: an app over its tokens for the minute → refused with "too many requests: tokens per minute". A minute later it's accepted.
- From: US-15
- Model: Opus · Effort: high

**76. Cap on requests running at once** ✔ built 27 Dec, on `phase-2`
- Build: the app's requests still "started" are counted. Over the cap, the next is refused with "too many at once, try again".
- Done when: cap 5, fake provider slow, 6 sent together → exactly one refused. When one finishes, the next is accepted.
- From: US-19
- Model: Opus · Effort: high

**77. App page: Limits** ✔ built 27 Dec, on `phase-2`
- Build: the three values with Save, on the app page's Settings tab. A change works from the next request and goes in the audit. (New app already has the three fields.)
- Done when: I lower a limit and the very next request over it is refused. The audit shows the old and new value. Viewers see values only.
- From: US-15, US-19, 19 Dec
- Model: Sonnet · Effort: medium

## Stage J: Trace and search

**78. Save each check** ✔ built 27 Dec, on `phase-2`
- Build: the checks table: for each request the key check, the limits check, each reserve and each settle, with its start, end and passed or failed. Because every try reserves for itself (68), reserve and settle can be there more than once.
- Done when: a fine request has all four, passed, with times. A refused one has checks only up to the one that failed. One that used the backup has two reserves and two settles.
- From: US-16, schema (checks)
- Model: Sonnet · Effort: high

**79. Seed 100,000 requests (test helper)** ✔ built 27 Dec, on `phase-2`
- Build: a script that fills the request log with 100,000 made-up requests across a few apps and statuses. **Only in a test database.** It refuses any database without "test" in its name.
- Done when: the script finishes and the Requests table has 100,000 more rows with attempts. Pointed at the real database, it stops and changes nothing.
- From: US-18 [DBMS indexing]
- Model: Sonnet · Effort: medium

**80. Request page: the steps** ✔ built 27 Dec, on `phase-2`
- Build: on the request page, every step in order as a waterfall: received, key check, limits, reserve, each try at a provider, settle. Each shows passed or failed and how long it took. Steps after a failed one are greyed out as skipped.
- Done when: a request that used the backup shows both providers' tries in order with the reason for the switch. A blocked request's steps end at the check that blocked it. An older request, from before the checks were saved, says so instead of showing empty steps.
- From: US-16, v5 (waterfall), v6
- See clash 5
- Model: Sonnet · Effort: high

**81. Search requests by status** *(smaller since 25 Dec)* ✔ built 27 Dec, on `phase-2`
> There already: the search by ID and message (131), `App:` and `Developer:` (164), and groups by app and provider (164).
- Build: the backend for one status, together with everything the search already takes, and how many requests match.
- Done when: one app plus "failed" gives only that app's failed requests. With the 100,000 of task 79, each search on the page comes back in under 1 second, also by ID, by message and in groups.
- From: US-18, schema (indexes)
- Model: Sonnet · Effort: high

**82. Requests page: pick a status, see how many** *(smaller since 25 Dec)* ✔ built 27 Dec, on `phase-2`
- Build: a pick for the status beside the search, and the number of results. An app is picked with `App:`, so there's no second pick for it.
- Done when: the pick narrows the list, together with a search and inside the groups. A search with no match says so. The number is right.
- From: US-18, v5
- Model: Sonnet · Effort: medium

## Stage K: Usage, alerts, live map

**83. Usage numbers (backend):** done (152, 25 Dec).

**84. Usage page: the pick and the main chart:** done (152, 153, 25 Dec). The chart has one line for all apps together. "One line per app" is dropped: that's my decision of 25 Dec.

**85. Usage page: Download CSV** *(smaller since 25 Dec)* ✔ built 27 Dec, on `phase-2`
> There already: the "By app" and "By model" tables (152, 153, 162).
- Build: "Download CSV" at the "By app" table, for the timeframe and the provider that are picked.
- Done when: the file opens in Numbers and holds the same rows and totals as the table, all apps and not only the 12 shown. A name that starts with `=` is shown as text, not run as a formula.
- From: US-17, v5 (v5 extra)
- Model: Sonnet · Effort: medium

**86. Usage page: errors and reply time charts:** done (152, 153, 25 Dec).

**87. Usage page: change from the period before, and "Budget this month" for all apps** *(smaller since 25 Dec, v5 extra)* ✔ built 27 Dec, on `phase-2`
> There already: the tiles, and an app's own budget on its page (152–154).
- Build: each tile says how much it changed from the same length of time before. And the budget bars of all apps: spent, reserved, alert level, and the day the money runs out at this rate. The ones that run out first are at the top.
- Done when: each bar's spent and reserved match the app's Budgets section. For one app I work out the day by hand and get the same. A tile's change matches the two periods added up by hand.
- From: v5
- Model: Sonnet · Effort: medium

**88. Budget alerts: when a warning starts and ends** ✔ built 27 Dec, on `phase-2`
- Build: a budget is "in warning" when its money left, carry-over included, is at or below its alert amount, or when its top-up has stopped after 3 months without use. One address lists all current alerts. It's what 89, 90 and 168 use.
- Done when: I spend a budget down to its alert amount → it's in the list. I raise the budget above it → it's gone.
- From: US-20, US-06a
- Model: Opus · Effort: high

**89. Notification center** *(changed 26 Dec: was the warning bar)* ✔ built 27 Dec, on `phase-2`
- Build: like the one in macOS. A new alert shows for about 5 seconds on whatever page I'm on, then stays in the notification center, which opens from the side bar and shows how many there are. Each alert says what happened and links to where it's fixed. **An alert leaves when it's fixed**, and can't be cleared by hand (my pick, 26 Dec). A low budget is also marked in the app's Budgets section. Viewers have it too.
- It replaces the warning bar and "Needs attention" on the Live map (my pick, 26 Dec).
- Done when: a budget drops to its alert amount → the alert shows by itself for about 5 seconds, without reloading, and is then in the notification center. Its link opens that app's budgets. I raise the budget → it's gone from the list, also without reloading.
- From: US-20, my idea of 25 Dec, 26 Dec
- Model: Sonnet · Effort: high

**90. Alert emails** ✔ built 27 Dec, on `phase-2`
- Build: when the money left first drops to the alert amount, every admin gets one email. No more until it's back above and drops again. "Sent" is kept on the budget month. The 3-months-unused alert is emailed too. The emails go through Gmail with an app password in `.env`, which I make and put in myself (my pick, 26 Dec). Without one, the email's text only goes to the gateway's log.
- Done when: crossing the alert amount → one email to each admin. More requests → no more emails. I restart → still no second email. After a top-up and a second drop → one more. A top-up that doesn't bring it above the level → none.
- From: US-20, US-06a, 19 Dec (one email per drop), 26 Dec
- Model: Opus · Effort: medium

**91. Live map: blocked apps, and providers that keep failing** *(smaller since 25 Dec)* ✔ built 27 Dec, on `phase-2`
> There already: the picture, with bands, the 20 biggest apps, the tiles, the timeframe and the picks (139–166), and a provider that's marked down.
- Build:
  - A blocked app shows as blocked, with the reason: over budget, too many requests, or too many at once. **One outside the 20 is put on the map while it's blocked** (my pick, 26 Dec).
  - A provider that **keeps failing** shows as down: its 5 newest tries all failed, within the last 5 minutes. One good reply ends it. Requests are still tried there: only the outage switch stops them (my pick, 26 Dec).
- Done when: an app that's over budget shows as blocked, with the reason, also when it isn't one of the 20. It goes through again → it's no longer marked. Fake provider on "error", 5 requests → Northwind AI shows as failing. One good reply → it's up again.
- From: US-21, 26 Dec
- Model: Opus · Effort: high

**92. Live map: it moves without reloading** ✔ built 27 Dec, on `phase-2`
- Build: the open map asks for news every 3 seconds. Each new request is a **bright dot** that runs along the app's band, through the gateway, to the provider that answers. A switch to the backup shows moving to the other provider. A click on a dot opens the request. At most a handful at once (my picks, 26 Dec).
- Done when: I send a request from the terminal and see it on the open map without reloading. A switched request goes on to the backup. Clicking the dot opens its request page. The numbers follow.
- From: US-21, 26 Dec
- Model: Opus · Effort: high

**93. Live map: the provider box** ✔ built 27 Dec, on `phase-2`
- Build: clicking OpenAI or Anthropic opens a small box with its state and Mark down or Mark up, which works the same as the Providers page. Viewers see the box with no button. Northwind AI has no button for anyone.
- Done when: marking a provider down from the map changes the Providers page too, and is in the audit. A viewer has no button.
- From: US-21, 18–19 Dec
- Model: Sonnet · Effort: medium

**94. Live map: status line and limit headroom** *(smaller since 26 Dec, v5 extra)* ✔ built 27 Dec, on `phase-2`
- "Needs attention" is dropped: the notification center (89) replaces it. The tiles came with 141.
- Build: one line that says how things are ("All fine", or what isn't), and bars of the requests in the last minute against each app's limit, for the apps closest to theirs. Both are live and don't follow the timeframe.
- Done when: with OpenAI marked down and one budget low, the line says both. With nothing wrong it says so. An app with 30 of 60 requests in the last minute has a half-full bar.
- From: v5
- Model: Sonnet · Effort: medium

**95. Admins and viewers land on the Live map:** done (both roles open on it since task 33, with the real map since 23 Dec). Checked once more in 172.

## Stage L: Checks on the whole thing

**96. When the database is down** ✔ built 27 Dec, on `phase-2`
- Build: if the database can't be reached, a request is refused with a clear error and isn't sent to a provider.
- Done when: I stop PostgreSQL and send a request → a clear error, and nothing reaches the fake provider. I start it again → the next request works, without restarting the gateway.
- From: US-NF3
- Model: Opus · Effort: medium

**97. The gateway's own checks take under 100 ms** ✔ built 27 Dec, on `phase-2`
- Build: add up each request's check times, and fix whatever is slow.
- Done when: for 20 normal requests, the time spent in the gateway's own checks (from task 78's times) is under 100 ms each. Also with the 100,000 requests of task 79 in the log.
- From: US-NF4
- Model: Opus · Effort: high

**98. Viewer sweep** *(smaller: each address has its own test since Phase 1)* ✔ built 27 Dec, on `phase-2`
- Build: go through every address that changes something and make sure the backend refuses a viewer, and that no admin button shows for a viewer. One test goes through all addresses there are, so that a new one can't be forgotten.
- Done when: logged in as a viewer, I call each change address directly → all refused. No page shows an admin button. Every People address refuses a viewer (135). A viewer's notification center doesn't say who waits for approval.
- From: US-10, 19 Dec (hidden, not greyed out)
- Model: Opus · Effort: high

**99. Empty, loading and error screens** *(smaller: nearly all pages have them since Phase 1)* ✔ built 27 Dec, on `phase-2`
- Build: go through each page's "nothing yet", "loading" and "can't reach the gateway" screens, and add the ones that are missing, also for what Phase 2 adds.
- Done when: a fresh copy with no apps shows the empty screens. With the backend stopped, each page shows the error screen with "Try again".
- From: 20 Dec, scope "pages start empty"
- Model: Sonnet · Effort: medium

**100. A second copy from the settings file only:** dropped (24 Dec). Each company still gets its own copy by design, but no second copy is run or checked.

## Stage M: Demo: Veridian Insights

**101. Demo data** ✔ built 27 Dec, on `phase-2`
- Build: a script that sets up Veridian Insights: Survey chat and a second app for the flood script (24 Dec), with developers, keys, limits and budgets, and the demo price list in the settings file.
- Done when: after running it on an empty copy, the dashboard shows both apps with budgets, and "Demo prices" on the money pages. Running it twice doesn't make anything twice.
- From: scope (demo), 20 Dec
- Model: Sonnet · Effort: medium

**102. Survey chat:** moved to Phase 1 (22 Dec), after task 66.

**103. Response summariser:** dropped (24 Dec).

**104. Flood script** ✔ built 27 Dec, on `phase-2`
- Build: a command that sends 50 requests together as a second app, with its own key. It has no page. Replaces the "Send 50 at once" button (24 Dec).
- Done when: I run it → the second app is refused for "too many" in the dashboard and shows as blocked on the Live map, while Survey chat still gets answers.
- From: 24 Dec, scope (demo)
- Model: Sonnet · Effort: medium

**105. Market report writer:** dropped (24 Dec).

**106. "AI is unavailable", and the second copy:** dropped (24 Dec). Survey chat already shows the message since task 102, and there is no second copy.

## Stage N: Finish

**107. README: brought up to date for Phase 2** ✔ built 27 Dec, on `phase-2`
> The first version came with Phase 1 (25 Dec): what the gateway does, screenshots, a clip of the Live map, and the setup, tried on a clean folder.
- Build: what Phase 2 adds: the new features, `.env` with the Gmail app password, the demo data and the flood script, new screenshots.
- Done when: following only the README on a clean folder, everything starts. No real email address or key is in it or in a picture.
- From: README, 25 Dec
- Model: Sonnet · Effort: medium

## Stage O: Added 24 Dec

> On top of tasks 67–107. 108–112 are what my mentor asked for, 113 is mine. Built before 107, so the README covers them.

**108. Stop floods and break-in attempts** ✔ built 27 Dec, on `phase-2`
- Already in the list: an app that sends too much (1,000 requests, say) is refused by tasks 74–76, per app.
- Build, new: limits for whoever has no working key or login. The numbers are my picks of 26 Dec:
  - **5 wrong passwords → refused for 15 minutes**, also with the right one. Counted per username and per address they come from.
  - **20 made-up keys a minute from one address → refused** for the rest of the minute, without looking the key up. A real key from the same address keeps working.
  - Sign-up's check whether a username or email is taken gets a limit too, because it works without a login (25 Dec).
- Why it's needed: tasks 74–76 count per app, and a made-up key belongs to no app. Login has no limit on wrong passwords today.
- Done when: 1,000 requests at once with a made-up key → most are refused before any key is looked up, and a real app still gets answers. 5 wrong passwords in a row → login is refused for 15 minutes, also with the right one.
- From: 24 Dec, 26 Dec
- What it doesn't do: refusing is cheap, but the gateway still has to receive every request. It keeps real apps working in a flood of thousands. Millions at once can still fill up the computer or its network. That has to be stopped before it reaches the gateway, by a service in front of it. The gateway runs locally, so that isn't in scope.
- Model: Opus · Effort: high

**109. Streaming** ✔ built 27 Dec, on `phase-2`
- Build: an app that asks for streaming gets the reply in pieces, as it's written. Today it's refused with "streaming is not supported". The budget, cost and log must still be right at the end, also when the app hangs up halfway.
- Done when: Survey chat shows the reply word by word, and the saved request has the full reply, tokens and cost. I close Survey chat halfway → the request is saved with what was written, its cost is charged, and nothing stays reserved.
- From: 24 Dec. It was "cut for now", first to bring back (17 Dec)
- Goes after 67–73: once words have reached the app, the gateway can't quietly switch to the backup.
- Model: Opus · Effort: xhigh

**110. Email to admins when someone waits for approval** ✔ built 27 Dec, on `phase-2`
- Build: a sign-up emails every admin. It costs nothing: it uses the same Gmail app password and the same sending code as 90 and 113 (26 Dec). It's built first of the three, so the sending code is made here.
- Done when: someone signs up → each admin gets one email. If the email can't be sent, the sign-up still works. Without an app password the text is in the gateway's log.
- From: 24 Dec, 26 Dec
- Model: Sonnet · Effort: medium

**111. Change the model in the dashboard** ✔ built 27 Dec, on `phase-2`
- Build: a dropdown to choose an app's **default** model, used when its request names none. The app can pick another (24 Dec). It looks like `notes/ui/ui-references/06-model-picker-dropdown.png`: a search box, then each model with its provider's icon. It lists only the models in the gateway's settings file.
- All apps that exist today start with `gpt-6-luna` (my pick, 26 Dec). A request without a model then goes to OpenAI and costs real money.
- Changes the 20 Dec rule that every request must name a model: without one, the default is used instead of "bad request".
- Done when: an admin picks another default → the app's next request without a model uses it, a request that names a model still gets that one, and the audit shows the old and new default.
- One default model per app, not several (24 Dec). The ticks, Clear, Select all, Save and Load in the picture aren't built.
- From: 24 Dec, 26 Dec
- Model: Sonnet · Effort: high

**112. Change the model in the app** ✔ built 27 Dec, on `phase-2`
- Build: the same kind of dropdown in Survey chat, the only demo app (24 Dec). What's picked here wins over the dashboard's default (24 Dec). Its model is fixed in its settings today.
- A model that isn't in the gateway doesn't go through. **The gateway already does this**: it answers "bad request: unknown model" and calls no provider (`backend/app/schemas/chat_format.py`). New here: the app shows that message clearly.
- Done when: I pick another model → the next reply comes from it, and the request page shows it. A model that isn't in the gateway → refused with a clear message, and no provider is called.
- From: 24 Dec. Changes the 22 Dec pick that Survey chat's model is only in its settings
- Model: Sonnet · Effort: medium

**113. Forgot password** ✔ built 27 Dec, on `phase-2`
- Build: someone who forgot their password sets a new one themselves, by email. An admin can still set one for them (US-09c).
- Done when: I ask for a new password from the login page, get an email, set a new one and log in with it. The old one no longer works, and I'm logged out everywhere else. The same link a second time is refused.
- From: 24 Dec. It was cut on 17 Dec
- Uses the same sending code as 90 and 110
- Model: Opus · Effort: high

## Stage Y: Added 26 Dec

> Found when the list was gone through again. 168 and 169 are parts of what I had already decided, without a task of their own. 170–172 bring Phase 2 onto my real data and check it, like 124 and 144 did for the feedback.

**168. The other alerts in the notification center** ✔ built 27 Dec, on `phase-2`
- Build: besides budgets (88), the notification center also lists (my pick, 26 Dec: all four):
  - a provider is marked down
  - a provider keeps failing (the rule of 91)
  - an app hits its limits
  - someone waits for approval, for admins only
- Done when: each of the four shows up by itself within half a minute of happening, with a link to the right place, and leaves when it's over. A viewer doesn't see who waits for approval.
- From: 26 Dec, v5's "Needs attention"
- After 74–76, 89 and 91
- Model: Sonnet · Effort: high

**169. By model: Requests, Usage and the Live map** ✔ built 27 Dec, on `phase-2`
- Build: what 163, 164 and 166 do by provider, also by model: a pick on Usage and the Live map, a group on Requests.
- Each provider has one model today, so it shows the same as by provider until a second model is in the settings file. **So it's the first to cut if time runs short.**
- Done when: with a second Northwind model in a test's settings file, each page tells the two apart, and their numbers add up to the provider's.
- From: 25 Dec ("by model" waits for Phase 2, with 82, 111 and 112)
- Model: Sonnet · Effort: medium

**170. Change the real database for Phase 2** ✔ done 27 Dec. Not checked by the AI: logging in with my password
- Build: `llm_gateway_phase1` gets Phase 2's table changes in place, the way 124 did it: a rehearsal on a copy, a backup, then the real one, then the checks.
- **Only the orchestrator does this, and only when I say so.**
- Done when: all counts and money sums are the same before and after, for every table. My login, my apps and their keys still work. The backup can be read back.
- From: 26 Dec, like 124 (24 Dec)
- Model: Opus · Effort: high

**171. Take the dummy data out of the real database** ✔ done 27 Dec. Undone on 29 Dec, on my word: the dummies are back in, until real emails are switched on
- Build: `scripts/dummy_data.py remove` on the real database, after a backup. 50 of the dummies are admins, so they'd get every email.
- **Only the orchestrator does this, and only when I say so. Before the Gmail app password goes into the real `.env`.**
- Done when: no dummy person, app or request is left, and my own are all still there, with the same numbers.
- From: 25 Dec (they must be gone before the emails), 26 Dec
- Model: Opus · Effort: medium

**172. Last check of Phase 2** ✔ done 27 Dec, on a copy of my data and with the real keys. Not tried: a real Gmail account
- Build: every "Done when" of Phase 2 once more on everything together, as admin and viewer, dark and light, on a copy of my data. Also with the real keys: a reply, a stream, a switch to the backup. Fix what's off.
- Done when: every line holds, every page answers in under 1 second, and all tests pass.
- From: 26 Dec, like 144, 155 and 167
- After everything except 107, 170 and 171
- Model: Opus · Effort: high

## Stage Z: What my Phase 2 test found

> Asked for on 27 Dec, while I tested Phase 2. **Merged into `main` on 27 Dec (PR 36).** I said go on 27 Dec: **Survey chat first (173, 174), so that I can test it while the rest is built.** How it works: `notes/design/system/15-what-my-phase-2-test-found-tasks-173-181.md`. The order: `notes/work/implementation-plan-phase-2-test-findings.md`. No table changes.

**173. Survey chat shows which model the default is** ✔ built 27 Dec, on `phase-2`
- Build: in the model list and on its button, "Gateway's default" has the model beside it, like "Gateway's default · gpt-6-luna". The gateway gets a small address where an app asks for its default with its own key.
- Done when: I change the app's default in the dashboard and open the chat's list again → it shows the new one. If the gateway can't be asked, it says only "Gateway's default" and the chat works as before.
- From: 27 Dec
- Model: Opus · Effort: medium

**174. Survey chat says when the backup answered** ✔ built 27 Dec, on `phase-2`
- Build: under such a question, small: "Answered by the backup, OpenAI". The gateway says with its reply that it was the backup.
- Done when: Northwind is "out of money" and I pick `northwind-1`, in the middle of a chat or in a new one → the next question has that line. With Northwind on Normal again, the next one has none.
- From: 27 Dec
- Model: Opus · Effort: medium

**175. The request page is easy to read in the dark theme** ✔ built 27 Dec, on `phase-2`
- Build: the prompt, the reply and the small headings get clearer text and boxes that stand out from the page. The light theme keeps its colours.
- Done when: I can read a long prompt in the dark theme without effort, and the light theme looks as it did.
- From: 27 Dec
- Model: Opus · Effort: medium

**176. "Answered by" opens that provider's Usage** ✔ built 27 Dec, on `phase-2`
- Build: on a request's page the provider is a link, with the same arrow as the app's name (160).
- Done when: I click "Anthropic" → Usage opens with Anthropic picked. A request that nobody answered has no link.
- From: 27 Dec, like 160
- Model: Sonnet · Effort: medium

**177. "Show key" on a request's page** ✔ built 27 Dec, on `phase-2`
- Build: an admin can see the key the request was sent with, as on the app's page. Each look is saved in the audit.
- Done when: I click it → the full key shows, and the audit has a new "Key looked at" for the right key. A viewer has no button and is refused by the gateway. A request with an unknown key has no button.
- From: 27 Dec, 19 Dec (hidden until an admin clicks)
- Model: Opus · Effort: high

**178. Sort the Apps page** ✔ built 27 Dec, on `phase-2`
- Build: click a column's name to sort by it: developers, requests, spent or last used, highest first. Another click turns it round. "App" sorts by name again. The gateway sorts, over all apps, not only the 50 that are loaded.
- Done when: with more than 50 apps, "Spent" shows the biggest spender of all first, "Load more" goes on in that order, and it works together with the search. An arrow shows the column and the direction.
- From: 27 Dec
- Model: Opus · Effort: high

**179. Colours in the lists** ✔ built 27 Dec, on `phase-2`
- Build: "Done", "Approved" and "Active" in green, every app status in its own colour, a colour each for Admin and Viewer, and one for each kind in the audit.
- Undoes "colour in lists only for problems" (24 Dec).
- Done when: each of these is a coloured tag that's easy to read, in the dark and the light theme.
- From: 27 Dec
- Model: Sonnet · Effort: medium

**180. A sound for a new alert** ✔ built 27 Dec, on `phase-2`
- Build: a short, soft sound when a new alert pops up.
- Done when: an alert pops up while I use the dashboard → I hear it once, also when three come together. After a reload or a login there's no sound for alerts that were there before.
- From: 27 Dec
- Model: Sonnet · Effort: medium

**181. Last check of what my Phase 2 test found** ✔ done 27 Dec, on a copy of my data. The backup line was tried with stand-ins, not with the real OpenAI. Nobody has listened to the sound yet
- Build: every "Done when" of 173–180 once more on everything together, as admin and viewer, dark and light, on a copy of my data. Fix what's off.
- Done when: every line holds and all tests pass.
- From: like 167 and 172
- After 173–180 and 182
- Model: Opus · Effort: medium

**182. A reset by email refuses the password I already have** ✔ built 27 Dec, on `phase-2`
- Build: on the page of the "forgot password" link, my current password isn't accepted as the new one: "That's your current password. Choose a new one." The link still works after that.
- Not when an admin sets someone's password: the refusal would tell the admin what it is now.
- Done when: I type my current password → refused with that message. Another one, with the same link → saved.
- From: 27 Dec, found while I tested the emails
- Model: Opus · Effort: low

**183. The Live map's gateway box opens Usage** ✔ built 29 Dec, on `gateway-box-link`
- Build: a click on the gateway's box opens the Usage page, with the map's timeframe, provider and model.
- Done when: I pick 1 week and a model on the Live map and click the box → Usage opens with the same picks. Enter on the focused box does the same.
- From: 29 Dec
- Model: Opus · Effort: low

After 107, mine to do, not tasks for AI: re-run every test, my own code review pass, the mentor's review, the report.

---

# Open questions

**All answered (26 Dec).** The last five are in the table, the earlier ones here. Q10 was answered on 22 Dec: each demo page has its own small server, which holds the key (tasks 102–105). Q4 and Q5 were answered on 20 Dec and are in tasks 22 and 24. Q1 was answered on 22 Dec: `gpt-6-luna` and `claude-haiku-5-5`, one per company (task 5). Q6 was answered on 22 Dec: `northwind-1`'s backup is `gpt-6-luna` (tasks 69–73). Q2 was answered on 22 Dec: 500 tokens short, up to 4,000 long, both in the settings file (tasks 17, 18). Q3 (testing "a month passes") was answered on 22 Dec: a test-only "today" in the settings file, used instead of the real clock (tasks 22–24). Q13 (which model pick wins) was answered on 24 Dec: the dashboard sets the default, the app can pick another (tasks 111, 112). Q14 (one model or several) was answered on 24 Dec: one default per app (task 111). Q15 to Q17 were answered on 24 Dec: the 20 busiest are those with the most requests in the timeframe (140), 100 dummy apps share about 10,000 requests (130), and each list on the People page has its own "Load more" (136). Q11 (tests by hand or automated) was answered on 20 Dec by the hybrid blueprint: one test command, the AI writes the test code, I review the test list.

| # | Question | My answer (26 Dec) | For |
|---|---|---|---|
| Q7 | How are the emails sent? | A Gmail app password in `.env`, which I make and put in myself. Without one, the text only goes to the gateway's log | 90, 110, 113 |
| Q8 | An admin closes the warning bar. Does it come back? | There's no bar any more: the notification center replaces it. An alert leaves when it's fixed, and can't be cleared by hand | 89, 168 |
| Q9 | Live map: when does a provider count as "keeps failing", and for how long does an app show as "blocked"? | Its 5 newest tries all failed within the last 5 minutes. One good reply ends it. An app: as long as it's blocked. The map asks for news every 3 seconds | 91, 92, 168 |
| Q12 | How many wrong tries before a refusal, and for how long? | 5 wrong passwords, then 15 minutes, per username and per address. 20 made-up keys a minute per address | 108 |
| Q18 | Live map: an app outside the 20 gets blocked, or sends a request. Is it put on the map? | Blocked: yes, while it's blocked. Sending: no, its dot runs along the band of the other apps (AI, small choice) | 91, 92 |

# Clashes and recommendations

Suggestions only. Nothing here is in the list unless it says so. I accept or reject each, with a reason for the decisions log.

*v4 below is the UI prototype that was final until 22 Dec. v5 replaced it: it has the same pages, and draws my picks in 2, 3 and 7.*

**Where my notes disagreed, and what the list uses (the latest)**

1. **How keys are stored.** The HLD board still says "scrambled, shown once". The 18 Dec decision is locked (encrypted), and an admin can see it any time. *List uses 18 Dec.*
2. **Cancelling a key.** 17 Dec and the UI flows: cancel, then the admin clicks Create key. v4's button: "Cancel key and make a new one", one click, which I never picked. *Asked 20 Dec: two steps. List uses 17 Dec (task 48).* v4's button text is wrong; the real app says "Cancel key".
3. **New app form.** 19 Dec: the form has everything (name, developers, budgets, alert levels, limits, cap). v4: name and one developer only, which I never picked. *Asked 20 Dec: everything. List uses 19 Dec (tasks 44 and 54).* v4's box is missing fields; the real app has them.
4. **Requests list columns.** 19 Dec: time, app, company, model, status, time taken, tokens, cost. v4: time, ID, app, status, tokens, cost, took. *List uses v4.*
5. **Request steps.** 19 Dec: boxes joined left to right. v4: a waterfall. *List uses v4.*
6. **Usage page.** US-17 and 19 Dec: one line chart, one bar chart, a table by app, model and day, with Errors in the pick. v4: Errors is its own chart, and the table is by app only. *List uses v4.* Nothing in v4 shows numbers **by model**, which requirement 17 asks for. Recommendation: add the model to the CSV, or a "by model" switch on the table. *Answered 24 Dec: by model is on the page (task 85).*
7. **Fake provider.** US-08a said it costs nothing and has 6 modes. 20 Dec: it has a pretend price and a Northwind budget, and 8 modes. *List uses 20 Dec.* The stories, requirement 8 and the schema were updated the same day. v4's mode dropdown still shows the old list.
8. **A request with no company.** US-02 said it goes to OpenAI. 20 Dec: the model name decides and is always required. *List uses 20 Dec.* US-02 was updated the same day.

**Things I'd raise**

9. **Changing a developer's email.** US-04e says it's changed in one place, and the UI flows had a Save on each developer row. v4's Developers section only has Remove and Add. *Answered 22 Dec: built, in tasks 49 (backend) and 57 (Save on each row).*
10. **"Recent changes about this person"** on v4's Person page reads from the audit, which viewers can't see. Recommendation: admins only. *Answered 22 Dec: accepted, admins only. In task 42.*
11. **Request IDs and app names.** v4 shows `survey-chat_…` for "Survey chat". Recommendation: the ID uses the name in lowercase with hyphens, and "name already taken" compares that form, so "Survey chat" and "survey-chat" can't both exist. *Answered 22 Dec: accepted. Only letters and numbers count in names, so "Survey chat!" is taken too, and in the ID everything else becomes a hyphen. A name with no letter or number, like "!!!", is refused.*
12. **Feature order vs phases.** Three things sit in Phase 1 in the scope but need Phase 2 pieces, so the list moves them: switching while a company is marked down needs a basic backup (task 62, kept in Phase 1); charging a half-written reply needs the timeout (task 73, Phase 2); the 3-month alert needs the alert tasks (88–90, Phase 2).
13. **v4 extras.** Tasks 87 and 94, and parts of 53, 84, 85 and 86, are in v4 but in no story. They're marked so they can go last or be cut. *Answered 24 Dec: 87 and 94 stay in.*
14. **Time.** This is 107 tasks. Phase 1 is 66 of them, due 23 Dec, and each task has my predict, test and review steps. That doesn't fit. Options: move the dates, run several small tasks as one loop, or cut (v4 extras first, then the demo down to one app). My call, and worth raising with my mentor on 22 Dec. *Resolved 20 Dec by the hybrid decision: 12 learning batches, the rest AI mode (see `notes/work/working-with-ai-blueprint.md`).*
15. **Real credits.** Stage D can't start without the $5 credits. Everything before it runs on the fake provider.
16. **Northwind money in totals.** With a Northwind budget, fake spending would show up in Usage and "Budget this month". Recommendation: keep it in, labelled fake, since the fake provider is always shown anyway. *Answered 22 Dec for the Apps page (task 53): kept in. The Usage page is Phase 2.*
