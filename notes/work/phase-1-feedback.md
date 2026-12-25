# Phase 1 feedback: what to add, fix and change

> From the Phase 1 review, 24 Dec 2026. **Everything here for the AI is built (25 Dec, tasks 114–144), on `phase-1-review`.** Still open: my own points. **My test (25 Dec) found nine things: tasks 145–155, built the same day,** in [[notes/work/implementation-plan-test-findings|implementation-plan-test-findings]].
> **Phase 2 starts only when everything here is done** (my rule, 24 Dec).
> "Picked" = I chose it on 24 Dec. If a gap turns up, the AI asks me and doesn't assume (my rule, 24 Dec).

**What happens next, in this order** (my plan, 24 Dec):
- [x] 1. I review this file (done 24 Dec)
- [x] 2. The tasks for it: 114–144 in [[notes/work/tasks|tasks]], written by the AI (24 Dec)
  - [ ] I look through them
- [x] 3a. The design file: [[notes/design/system/11-phase-1-feedback-tasks-114-144|11-phase-1-feedback]] (24 Dec)
- [x] 3b. The implementation plan: [[notes/work/implementation-plan-phase-1-feedback|implementation-plan-phase-1-feedback]] (24 Dec)
- [x] 4. Only then we build (24 and 25 Dec)
- [ ] 5. I go through the code flow by flow, and test by hand (first test done 25 Dec)
- [x] 6. What the test found is built: 145–155 (25 Dec)
- [ ] 7. I test again

## General, from now on: I can explain every flow
I should know exactly how something works and how it gets onto the page. In the review I couldn't answer how the waiting page opens right after an admin approves someone.

- For any operation, I can explain the complete flow: the UI, the backend and the database, down to which file and which function.
- For that I need to look at the code myself and have a minimal understanding of it. Reading a summary isn't enough.
- [ ] **Learn basic PostgreSQL queries (me, not the AI),** so I can check the database part of a flow myself, in TablePlus (database `llm_gateway_phase1`, the one with the demo data): `SELECT`, `WHERE`, `ORDER BY`, `LIMIT`, `COUNT` with `GROUP BY`, and `JOIN`.

## A. Database
Change the existing database in place with new migrations, and keep the data. No new database. (Said again 24 Dec: not a new one next to it. A throwaway copy is only used for a rehearsal.) The one with the data is `llm_gateway_phase1`; `llm_gateway`, which `settings.yaml` points at, is still on an early version of the tables.

- [x] (Built 25 Dec, on `phase-1-review`) **A1. Number IDs.** Every table has a number `id` as its primary key, called just `id` (so `apps.id`, not `apps.app_id`). Picked: everywhere.
  - Companies and people use their name as the key today, so they get an `id`.
  - Requests and logins get one too. The request's text ID (shown to apps) and the login's random secret (in the cookie) move to columns of their own.
  - `developer_app` has no `id` today, only its two foreign keys. It gets one, and a developer still can't be on the same app twice.
- [x] (Built 25 Dec, on `phase-1-review`) **A2. Foreign keys point at `id`** and store only the ID, no names. Today `parts`, `budgets` and `audit_records` store the company's name, and `logins` stores the username.
- [x] (Built 25 Dec, on `phase-1-review`) **A3. `created_at` and `modified_at`.** Picked: both on every table, the audit too. Dates that already mean "created" are renamed to `created_at`, so nothing is stored twice: `signed_up_at` (people), `sent_at` (requests), `logged_in_at` (logins), `started_at` (parts) and `when` (audit).
  - Rows that are there already (24 Dec): the date comes from the audit where it's known, else it's the moment of the change.
  - The database sets `modified_at`, so a change by hand in TablePlus counts too (24 Dec).
  - On the audit, `modified_at` always equals `created_at`, because its rows never change.
- [x] (Built 25 Dec, on `phase-1-review`) **A4. Boolean names start with `is_` or `has_`.** Picked: all of them. `apps.deleted`, `keys.cancelled`, `parts.failed` and `budget_months.alert_sent` change. `companies.is_down` is already right.
- [x] (Built 25 Dec, on `phase-1-review`) **A5. Enums wherever possible:** request status, person role, person status, audit action. Today they're text, and the audit action has no check in the database.
- [x] (Built 25 Dec, on `phase-1-review`) **A6. Better audit structure.** Picked: IDs only. Who, person, developer, app, company and key as IDs, the action as an enum, then old value, new value and time.
  - **Unblock: back to "waiting"** (24 Dec). An admin approves them again. The person's row stays, so the audit can point to its ID, and they don't sign up again: they log in with the password they had. Today unblock deletes the row (`backend/app/services/people.py`, `unblock`), and the page's text and the tests say so too.
  - Old entries then show **today's** name, not the name at the time.
  - People are never really deleted. Today "unblock" deletes the row, so that has to change.
  - **Developers stay too** (24 Dec): someone taken off their last app stays in the database, on no app. Today the row is deleted.
  - The database refuses changes to audit records, so the migration has to lift that rule while it converts them, then put it back.
- [x] (Built 25 Dec, on `phase-1-review`) **A7. One table format,** with clear names for every table and column. Picked: the rules and all 12 tables, with old and new names, are in [[notes/design/07-schema-table-format|07-schema-table-format]].

## B. Search and speed
- [x] (Built 24 Dec, on `phase-1-review`) **B1. Find a key without loading and decrypting all of them.** Today every app request does this (`backend/app/services/key_check.py`). Explored, picked: a fingerprint column, `key_fingerprint`, so an app request takes one lookup. The admin's search stays "any part of a key" (as on 19 Dec) and decrypts only then. Details: [[notes/work/phase-1-feedback-research|phase-1-feedback-research]].
- [x] **B2. Search requests by input and output messages.** Picked: any text inside them, in all requests, in the same box as the request ID. That box doesn't exist yet, so it's built here. The picks for app and status stay in Phase 2 (24 Dec).
- For B3, B4 and B5 too, the search looks through all rows, not only the loaded ones (24 Dec).
- [x] **B3. Search the audit by "What".** Picked: a text box that searches what the "What" column shows. That sentence is put together from the action and the names, not stored, so the search has to look in those.
- [x] (Built 25 Dec, on `phase-1-review`) **B4. Search people.** Picked: by username, email, role and status, so typing "admin" or "waiting" works too.
- [x] **B5. Search apps by developer details,** on the Apps page. Picked: the developer's name and email, in the search box that's already there.

## C. Test data
- [x] **C1. 1,000 dummy people and 1,000 dummy apps.** Picked: in the current database, without audit entries (those can't be deleted), with a script that adds and removes them. Each app has a developer, a key and budgets, some have requests, and the people are a mix of roles and statuses (24 Dec). Realistic names with a mark, one test password to log in as them, and all requests on Northwind AI (24 Dec).
- [x] **C2. Check every page with that data.** The Apps and People pages load everything at once today. Picked: "Load more", 50 at a time, as on Requests and Audit.

## D. Pages
- [x] (Built 24 Dec, on `phase-1-review`) **D1. Better UI and use of space.** Too much empty space. Researched: [[notes/work/phase-1-feedback-research|phase-1-feedback-research]]. Picked: tighten v5, same look, pages stay centred at 1280 px. **[[notes/ui/ui-prototype-v6.html|ui-prototype-v6]] is the final design (24 Dec).** To do: make the real app look like it. Also in v6:
  - In lists, "done", "active" and "approved" are plain text. Colour is only for what needs a look.
  - The orange warning bar is hidden on the Live map, because "Needs attention" says the same.
  - On the app page, Save shows only after a change, and Remove is grey until pointed at.
  - Repeated text on the app page is said once.
  - The Audit has one "Change" column (`$50.00 → $30.00`) instead of old and new value.
- [x] **D2. Live map with 1,000 apps.** Picked: the 20 busiest, a "+980 more" line, and a search for the others.
- [x] (Built 25 Dec, on `phase-1-review`) **D3. Live map timeframe.** Picked: last hour, 1 day, 3 days, 1 week, 1 month, and a custom one. The page opens on the last hour.
  - It's a dropdown (24 Dec). The four tiles don't exist yet and are built here, not in Phase 2 (24 Dec). "Needs attention" and the limits stay in Phase 2 (task 94).
  - It changes the map and the tiles. "Spent this month" stays monthly, and "Needs attention" and the limits stay live.
- [x] **D4. Audit timeframe.** The same choices, sharing the same code. Picked: it opens on 1 week. The From and To dates it has today become "custom".
- [x] (Built 24 Dec, on `phase-1-review`) **D5. Viewers don't see People.** Picked: off their menu, and the gateway refuses it too, also for a typed address. Replaces the rule that viewers see the same lists as admins.
- [x] (Built 24 Dec, on `phase-1-review`) **D6. Show what's invalid right away,** not only on Save. Picked: about a second after typing stops, on every form: New app, login, sign-up, a person's new password, app details, developers, budgets, limits.
  - Login can only show what's wrong with the boxes themselves, such as an empty one. Whether the password is right shows after pressing the button.
- [x] (Built 25 Dec, on `phase-1-review`) **D7. Show how many people are waiting,** as a small number next to People in the menu, for admins. Needs a small backend change. Not in v6. It updates by itself every 30 seconds, which doesn't count as using the dashboard (24 Dec).
- [x] (Built 24 Dec, the database 25 Dec, on `phase-1-review`) **D8. "Providers" instead of "companies", everywhere:** the pages, the menu, the code and the database. Prototype v6 still says Companies; this pick wins.

## E. Code
- [x] (Built 24 Dec, on `phase-1-review`) **E1. Better folder structure.** Picked, for the backend: by type, `routers/`, `services/`, `models/`, `schemas/`, `core/`. Today 48 files sit in one folder, `backend/app/`. Only moves: no change in behaviour, and all tests still pass.
- [x] **E2. No duplicate code.** The exact same code isn't repeated anywhere, backend and frontend. Look for it after E1.

## Order (left to the AI, 24 Dec)
What runs side by side is under "Rounds" in [[notes/work/tasks|tasks]].
1. E1 and D8, so later work lands in the right folders and uses one word
2. A1 to A7 with B1, one table group after another. Next to it: D1 and D6, which only change the pages
3. C1, then B2 to B5, D2 to D5 and D7
4. E2, then C2 as the last check

## Open
Nothing. The last ones were answered on 24 Dec: the 20 busiest apps are those with the most requests in the timeframe, 100 dummy apps share about 10,000 requests, each list on the People page has its own "Load more", and searches run shortly after typing stops (only the key search waits for Enter).

## Answered: how does the waiting page open right after approval?
It asks. While the page is open, `frontend/src/App.tsx` asks the gateway "who am I?" every 3 seconds (`CHECK_APPROVAL_EVERY_MS`). Once the answer says "approved", the dashboard opens, so it takes up to about 3 seconds. The gateway doesn't push anything to the page.
