# Tasks (draft, 20 Dec 2026)

> **Draft for my review. Nothing is built until I accept this list.**
> Written by AI only from my notes: scope, requirements, user stories, schema, decisions log, UI flows and the locked UI (v5). No features of AI's own.
> This file says **what** to build and how I'll know it works. **How** to build each task goes in the implementation plan, written after this list is final.
> Where two notes disagreed, my latest pick was used. Where v4 was only drawn differently from something I picked, I was asked (20 Dec). Every such case is listed at the bottom under "Clashes and recommendations".

## How to read this

- **One task = one small change** I can review in about 15 minutes.
- **Done when** = the check I run myself. If it fails, the task isn't done.
- **From** = where the task comes from (US-07 = user story 7; a date = a row in the decisions log; v5 = the UI prototype Phase 1 was built from. Since 24 Dec the final look is v6, `notes/ui/ui-prototype-v6.html`: where they differ, v6 wins).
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
| **Phase 2: it survives and explains itself (by 27 Dec)** | | | |
| H | Retry, backup, early timeout | 67–73 | 12, 13, 14 |
| I | Limits | 74–77 | 15, 19 |
| J | Trace and search | 78–82 | 16, 18 |
| K | Usage, alerts, live map | 83–95 | 17, 20, live map |
| L | Checks on the whole thing | 96–100 | non-functional |
| M | Demo: Veridian Insights | 101–106 | demo |
| N | Finish | 107 | |
| O | Added 24 Dec (done before 107) | 108–113 | new |

## Batches and modes

> **Replaced 22 Dec** for tasks 16–66 and 102: the groups and order are in `building-workflow.md`. The model and effort on each task still count.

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
| 67 | 100 | Second copy from settings | ai | results |
| 68 | 101 | Demo data | ai | results |
| 69 | 102, 103, 105 | Three demo pages (102 is built in Phase 1, after 66) | ai-screen | click |
| 70 | 104, 106 | Send 50, AI unavailable, second copy | ai-screen | click |
| 71 | 107 | README | ai | results |

- **learning** = my full loop: predict, approve the approach, break-it ideas, read the code, run the tests, hunt bugs myself.
- **ai** = the AI builds and tests. "results" = I see the test results in one line. "test list" = the batch touches something risky, so I read the test list and add one break-it case if one is missing.
- **ai-screen** = screens only. I click through the "Done when" lines.
- **AI-only** = no prediction and no careful read. "none" = nothing to check. "test names, 2 min" = I read the test names. Batch 36 (task 55) must have a "viewer is refused" test.
- Every ai and ai-screen batch still gets my explain question.
- Batches 18, 44 and 50 each hold two risky tasks that share one mechanism, and batch 14 holds tasks 23 and 24. Kept as one batch each (my pick, 20 Dec).
- The one test command doesn't exist yet. It's built in batch 1.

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

# Phase 2: it survives and explains itself

> **Starts only when everything in `notes/work/phase-1-feedback.md` is done** (my rule, 24 Dec).

## Stage H: Retry, backup, early timeout

**67. Sort a company's errors into kinds**
- Build: every failure from a company becomes one of: small hiccup, too fast, out of money, written wrong, silent. The error is saved on the part.
- Done when: with the fake provider in each error mode, the failed part shows the right kind and the error text.
- From: US-13, 18 Dec (a failed try keeps its error)
- Model: Opus · Effort: medium

**68. One retry after a small hiccup**
- Build: a small hiccup is tried once more at the same company. Each try is its own part.
- Done when: fake provider on "error" → the request has two failed parts at the same company before anything else happens. "Too many requests" and "out of money" → one part only, no retry.
- From: US-13, 18 Dec (a part is one try)
- Model: Opus · Effort: high

**69. Switch to the backup when a company fails**
- Build: after a failed retry, "too fast" or "out of money", the request goes to the backup model, reserving from that company's budget first.
- Done when: the first company fails → the backup answers and its part is charged to its own budget. Not enough backup budget → "over budget for …" and nothing is sent. The request page shows which company it switched to and the failed part's error.
- From: US-14, 18 Dec
- Open Q6
- Model: Opus · Effort: high

**70. Both fail, and "written wrong"**
- Build: if the backup fails too, the app gets a clear error with the request ID. If the company says the request itself is wrong, the gateway stops: no retry, no backup.
- Done when: both fail → the app's error has the request ID, and the request is saved as failed with "provider failed". Fake provider on "written wrong" → one part, an error to the app, nothing sent to the backup.
- From: US-13, US-14, 18 Dec
- Model: Opus · Effort: high

**71. Early timeout: the reply never starts**
- Build: if no words arrive within 10 seconds, give up on this try and go to the backup, with no retry.
- Done when: fake provider on "never starts" → the backup takes over after about 10 seconds, and the first part shows a timeout.
- From: US-12, US-13
- Model: Opus · Effort: high

**72. Early timeout: the reply stops, or runs too long**
- Build: if the words stop for 10 seconds, or the reply is still being written after 60 seconds, give up and go to the backup. The 10 seconds start again with each new piece.
- Done when: fake provider on "stops halfway" → the backup takes over about 10 seconds after the last words. A slow reply that keeps sending pieces isn't cut off before 60 seconds, and is at 60.
- From: US-12, 17 Dec (the timer restarts)
- Model: Opus · Effort: xhigh

**73. A half-written reply is paid for**
- Build: a reply that was given up on is charged at an estimate from the words received, to the first company's budget. The app gets one complete reply from the backup, never a mix.
- Done when: after "stops halfway", the first part has an estimated cost above $0 charged to its own budget, the second part is charged to the backup's budget, the request's total is the two added, and the app's reply contains only the backup's words.
- From: US-06c, US-12, 18 Dec
- Model: Opus · Effort: high

## Stage I: Limits

**74. Requests per minute**
- Build: each app's requests-per-minute limit is checked after the key and before the budget. Going over is refused with "too many requests", which limit was hit, and when to try again.
- Done when: an app set to 3 a minute → the 4th within a minute is refused with the reason "too many requests: requests per minute" and a time to try again. Nothing is reserved for it. Another app still works.
- From: US-15, 18 Dec
- Model: Opus · Effort: high

**75. Tokens per minute**
- Build: the same for tokens per minute.
- Done when: an app over its tokens for the minute → refused with "too many requests: tokens per minute". A minute later it's accepted.
- From: US-15
- Model: Opus · Effort: high

**76. Cap on requests running at once**
- Build: the app's requests still "started" are counted. Over the cap, the next is refused with "too many at once, try again".
- Done when: cap 5, fake provider slow, 6 sent together → exactly one refused. When one finishes, the next is accepted.
- From: US-19
- Model: Opus · Effort: high

**77. App page: Limits section**
- Build: the three values with Save. A change works from the next request and goes in the audit.
- Done when: I lower a limit and the very next request over it is refused. The audit shows the old and new value. Viewers see values only.
- From: US-15, US-19, 19 Dec, v5
- Model: Sonnet · Effort: medium

## Stage J: Trace and search

**78. Save each check**
- Build: the Checks table: for each request, the key check, the limits check, the reserve and the settle, each with its start, end and passed or failed.
- Done when: a fine request has all four, passed, with times. A refused one has checks only up to the one that failed.
- From: US-16, schema (Checks)
- Model: Sonnet · Effort: high

**79. Seed 100,000 requests (test helper)**
- Build: a script that fills the request log with 100,000 made-up requests across a few apps and statuses.
- Done when: the script finishes and the Requests table has 100,000 more rows with parts.
- From: US-18 [DBMS indexing]
- Model: Sonnet · Effort: medium

**80. Request page: the steps**
- Build: on the request page, every step in order as v5's waterfall: received, key check, limits, reserve, each try at a company, settle. Each shows passed or failed and how long it took. Steps after a failed one are greyed out as skipped.
- Done when: a request that used the backup shows both companies' tries in order with the reason for the switch. A blocked request's steps end at the check that blocked it.
- From: US-16, v5 (waterfall)
- See clash 5
- Model: Sonnet · Effort: high

**81. Search requests**
- Build: search the log by exact ID, by app and by status, with the indexes from the schema.
- Done when: searching an ID gives exactly that request. One app plus "failed" gives only that app's failed requests. With 100,000 requests, both come back in under 1 second.
- From: US-18, schema (indexes)
- Model: Sonnet · Effort: high

**82. Requests page: search and filters**
- Build: the search box for a request ID and the picks for app and status, with a count of results.
- Done when: each filter narrows the list, and a search with no match says so.
- From: US-18, v5
- Model: Sonnet · Effort: medium

## Stage K: Usage, alerts, live map

**83. Usage numbers (backend)**
> A small version is in Phase 1 (23 Dec), with part of 85: four totals and the "By app" table for the last 7 days. The periods, models, days, charts and CSV stay here.
- Build: one address that adds up the request log: cost, tokens, requests and errors, by app, model and day, for a chosen period. Nothing is stored. Deleted apps still count.
- Done when: for one day and one app, the numbers equal what I add up from the request log by hand.
- From: US-17, 18 Dec (totals aren't stored)
- Model: Opus · Effort: medium

**84. Usage page: the pick and the main chart**
- Build: the Cost / Tokens / Requests pick, the period pick, and the main line chart per day with one line per app. The "Demo prices" label when in use.
- Done when: switching the pick redraws the chart, and each day's total matches task 83's numbers.
- From: US-17, 19 Dec, v5 (period pick: v5 extra)
- See clash 6
- Model: Sonnet · Effort: high

**85. Usage page: per-app bars and the table**
- Build: the ranked "per app" bars and the "By app" table (requests, tokens, cost, answered, median reply time, last request), with Download CSV.
- Also on the page: cost, tokens and requests **by model** (in scope since 24 Dec, requirement 17). How it looks is decided later.
- Done when: the table's totals equal the request log added up by hand, by app and by model. The CSV holds the same rows.
- From: US-17, v5 (CSV, answered, reply time: v5 extra), 24 Dec (by model)
- Model: Sonnet · Effort: medium

**86. Usage page: errors and reply time charts**
- Build: errors per day as stacked columns (refused, failed), and reply time per day as two lines (median and p95, the time 95 out of 100 replies beat).
- Done when: one day's refused and failed counts match the request log.
- From: US-17 (errors), v5 (reply time: v5 extra)
- Model: Sonnet · Effort: medium

**87. Usage page: the top tiles and "Budget this month"** (v5 extra)
- Build: the four number tiles with the change from the period before, and the budget bars per app and company: spent, reserved, alert level and the day the money runs out at this rate.
- Done when: each bar's spent and reserved match the app's Budgets section.
- From: v5
- Model: Sonnet · Effort: medium

**88. Budget alerts: when a warning starts and ends**
- Build: a budget is "in warning" when its money left, carry-over included, is at or below its alert amount, or when its top-up has stopped after 3 months without use. One address lists the current warnings.
- Done when: I spend a budget down to its alert amount → it's in the list. I raise the budget above it → it's gone.
- From: US-20, US-06a
- Model: Opus · Effort: high

**89. Warning bar and the warning in Budgets**
- Build: a short bar on every page naming the app, the company and what happened, with "Go to budgets" and a close button. The same warning stays in the app's Budgets section until it's fixed. Viewers see the bar too and can close it.
- Done when: a budget at its alert amount → the bar shows on every page. Close hides it, and the warning is still in the Budgets section. The link opens that section.
- From: US-20, 19 Dec
- Open Q8
- Model: Sonnet · Effort: medium

**90. Alert emails**
- Build: when the money left first drops to the alert amount, every admin gets one email. No more until a top-up lifts it back above and it drops again. "Sent" is kept on the budget month. The 3-months-unused alert is emailed too.
- Done when: crossing the alert amount → one email to each admin. More requests → no more emails. I restart → still no second email. After a top-up and a second drop → one more.
- From: US-20, US-06a, 19 Dec (one email per drop)
- Open Q7
- Model: Opus · Effort: medium

**91. Live map: the picture**
> A small version is in Phase 1 (23 Dec): my real apps and the three companies, up or down, with the requests of the last hour. It's loaded when the page opens. Blocked apps and Q9 stay here.
- Build: the Live map page, replacing the preview from task 33 (22 Dec): each app on one side, the gateway in the middle, OpenAI, Anthropic and Northwind AI (labelled "fake") on the other, joined by lines as in v5. Deleted apps aren't shown. A company marked down shows as down. A blocked app shows as blocked, with the reason.
- Done when: the map shows my apps and all three companies. I mark OpenAI down → it shows as down. An app that's over budget shows as blocked, with the reason.
- From: US-21, 19 Dec, v5
- Open Q9
- Model: Opus · Effort: high

**92. Live map: it moves without reloading**
- Build: new requests show moving from the app to the gateway to the company that answers, and a switch to the backup shows moving to the other company. Clicking a request opens its page.
- Done when: I send a request from the terminal and see it on the open map without reloading. A switched request shows on the backup's line. Clicking it opens its request page.
- From: US-21
- Open Q9
- Model: Opus · Effort: high

**93. Live map: the company box**
- Build: clicking OpenAI or Anthropic opens a small box with its state and Mark down or Mark up, which works the same as the Companies page. Viewers see the box with no button.
- Done when: marking a company down from the map changes the Companies page too, and is in the audit. A viewer has no button.
- From: US-21, 18–19 Dec
- Model: Sonnet · Effort: medium

**94. Live map: status line, tiles, "Needs attention", limit headroom** (v5 extra)
- Build: the one-line status, four number tiles, the "Needs attention" list (company down, low budget, app at its limit, unused 3 months) and the bars of requests per minute against each app's limit.
- Done when: with OpenAI marked down and one budget low, both are in "Needs attention" and the status line says OpenAI is down. With nothing wrong, the list is empty.
- From: v5
- Model: Sonnet · Effort: medium

**95. Admins and viewers land on the Live map**
- Build: after logging in, both roles land on the Live map. (Since 22 Dec they already land on its preview from task 33, so this only checks it with the real map.)
- Done when: an admin and a viewer both see the Live map first.
- From: 19 Dec
- Model: Sonnet · Effort: low

## Stage L: Checks on the whole thing

**96. When the database is down**
- Build: if the database can't be reached, a request is refused with a clear error and isn't sent to a company.
- Done when: I stop PostgreSQL and send a request → a clear error, and nothing reaches the fake provider.
- From: US-NF3
- Model: Opus · Effort: medium

**97. The gateway's own checks take under 100 ms**
- Build: add up each request's check times, and fix whatever is slow.
- Done when: for 20 normal requests, the time spent in the gateway's own checks (from task 78's times) is under 100 ms each.
- From: US-NF4
- Model: Opus · Effort: high

**98. Viewer sweep**
- Build: go through every address that changes something and make sure the backend refuses a viewer, and that no admin button shows for a viewer.
- Done when: logged in as a viewer, I call each change address directly → all refused. No page shows an admin button.
- From: US-10, 19 Dec (hidden, not greyed out)
- Model: Opus · Effort: high

**99. Empty, loading and error screens**
- Build: each page's "nothing yet", "loading" and "can't reach the gateway" screens, as v5 has them (type `setState("empty")`, `"loading"` or `"error"` in the browser console).
- Done when: a fresh copy with no apps shows the empty screens. With the backend stopped, each page shows the error screen with "Try again".
- From: 20 Dec (v5 has them), scope "pages start empty"
- Model: Sonnet · Effort: medium

**100. A second copy from the settings file only**
- Build: nothing new if the earlier tasks are right. Fix whatever stops a second copy from running with only its own settings file.
- Done when: a second copy with its own company name, port and database starts empty. An account from the first copy can't log in there.
- From: US-NF1
- Model: Sonnet · Effort: high

## Stage M: Demo: Veridian Insights

**101. Demo data**
- Build: a script that sets up Veridian Insights: the three apps with developers, keys and budgets, and the demo price list in the settings file.
- Done when: after running it on an empty copy, the dashboard shows the three apps with budgets, and "Demo prices" on the money pages.
- From: scope (demo), 20 Dec
- Model: Sonnet · Effort: medium

**102. Survey chat:** moved to Phase 1 (22 Dec), after task 66. Its small server is reused by tasks 103 and 105.

**103. Response summariser**
- Build: one page: I paste survey answers and get a summary.
- Done when: pasted answers → a summary, and the request shows under Response summariser.
- From: scope (demo)
- Model: Sonnet · Effort: medium

**104. "Send 50 at once"**
- Build: a button on the summariser page that sends 50 requests together.
- Done when: I press it → the summariser is refused for "too many" in the dashboard, while the Survey chat still gets answers.
- From: 20 Dec (flood button), scope (demo)
- Model: Sonnet · Effort: medium

**105. Market report writer**
- Build: one page: I pick a drug and get a short report.
- Done when: I pick a drug → a report, and the request shows under Market report writer.
- From: scope (demo)
- Model: Sonnet · Effort: medium

**106. "AI is unavailable", and the second copy**
- Build: each demo page shows "AI is unavailable, try again" when the gateway can't be reached. (Survey chat already does since task 102.) A QuickBites settings file for the second, empty copy.
- Done when: with the gateway stopped, all three pages show that message. With QuickBites running beside Veridian, a Veridian login fails there, and an app I create there shows only there.
- From: US-NF3, scope (demo, last minute)
- Model: Sonnet · Effort: medium

## Stage N: Finish

**107. README: how to set up and run**
- Build: the steps to install, fill `.env`, set up the database, start the gateway, the dashboard and the demo.
- Done when: following only the README on a clean folder, everything starts.
- From: README ("Nothing to run yet")
- Model: Sonnet · Effort: medium

## Stage O: Added 24 Dec

> My additions to Phase 2, on top of tasks 67–107. **Not started, and only when I say so.** Built before 107, so the README covers them. No model or effort picked yet.
> Lines marked "Assumed" are the AI's reading, for me to confirm.

**108. Stop floods and break-in attempts**
- Already in the list: an app that sends too much (1,000 requests, say) is refused by tasks 74–76, per app.
- Build, new: limits for whoever has no working key or login. Too many wrong passwords or made-up keys in a short time → refused for a while. Assumed: counted per address they come from, and wrong passwords per username too.
- Why it's needed: tasks 74–76 count per app, and a made-up key belongs to no app. Login has no limit on wrong passwords today.
- Done when: 1,000 requests at once with a made-up key → most are refused before any key is looked up, and a real app still gets answers. Many wrong passwords in a row → login is refused for a while, also with the right one.
- From: 24 Dec
- Open Q12

**109. Streaming**
- Build: an app that asks for streaming gets the reply in pieces, as it's written. Today it's refused with "streaming is not supported". The budget, cost and log must still be right at the end, also when the app hangs up halfway.
- Done when: Survey chat shows the reply word by word, and the saved request has the full reply, tokens and cost.
- From: 24 Dec. It was "cut for now", first to bring back (17 Dec)
- Goes after 67–73: once words have reached the app, the gateway can't quietly switch to the backup.

**110. Email to admins when someone waits for approval**
- Build: a sign-up emails every admin. **Only if it costs nothing.** A Gmail app password is free and is already an option for the alert emails (Q7), so both use the same sending code.
- Done when: someone signs up → each admin gets one email. If the email can't be sent, the sign-up still works.
- From: 24 Dec
- Open Q7

**111. Change the model in the dashboard**
- Build: a dropdown to choose an app's **default** model, used when its request names none. The app can pick another (24 Dec). It looks like `notes/ui/ui-references/06-model-picker-dropdown.png`: a search box, then each model with its company's icon. It lists only the models in the gateway's settings file.
- Changes the 20 Dec rule that every request must name a model: without one, the default is used instead of "bad request".
- Done when: an admin picks another default → the app's next request without a model uses it, a request that names a model still gets that one, and the audit shows the old and new default.
- One default model per app, not several (24 Dec). The ticks, Clear, Select all, Save and Load in the picture aren't built.
- From: 24 Dec

**112. Change the model in the app**
- Build: the same kind of dropdown in the demo apps, starting with Survey chat. What's picked here wins over the dashboard's default (24 Dec). Its model is fixed in its settings today.
- A model that isn't in the gateway doesn't go through. **The gateway already does this**: it answers "bad request: unknown model" and calls no company (`backend/app/chat_format.py`). New here: the app shows that message clearly.
- Done when: I pick another model → the next reply comes from it, and the request page shows it. A model that isn't in the gateway → refused with a clear message, and no company is called.
- From: 24 Dec. Changes the 22 Dec pick that Survey chat's model is only in its settings

**113. Forgot password**
- Build: someone who forgot their password sets a new one themselves, by email. An admin can still set one for them (US-09c).
- Done when: I ask for a new password from the login page, get an email, set a new one and log in with it. The old one no longer works.
- From: 24 Dec. It was cut on 17 Dec
- Uses the same sending code as 90 and 110 (open Q7)

After 107, mine to do, not tasks for AI: re-run every test, my own code review pass, the mentor's review, the report.

---

# Open questions

None of these stop the list from being reviewed. Each names the tasks it holds up. Q7 and Q9 (how updates arrive) can wait for the implementation plan. Q10 was answered on 22 Dec: each demo page has its own small server, which holds the key (tasks 102–105). Q4 and Q5 were answered on 20 Dec and are in tasks 22 and 24. Q1 was answered on 22 Dec: `gpt-6-luna` and `claude-haiku-5-5`, one per company (task 5). Q6 was answered on 22 Dec: `northwind-1`'s backup is `gpt-6-luna` (tasks 69–73). Q2 was answered on 22 Dec: 500 tokens short, up to 4,000 long, both in the settings file (tasks 17, 18). Q3 (testing "a month passes") was answered on 22 Dec: a test-only "today" in the settings file, used instead of the real clock (tasks 22–24). Q13 (which model pick wins) was answered on 24 Dec: the dashboard sets the default, the app can pick another (tasks 111, 112). Q14 (one model or several) was answered on 24 Dec: one default per app (task 111). Q11 (tests by hand or automated) was answered on 20 Dec by the hybrid blueprint: one test command, the AI writes the test code, I review the test list.

| # | Question | Quick picks | Holds up |
|---|---|---|---|
| Q7 | How are the emails sent? | A Gmail app password in `.env` / something else | 90, 110, 113 |
| Q8 | An admin closes the warning bar. Does it come back? | Stays closed until a new warning / back on the next login | 89 |
| Q9 | Live map: when does a company count as "keeps failing", and for how long does an app show as "blocked"? | — | 91, 92 |
| Q12 | How many wrong tries before a refusal, and for how long? | — | 108 |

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
