# Schema: tables from my answers (started 18 Dec 2026)

> Built only from my answers to AI's questions, one at a time. AI writes the attributes from what I said. Nothing here is AI's own idea.
> **Open** = my answer didn't cover it yet. Decided later, by me.
> Each answer is also logged in [[notes/log/02-decisions-log|02-decisions-log]].
> Features covered so far: 4 (gateway key per app), plus the key search and developers that came out of it; 5 (cost); 6 (budgets); 7 (request log); 8 (fake provider, outage switch); 9 (sign up and login); 10 (roles); 11 (audit); 12 (early timeout); 13 (retries); 14 (backup); 15 (limits); 16 (trace); 17 (usage page: nothing stored, totals are added up from the request log, Q88); 18 (search: ID and status are on the request, app is read through the key); 19 (cap on running requests); 20 (budget alerts); 1, 2, 3 (nothing in the database, see below).
> Costs and prices keep all their decimals (decided 17 Dec), so $0.0002 is never saved as $0.
> **Table and column names are exactly as in the database** (`llm_gateway_phase1`, 27 Dec, with Phase 2's changes), in the same order. The rules behind the names, and the old names, are in [[notes/design/07-schema-table-format|07-schema-table-format]]. Rules that changed on 24 Dec are marked, and so is what Phase 2 changed.
> The picture: [[notes/design/07-schema-diagram.svg|07-schema-diagram]], the same as the [whiteboard](https://claude.ai/artifact/DBaGzwJjfqcMcrFTqDsrKs).

## Reading order
A table comes after every table it points to, so nothing is used before it's explained. The numbers are the same in the picture.

| Nr. | Table | In one line |
|---|---|---|
| 1 | dashboard_users | Someone signs up and is approved |
| 2 | logins | They log in |
| 3 | apps | An admin adds an app |
| 4 | developers | The people who work on apps |
| 5 | app_developers | Who works on which app |
| 6 | gateway_keys | The app gets its key |
| 7 | ai_providers | OpenAI, Anthropic and the fake one |
| 8 | budgets | How much the app may spend at each provider |
| 9 | budget_months | What's left of it this month |
| 10 | requests | The app sends a request with its key |
| 11 | request_attempts | Each try at a provider, with its tokens and cost |
| 12 | request_checks | What the gateway checked for it, and when |
| 13 | audit_records | Who changed or looked at what, and when |

## dashboard_users
Everyone with a dashboard account.

| Attribute | What it holds | From my answer |
|---|---|---|
| id | The row's number, and its primary key | 24 Dec: every table has one |
| username | Name they log in with. Unique, even among removed people. Capitals don't count: "Raj" and "raj" are the same (22 Dec). Can't be changed once signed up (Q127) | Q45; Q55: "already taken" |
| email | Their email (for budget alerts). Unique, even among removed people. Capitals don't count (22 Dec) | Q45; 17 Dec decision; Q55 |
| password_hash | The password, stored as a hash (Argon2, 22 Dec), never as plain text | Requirement 9 |
| role | Admin or viewer | Requirement 10 |
| status | Waiting, approved, rejected or removed | 18 Dec to-do note; Q54: "add a 4th status called removed" |
| created_at | When they signed up | Q45 |
| modified_at | When the row last changed. The database sets it itself | 24 Dec |

Rules from my answers:
- Who approved them and when is only in the audit and read from there (Q46).
- A removed person stays, with status "removed", so the audit still shows their username (Q53, Q54). An admin can set them back to approved, always as a viewer; an admin can promote them again (Q56, Q57).
- The blocked list is just the sign-ups with status "rejected": username and email come from here, when they were blocked from the audit (Q49). No separate table.
- Removing someone from the blocked list deletes their old sign-up, so they can sign up again (Q48). **Changed 24 Dec:** they go back to "waiting" and keep their account (task 117).

## logins
Who is logged in right now (HLD basic tables).

| Attribute | What it holds | From my answer |
|---|---|---|
| id | The row's number, and its primary key | 24 Dec: every table has one |
| dashboard_user_id | Who is logged in | Q50: "who they are" |
| cookie_secret | The random text in the browser's cookie. Whoever has it is logged in, so it's never the `id`, which can be guessed | 24 Dec |
| last_used_at | When they last used the dashboard. The login ends a day after this | Q52: "from when they stopped using it" |
| created_at | When they logged in | Q50: "when they logged in" |
| modified_at | When the row last changed. The database sets it itself | 24 Dec |

Rules from my answers:
- A removed person is logged out straight away (17 Dec decision).
- A login ends a day after they last used it (Q51, Q52).
- One person can be logged in on several devices at once; each is its own login (Q129). Removing a person ends all of them.

## apps
One row per app, deleted or not.

| Attribute | What it holds | From my answer |
|---|---|---|
| id | The row's number, and its primary key | 24 Dec: every table has one |
| name | The app's name, e.g. App 1. Unique: a second app with a taken name is refused, even if the old one was deleted (Q111). Only letters and numbers are compared, so "Survey chat", "survey-chat" and "Survey chat!" are one name, and a name needs at least one letter or number (22 Dec). "invalid" is a reserved name and is refused (Q115). An admin can rename an app; its old request IDs keep the old name (Q118). Old names stay taken, so no two apps' IDs ever start the same (Q119). Old names are read from the audit's rename records (`old_value`), not stored again (Q120) | Q107: "name"; Q109: "app name already taken" |
| max_requests_per_minute | Saved with the app from task 44, used from task 74, like the two below (22 Dec). How many requests the app may send per minute. Set by an admin; a change applies straight away | Q80: "admin sets them per app, new limits apply straight away" |
| max_tokens_per_minute | How many tokens the app may use per minute. Same rules | Q80 |
| max_running_requests | Most requests the app may have running at once. On restart after a crash, requests still "started" are marked failed with reason "gateway crashed" (Q90), and the money reserved for them goes back to the budget (Q91). Set by an admin. How many are running = its requests with status "started", counted, not stored | Q89: "admin sets it per app, counts requests with status started" |
| default_model_name | The model used when a request names none. Never empty. `gpt-6-luna` for the apps from before Phase 2. An admin can change it | 26 Dec (Phase 2, task 111) |
| is_deleted | Yes or no. A deleted app is kept, so old requests still show its name and that it was deleted | Q110: "the app name and that it was deleted" |
| created_at | When the app was added | 24 Dec |
| modified_at | When the row last changed. The database sets it itself | 24 Dec |

Who added the app, and when, is only in the audit and read from there (Q107, Q108). **Changed 24 Dec:** when is also `created_at` on the app (task 118).

When an app is deleted: its key is cancelled and its budgets stop topping up (Q112).

## developers
Everyone who works on an app (not dashboard users). Each one is stored once (Q101).

| Attribute | What it holds | From my answer |
|---|---|---|
| id | The row's number, and its primary key | 24 Dec: every table has one |
| name | Their name | Q100: "name and email" |
| email | Their email. Capitals don't count (22 Dec). Unique: adding a developer with a taken email is refused (19 Dec decision). Changed in one place only | Q100; Q101: "her email is stored once" |
| created_at | When they were first added | 24 Dec |
| modified_at | When the row last changed. The database sets it itself | 24 Dec |

## app_developers
Which developer works on which app: a link between the two, holding only who works on each app now. Recorded by the admin when adding the app; developers can be added and removed (Q4–5: "a field that stores who is working on the app", "ability to remove and add devs").

| Attribute | What it holds | From my answer |
|---|---|---|
| id | The row's number, and its primary key | 24 Dec: every table has one |
| app_id | Which app | Q4–5, Q101 |
| developer_id | Which developer. The same one is on an app only once | Q4–5, Q101 |
| created_at | When they were put on the app | 24 Dec |
| modified_at | When the row last changed. The database sets it itself | 24 Dec |

Rules from my answers (developers and keys):
- An app only lists who works on it now. When a developer was added or removed is kept only in the audit and read from there (Q102, Q103: "only in the audit").
- A developer who works on no apps any more is removed from the developer list; the audit still has their name and email (Q106). **Changed 24 Dec:** their row stays, on no app (task 117).
- The developer list holds each developer once (Q101). An app can have many developers and a developer many apps, so which developer works on which app is a separate link between the two, not a column on either (follows from Q4–5 and Q101).
- Removing a developer cancels the app's key and makes a new one at once. The admin sends it to the remaining developers. The app doesn't work until they put it in.
- If the last developer is removed, the new key is still made. It stays unused until an admin adds a new developer and sends them the key, or the app is deleted (changed 19 Dec).

## gateway_keys
One row per gateway key, working or cancelled.

| Attribute | What it holds | From my answer |
|---|---|---|
| id | The row's number, and its primary key | 24 Dec: every table has one |
| app_id | Which app the key belongs to | Q3: "the app that was used" |
| encrypted_key | The key, stored locked (encrypted) with a secret in `.env`. Admins can unlock and see it | Q9: "go with encrypted" |
| key_fingerprint | Made from the key, and can't be turned back into it. A request finds its key with it in one lookup. Empty only for an old key that couldn't be unlocked | 24 Dec (B1) |
| is_cancelled | Yes or no: whether the key has been cancelled. Checked on every request | Q47: "the key itself should say if it's cancelled" |
| created_at | When the key was made | 24 Dec |
| modified_at | When the row last changed. The database sets it itself | 24 Dec |

Rules from my answers:
- Who created or cancelled a key, and when, is only in the audit and read from there (Q46). **Changed 24 Dec:** when it was created is also `created_at` on the key (task 120).
- One working key per app (17/18 Dec decision).
- Admins can search keys by any part of the key. The search runs on Enter only. The results show the app with a "key match" mark, not the full key (22 Dec). Each match counts as a look, and each look is an audit record (Q62, Q63).

## ai_providers
OpenAI, Anthropic and the fake provider. My answers call them "companies".

| Attribute | What it holds | From my answer |
|---|---|---|
| id | The row's number, and its primary key | 24 Dec: every table has one |
| name | The name used in `settings.yaml`, e.g. `openai`, so the two can be matched. Unique | Features 1–3: providers come from the settings file |
| is_down | Whether an admin has marked it down right now (outage switch) | Q37: "admin should be able to see what is down and up currently" |
| created_at | When the row was made | 24 Dec |
| modified_at | When the row last changed. The database sets it itself | 24 Dec |

Rules from my answers:
- Using the switch goes in the audit, who and when (Q43). When a request finds a provider down, that goes in the audit too (Q37 follow-up).
- Only the first 2 requests in one outage go in the audit: the first shows it's down, the second confirms it (Q39, Q40). Each new outage gets its own 2 (Q41). After a restart, the gateway reads the audit to tell whether it's still the same outage (Q42).
- The fake provider's mode isn't stored. After a restart it goes back to its default mode, which is answering normally like a real provider (Q44, Q126).

## budgets
One per app per provider (17 Dec: "each app has a separate budget for each company").

| Attribute | What it holds | From my answer |
|---|---|---|
| id | The row's number, and its primary key | 24 Dec: every table has one |
| app_id | Which app | 17 Dec decision |
| ai_provider_id | Which provider (OpenAI, Anthropic, or the fake provider since 20 Dec) | 17 Dec decision; 20 Dec: "pretend price + budget" |
| monthly_amount | Added every month, e.g. $50 | Q22: "50 should be added in Jan" |
| alert_below_amount | The warning goes off when the money left is this amount or less (e.g. $40 or less left), Q95. Set by an admin, per app per provider | Q93: "admin sets it per app per company, as a dollar amount" |
| created_at | When the budget was first set | 24 Dec |
| modified_at | When the row last changed. The database sets it itself | 24 Dec |

Rules from my answers (alerts):
- Only one email, when the money left first drops to the alert amount or below. Not one for every request after that (Q96). If a top-up lifts it back above and it drops again, one more email (Q97). The gateway must remember the email was sent, even after a restart (Q98). It's kept on the budget month (`is_alert_sent`, Q99).

## budget_months
One per budget per month, so past months stay visible. A "month" starts on the top-up date, which isn't always the 1st (Q27).

| Attribute | What it holds | From my answer |
|---|---|---|
| id | The row's number, and its primary key | 24 Dec: every table has one |
| budget_id | Which app's budget at which provider | Q22 follow-up: December's spending still visible in January |
| month_starts_on | The day this month's $50 was added, e.g. 10 May. The next one starts a month later, e.g. 10 June. Set on the 31st: the last day of a shorter month, then the 31st again (22 Dec) | Q22 follow-up, Q27: "10 June" |
| added_amount | What was added that month, e.g. $50. Stays even if the monthly amount changes later | Q31: "50" |
| carried_over_amount | Money carried in from the month before, e.g. $20. A deliberate copy: it could be worked out, but that means going back through every month, so it's stored at the top-up. Changed 22 Dec (was "never changed"): only the money that isn't reserved carries over at the top-up, and what the waiting requests don't use is added when they're done | Q121, Q122: "store it on each budget month" |
| spent_amount | What was spent that month | Q22 follow-up |
| reserved_amount | Money held right now by requests still waiting for a reply. Stored here and changed as requests start and finish (Q123: "stored on the budget month"). A deliberate copy: it equals the `reserved_amount` of the tries (before Phase 2: of the requests) that haven't ended, added up. Every start and finish updates both in the same transaction, so they can't drift (Q125) | Q28: "they should be able to see that 2 is reserved" |
| is_alert_sent | Yes or no: whether the budget alert email went out this budget month | Q99: "on the budget month, alert sent yes or no" |
| created_at | When that month began | 24 Dec |
| modified_at | When the row last changed. The database sets it itself | 24 Dec |

Rules from my answers:
- Unspent money carries over: $20 left in December + $50 = $70 for January (Q22 follow-up).
- No use for 3 months: the admins get an alert, and the top-up stops by itself (Q23, Q24).
- Lowering the monthly amount doesn't touch what's left; the new amount comes at the next top-up: $35 left + $20 = $55 (Q30). Raising it counts right away: this month's `added_amount` goes up to the new amount (changed 23 Dec).
- A request is checked against the money that isn't reserved, straight away. Not enough: refused. A retry after earlier requests finish can go through (Q29).
- With the top-up stopped, the app can still spend what's left. At $0, the top-up starts again and the $50 is added straight away (Q25, Q26). From then on it comes on that date each month (Q27).
- "At $0" means the money left can't cover a request; that request then goes through (20 Dec).
- A new budget tops up on the same day each month, counted from the day it was set: set 15 Dec, next 15 Jan (20 Dec).
- A request still waiting at a top-up is paid by the old month, the one it was sent in (22 Dec).
- "Not used for 3 months" means no request passed the budget check. That the top-up has stopped isn't stored, it's worked out (22 Dec).
- The gateway was off for several top-up dates: every missed month is added (22 Dec).

## requests
One row per request an app sends, whatever happened to it.

| Attribute | What it holds | From my answer |
|---|---|---|
| id | The row's number, only for links inside the database. Apps and the dashboard know a request by its `request_code` | 24 Dec: every table has one |
| gateway_key_id | Which key sent it. Empty for a made-up key | Q1–2 |
| request_code | `app1_20261217_163045_8f3k`: app, date, time, random part. For a made-up key: the word `invalid` where the app goes, e.g. `invalid_20261217_163045_8f3k` (Q114) | Q14–16 |
| prompt | The full request the app sent | 17 Dec decision: keep the full prompt and reply |
| reply | The full reply sent back | 17 Dec decision |
| replied_at | When the reply came back. Empty when no reply came back, e.g. refused (Q36). Time taken = replied_at − created_at, worked out, not stored | Q35: "time received"; follow-up: time taken is the difference |
| status | started, done, failed (HLD, 17 Dec) or refused | Q32: "see it was refused" |
| status_reason | Why it was refused or failed, in plain words, e.g. "out of money", "invalid key", "provider failed" | Q32: "just out of money or something should be stored"; Q33: invalid key is another reason; Q34: "provider failed"; Q82: "too many requests, and which limit was hit" (e.g. "too many requests: tokens per minute") |
| created_at | When the app sent the request (when it reached the gateway) | Q35: "time sent" |
| modified_at | When the row last changed. The database sets it itself | 24 Dec |

**Moved in Phase 2 (task 68):** `budget_month_id` and `reserved_amount` were here. They're on each attempt now, because each try reserves its own money.

Which app sent a request isn't stored on it: it's read from the key (Q116, Q117: "only on the key").

Deliberate copies (Q86): `status` and `status_reason` are kept on the request even though they could be worked out from the checks and the attempts. It's clearer to read and faster to show and search. Both are written once, when the request ends, and never change after, so the copy can't drift.

Model, tokens, prices and cost are not on the request: they're on each attempt, below (Q71). Nor is the provider it switched to: that's read from the attempts and shown (Q72: "only in the part, drop it"). Nor is why it switched (Q78–80): for a normal switch it's the `error_message` on the failed attempt before the backup; for an outage switch it's worked out from the audit (provider marked down at that time).

## request_attempts
One attempt per try at a provider. A normal request has one; one that switched to the backup has two; a retry is its own attempt too, even at the same provider (Q69, Q71: "only in the part, not on the request"; Q75: "two parts, one per try, both openai"). My answers call an attempt a "part", and a provider a "company".

| Attribute | What it holds | From my answer |
|---|---|---|
| id | The row's number, and its primary key | 24 Dec: every table has one |
| request_id | Which request it's an attempt of | Q69 |
| ai_provider_id | Which provider this attempt went to (e.g. OpenAI) | Q69: "openai how much used and claude how much used" |
| budget_month_id | Which budget month holds this try's reserved money. Empty if nothing was reserved. Needed because when a stopped top-up starts again, the old and new month can both be today, so the date can't tell them apart | 22 Dec decision; on the attempt since Phase 2 (26 Dec) |
| model_name | The model this provider used | Q19: "model input price"; Q70 |
| input_tokens | Tokens sent | Q19 |
| output_tokens | Tokens received | Q19 |
| input_price_per_million | The model's real input price per million tokens when the request was sent | Q20: "show that this was the price then" |
| output_price_per_million | The model's real output price per million tokens when the request was sent | Q20 |
| reserved_amount | How much money this try reserved from the budget. Used to release it when the try ends or after a crash | Q124: "on the request, reserved amount"; on the attempt since Phase 2 (26 Dec) |
| real_cost | Cost at the real price list, at the time it was sent. Never worked out again. Charged to this provider's budget | Q17: "what was available at that time", plus requirement 5 (a request shows both costs); Q69 |
| demo_cost | Cost of this attempt at the demo price list, at the time. Empty when the real price list is in use. The request's demo total is these added up, not stored | Q17, Q18, requirement 5; Q113: "each part shows its own demo cost, request adds them up" |
| failure_kind | What kind of failure ended this try: `hiccup`, `too_fast`, `out_of_money`, `written_wrong`, `silent` or `key_refused`. Empty if it didn't fail, and for failures from before Phase 2 | Phase 2 (task 67) |
| error_message | The error this try got. Empty if it didn't fail | Q74: "the error" |
| ended_at | When this try ended. Time taken = ended_at − created_at, worked out, not stored | Q87: "when it ended, time taken is calculated" |
| is_failed | Whether this try failed | Q74: "that it failed" |
| created_at | When this attempt started. The earlier attempt went first; a later one is the backup | Q73: "by the time each part started" |
| modified_at | When the row last changed. The database sets it itself | 24 Dec |

Rules from my answers (backup):
- If the first provider stops halfway and the backup takes over, the first provider's budget pays for the half it wrote. The request's cost shows both attempts added together (Q68).
- What each provider used on a request is kept separately (OpenAI's attempt, Anthropic's attempt). The total is worked out from the attempts, not stored (Q69).
- Each attempt keeps: model, tokens in, tokens out, and the prices at that time (Q70), plus how much it used (Q69).
- A failed try that was retried is its own attempt (Q75). It keeps that it failed and the error (Q74). When it was retried is the next attempt's `created_at`, read from there, not stored again.
- If the gateway crashes while a reply is coming in, that attempt is marked failed with error "gateway crashed", and its tokens and cost are left empty (unknown, not zero). Nothing is counted while the reply arrives. The real number is on the provider's own usage page. Known limit: in a crash the budget comes out very slightly under what was really spent (Q92).
- A try that failed straight away, before writing anything: model empty, prices empty (no model, so no prices), tokens zero, cost zero (Q76, Q77).

## request_checks
What the gateway does before asking a provider and after the reply, for the trace (feature 16). New in Phase 2 (task 78).

| Attribute | What it holds | From my answer |
|---|---|---|
| id | The row's number, and its primary key | 24 Dec: every table has one |
| request_id | Which request it was for | Q84 |
| request_attempt_id | Which try it was for: a reserve and a settle belong to one. Empty for `key` and `limits`, and for a reserve that failed, because then no try was started | Phase 2 (task 78) |
| name | Which check: `key`, `limits`, `reserve` (money) or `settle` (the cost) | Q84: "each check" |
| ended_at | When it ended | Q84: "and ended" |
| is_passed | Yes or no: whether it passed | Q85: "each check shows its result pass or failed" |
| created_at | When it started | Q84: "when it started" |
| modified_at | When the row last changed. The database sets it itself | 24 Dec |

A request with a backup has two reserves and two settles. That changes "one per check per request" (Q84).

## audit_records
Who did what and when (requirement 11). It only points at people, developers, apps, providers and keys, which are never deleted, so it shows their names as they are now (24 Dec, tasks 117 and 123).

| Attribute | What it holds | From my answer |
|---|---|---|
| id | The row's number, and its primary key | 24 Dec: every table has one |
| done_by_id | The admin who did it, by ID, including using the outage switch. Empty when a request found a provider down; empty means that. | Requirement 11; Q38: "no who here, leave it NA so NA means down" |
| done_to_id | The person it was done to, by ID (e.g. approved, promoted). Empty when not about a person. | Q60: "the username of the person" |
| developer_id | For anything about a developer (added, removed, name or email changed): which one. **Changed 24 Dec:** was their name and email as they were then. Now today's are shown | Q104, Q105; 24 Dec |
| app_id | Which app it was about (e.g. App 1) | Q59: "the app and company too" |
| ai_provider_id | Which provider it was about (e.g. OpenAI) | Q59 |
| gateway_key_id | For anything about a key (created, cancelled, looked at): which key, by its id. Never the key itself. When the key was made is the key's own `created_at` | Q130: "store the key id in the audit record"; Q131 |
| action | What was done, one of a fixed list, e.g. `key_created`. New in Phase 2: `limit_changed`, `default_model_changed` and `password_reset` | Requirement 11 |
| old_value | The value before the change (e.g. $50) | Q58: "changed from x to y" |
| new_value | The value after the change (e.g. $20) | Q58 |
| created_at | When | Requirement 11 |
| modified_at | When the row was written. A record never changes, so this doesn't either | 24 Dec |

Rules from my answers:
- Audit records can't be edited or deleted, by anyone (Q61), and are kept forever, never cleaned up (Q66).
- Every time an admin looks at a key, it's an audit record (Q62). There's no separate key looks list; "last looked at, and by whom" is read from the audit (Q63: "only in the audit, drop the key looks list").

## Keys and DBMS topics (from my answers)
Worked out on 19 Dec from the answers above. Where a choice follows from an answer, the answer is cited. The open points were answered on 19 Dec (Q127–131); the database product is picked with the stack.

Rule (19 Dec): a fact is never stored twice; it's always read from the original, unless a copy has a real use or makes it faster. Then it's a deliberate copy and written down as one.

### 1. DBMS type: relational
Relational, not NoSQL. My answers need:
- changes that succeed or fail together (requirements 6 and 11; Q125: reserved and the request in one transaction);
- tables that point at each other and are read through each other (Q116: a request's app is read through its key; Q46: who and when are read from the audit);
- the same fixed fields on every row (every request has the same attributes).

Product: **PostgreSQL** (picked 20 Dec with the stack): it locks only the one budget row during check-and-reserve. Needs: transactions, and two requests for one budget at once handled correctly (requirement 6).

### 2. Keys

Every table's primary key is `id` (24 Dec, tasks 118–123). What was unique before is still unique, as an alternate key.

| Table | Alternate keys (unique) | Foreign keys | Why, from my answers |
|---|---|---|---|
| dashboard_users | username; email, both in any capitals | none | Both stay unique, even for removed people (Q55). A username never changes once signed up (Q127) |
| logins | cookie_secret | dashboard_user_id → dashboard_users | One person can be logged in on several devices at once (Q129), so the person alone isn't unique |
| apps | name, comparing only letters and numbers | none | Name is unique (Q109) but can change (Q118). A key that changes would have to change everywhere it's used, so the name is the alternate key |
| developers | email, in any capitals | none | Email is unique (19 Dec decision) but can change (Q101). Name isn't unique |
| app_developers | (app_id, developer_id) | app_id → apps, developer_id → developers | One row per developer per app, current only (Q101–103) |
| gateway_keys | key_fingerprint | app_id → apps | The key itself is encrypted (Q9) and may be replaced. One working key per app (Q6): `app_id` is unique among keys that aren't cancelled |
| ai_providers | name | none | Providers come from the settings file (features 1–3); `is_down` is kept per provider (Q37) |
| budgets | (app_id, ai_provider_id) | app_id → apps, ai_provider_id → ai_providers | One budget per app per provider (17 Dec) |
| budget_months | (budget_id, month_starts_on) | budget_id → budgets | One per budget per top-up (Q27) |
| requests | request_code | gateway_key_id → gateway_keys (empty for a made-up key, Q13) | request_code is unique by design (Q14–16, Q114). It holds the app name as it was then (Q118) |
| request_attempts | none | request_id → requests, ai_provider_id → ai_providers, budget_month_id → budget_months (empty if nothing was reserved, 22 Dec) | Several attempts per request (Q69, Q75); nothing answered makes one unique by itself |
| request_checks | none | request_id → requests, request_attempt_id → request_attempts (empty when it's not about a try) | A request with a backup has two reserves and two settles (task 78) |
| audit_records | none | done_by_id and done_to_id → dashboard_users, developer_id → developers, app_id → apps, ai_provider_id → ai_providers, gateway_key_id → gateway_keys (Q130) | Never edited or deleted (Q61). Everything is a foreign key, because nobody is deleted any more (24 Dec, tasks 117, 123) |

Super keys: any primary or candidate key plus more columns (e.g. request_code + status). They're not used on their own.

### 3. Functional dependencies (what decides what)
- Each primary key decides every other column in its table.
- gateway_keys.id → app_id (Q116). That's why there's no `app_id` on requests: requests.id → gateway_key_id → app_id would be a transitive dependency.
- (app_id, ai_provider_id) → monthly_amount, alert_below_amount on budgets.
- model_name does **not** decide input_price_per_million and output_price_per_million, because prices change over time (Q17, Q20). The price on an attempt is what was paid then, so it belongs to the attempt.
- tokens and prices → real_cost on the same attempt. real_cost is kept anyway: it's the cost at the time and is never worked out again (Q17).
- Derived, so not stored: time taken (Q35, Q87), the request's total cost (Q69), which provider it switched to (Q72), why it switched (Q78–80), the last key look (Q63), usage totals (Q88), how many requests are running (Q89).

### 4. Anomalies avoided
- **Update:** a developer's email is changed in one place (Q101). Who did what and when lives only in the audit (Q46, Q103, Q108).
- **Insert:** a developer can exist before working on an app, because the link is its own table (Q101). A provider's is_down exists without any request.
- **Delete:** people and apps are never deleted, only marked (Q53–54, Q110), so old requests and audit records still show them. Audit records are never deleted (Q61, Q66).

### 5. ER diagram

```mermaid
erDiagram
    dashboard_users ||--o{ logins : "logged in as"
    apps ||--o{ app_developers : "worked on by"
    developers ||--o{ app_developers : "works on"
    apps ||--o{ gateway_keys : has
    apps ||--o{ budgets : has
    ai_providers ||--o{ budgets : "budget at"
    budgets ||--o{ budget_months : "one per top-up"
    gateway_keys |o--o{ requests : sends
    budget_months |o--o{ request_attempts : "holds money for"
    ai_providers ||--o{ request_attempts : answers
    requests ||--o{ request_attempts : "one per try"
    requests ||--o{ request_checks : "checked by"
    request_attempts |o--o{ request_checks : "for a try"
    dashboard_users |o--o{ audit_records : "done_by_id"
    dashboard_users |o--o{ audit_records : "done_to_id"
    apps |o--o{ audit_records : about
    developers |o--o{ audit_records : about
    gateway_keys |o--o{ audit_records : about
    ai_providers |o--o{ audit_records : about
```

Requests with a made-up key have no key, so `gateway_key_id` can be empty. An audit record only fills in the links it's about.

### 6. Normalization: 3NF
- **1NF:** one value per cell. Several developers per app went to their own link table, not a list in one cell (Q4–5, Q101). Several tries per request went to request_attempts (Q69–71).
- **2NF:** no column depends on only a part of a key. Every primary key is one column (`id`), and on budgets and budget_months the other columns need the whole two-column unique key.
- **3NF:** no column depends on another non-key column, apart from the 4 deliberate copies (status, status_reason, carried_over_amount, and reserved_amount on budget_months), each kept on purpose (Q86, Q122, Q125). The app was taken off requests for this (Q117).
- **BCNF:** every table above is also in BCNF, because each one's only determinants are its candidate keys (apart from the deliberate copies).

### 7. Indexes
On what my answers search or join often:

| Table | Index on | Because |
|---|---|---|
| requests | status | Search by status (feature 18); counting running requests (Q89) |
| requests | (gateway_key_id, created_at) | Per-minute limits (Q80) and the cap (Q89) count one app's recent requests |
| requests | created_at | Usage by day (Q88), the Requests list, the Live map |
| request_attempts | request_id | Trace and total cost read a request's attempts (Q69, Q73) |
| request_attempts | created_at | Live map: requests per provider (24 Dec) |
| request_attempts | (budget_month_id, request_id) | When a budget was last used (Phase 2) |
| request_checks | request_id; request_attempt_id | A request's steps, and deleting tries (Phase 2) |
| audit_records | created_at; app_id; action | Last key look (Q63), old app names (Q120), outage records (Q39–42) |
| audit_records | done_to_id | A person's history on their page (24 Dec) |

The alternate keys in section 2 have an index too, made by their unique rule: that's how a login, "already taken", a request's key and the current budget month are found. How much each one saves is timed in [[notes/design/07-schema-table-format|07-schema-table-format]].

Primary keys are indexed automatically. Key search by any part of the key (Q12) can't use an index, because the keys are encrypted: every key is unlocked and compared. **Changed 24 Dec:** that's only the admins' search. An app's request finds its key by the indexed `key_fingerprint` (task 120).

### 8. Transactions and ACID
Each of these succeeds or fails as one:
- **Request starts:** check money left minus reserved, then reserve and set reserved_amount on the attempt (Q28–29, Q124–125; on the request before Phase 2). Two requests together, money for one: exactly one passes (requirement 6).
- **Since Phase 2, each try does this** (task 68): it reserves, and is settled at its end. If another try follows, settling the old one and reserving for the new one is one transaction.
- **Try ends:** settle the real cost into spent_amount, take the try's reserved_amount off the month's reserved_amount. If it was the last try, write the request's status and status_reason (Q86, Q125). If a new month started while it waited, what it didn't use is added to the new month's carried_over_amount in the same transaction (22 Dec).
- **Crash recovery:** requests still "started" → failed with "gateway crashed", and their reserved money released (Q90–91).
- **Any admin change and its audit record** save together or not at all (requirement 11).
- **Removing a developer:** remove the link, cancel the key, make the new key, write the audit records (Q6, Q103).
- **Deleting an app:** mark it deleted, cancel its key, stop its top-ups (Q110, Q112).
- **Top-up:** new budget month with added_amount and carried_over_amount (Q22, Q122), where carried_over_amount is the money that isn't reserved (22 Dec); is_alert_sent starts as no (Q99).

## Not in the database
- Feature 1, one endpoint: just one address in the code. The key on each request tells which app it is.
- Feature 2, same format for both providers: the model list (model, which provider, input and output price, for the real and demo price lists) lives in the settings file, not the database. Adding a provider means changing only the settings file. Attempts keep their own copy of the prices, so old requests stay right when prices change. (AI suggested, I agreed.)
- Feature 3, provider keys: kept in `.env` on the gateway's server, never in the database, never shown or logged.
