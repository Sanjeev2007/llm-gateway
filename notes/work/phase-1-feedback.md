# Phase 1 feedback: what to add, fix and change

> From the Phase 1 review, 24 Dec 2026. **Nothing here is started. Build only when I say so.**
> **Phase 2 starts only when everything here is done** (my rule, 24 Dec).
> "Picked" = I chose it on 24 Dec. "Assumed" = the AI filled a gap and I haven't confirmed it.

## General, from now on: I can explain every flow
I should know exactly how something works and how it gets onto the page. In the review I couldn't answer how the waiting page opens right after an admin approves someone.

- For any operation, I can explain the complete flow: the UI, the backend and the database, down to which file and which function.
- For that I need to look at the code myself and have a minimal understanding of it. Reading a summary isn't enough.
- [ ] **Learn basic PostgreSQL queries (me, not the AI),** so I can check the database part of a flow myself, in TablePlus (database `llm_gateway_phase1`, the one with the demo data): `SELECT`, `WHERE`, `ORDER BY`, `LIMIT`, `COUNT` with `GROUP BY`, and `JOIN`.

## A. Database
Change the existing database in place with new migrations, and keep the data. No new database. The one with the data is `llm_gateway_phase1`; `llm_gateway`, which `settings.yaml` points at, is still on an early version of the tables.

- [ ] **A1. Number IDs.** Every table has a number `id` as its primary key, called just `id` (so `apps.id`, not `apps.app_id`). Picked: everywhere.
  - Companies and people use their name as the key today, so they get an `id`.
  - Requests and logins get one too. The request's text ID (shown to apps) and the login's random secret (in the cookie) move to columns of their own.
  - `developer_app` has no `id` today, only its two foreign keys. It gets one, and a developer still can't be on the same app twice.
- [ ] **A2. Foreign keys point at `id`** and store only the ID, no names. Today `parts`, `budgets` and `audit_records` store the company's name, and `logins` stores the username.
- [ ] **A3. `created_at` and `modified_at`** where needed. Assumed: both on tables whose rows change, only `created_at` on the audit. Times that already mean this (`signed_up_at`, `sent_at`) aren't stored twice.
- [ ] **A4. Boolean names start with `is_` or `has_`.** Picked: all of them. `apps.deleted`, `keys.cancelled`, `parts.failed` and `budget_months.alert_sent` change. `companies.is_down` is already right.
- [ ] **A5. Enums wherever possible:** request status, person role, person status, audit action. Today they're text, and the audit action has no check in the database.
- [ ] **A6. Better audit structure.** Picked: IDs only. Who, person, developer, app, company and key as IDs, the action as an enum, then old value, new value and time.
  - **Unblock: back to "waiting"** (24 Dec). An admin approves them again. The person's row stays, so the audit can point to its ID, and they don't sign up again: they log in with the password they had. Today unblock deletes the row (`backend/app/people.py`, `unblock`), and the page's text and the tests say so too.
  - Old entries then show **today's** name, not the name at the time.
  - People are never really deleted. Today "unblock" deletes the row, so that has to change (see Open).
  - The database refuses changes to audit records, so the migration has to lift that rule while it converts them, then put it back.
- [ ] **A7. One table format:** the same column order and naming in every table, and no names where an ID will do.

## B. Search and speed
- [ ] **B1. Find a key without loading and decrypting all of them.** Today every app request does this (`backend/app/key_check.py`). Explored, picked: a fingerprint column, so an app request takes one lookup. The admin's search stays "any part of a key" (as on 19 Dec) and decrypts only then. Details: [[notes/work/phase-1-feedback-research|phase-1-feedback-research]].
- [ ] **B2. Search requests by input and output messages.** Assumed: finds any text inside them, in all requests and not only the loaded page.
- [ ] **B3. Search the audit by "What".** Assumed: a text box next to the filters. The sentence is put together from the action and the names, not stored, so the search has to look in those.
- [ ] **B4. Search people.** Assumed: by username and email.
- [ ] **B5. Search apps by developer details,** on the Apps page. Assumed: name and email, in the search box that's already there.

## C. Test data
- [ ] **C1. 1,000 dummy people and 1,000 dummy apps.** Picked: in the current database, without audit entries (those can't be deleted), with a script that adds and removes them.
- [ ] **C2. Check every page with that data.** The Apps and People pages load everything at once today, so they probably need paging.

## D. Pages
- [ ] **D1. Better UI and use of space.** Too much empty space. Researched: [[notes/work/phase-1-feedback-research|phase-1-feedback-research]]. Picked: tighten v5, same look, pages stay centred at 1280 px. **[[notes/ui/ui-prototype-v6.html|ui-prototype-v6]] is the final design (24 Dec).** To do: make the real app look like it. Also in v6:
  - In lists, "done", "active" and "approved" are plain text. Colour is only for what needs a look.
  - The orange warning bar is hidden on the Live map, because "Needs attention" says the same.
  - On the app page, Save shows only after a change, and Remove is grey until pointed at.
  - Repeated text on the app page is said once.
  - The Audit has one "Change" column (`$50.00 → $30.00`) instead of old and new value.
- [ ] **D2. Live map with 1,000 apps.** Picked: the 20 busiest, a "+980 more" line, and a search for the others.
- [ ] **D3. Live map timeframe.** 1 day, 3 days, 1 week, 1 month, and a custom one. Assumed: today's "last hour" stays as a choice too.
- [ ] **D4. Audit timeframe.** The same choices, sharing the same code. The From and To dates it has today become "custom".
- [ ] **D5. Viewers don't see People.** Off their menu. Assumed: the gateway refuses it too, also for a typed address. Replaces the rule that viewers see the same lists as admins.
- [ ] **D6. Show what's invalid right away,** not only on Save. Assumed: when I leave a field, and the message goes as soon as it's right. First the New app form, then wherever it applies: login and sign-up, a person's new password, app details, developers, budgets.
- [ ] **D7. Show how many people are waiting,** as a small number next to People in the menu, for admins. Needs a small backend change. Not in v6.

## E. Code
- [ ] **E1. Better folder structure.** Picked, for the backend: by type, `routers/`, `services/`, `models/`, `schemas/`, `core/`. Today 48 files sit in one folder, `backend/app/`. Only moves: no change in behaviour, and all tests still pass.
- [ ] **E2. No duplicate code.** The exact same code isn't repeated anywhere, backend and frontend. Look for it after E1.

## Suggested order (AI, not decided)
1. E1, so later work lands in the right folders
2. A1 to A7 together, because they change the same tables
3. B1
4. C1, so the searches and pages are built against real amounts
5. B2 to B5 and D2 to D7
6. D1, then E2 and C2 as the last check

## Open
- [ ] The "Assumed" points above: confirm or change

## Answered: how does the waiting page open right after approval?
It asks. While the page is open, `frontend/src/App.tsx` asks the gateway "who am I?" every 3 seconds (`CHECK_APPROVAL_EVERY_MS`). Once the answer says "approved", the dashboard opens, so it takes up to about 3 seconds. The gateway doesn't push anything to the page.
