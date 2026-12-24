# Schema: tables from my answers (started 18 Dec 2026)

> Built only from my answers to AI's questions, one at a time. AI writes the attributes from what I said. Nothing here is AI's own idea.
> **Open** = my answer didn't cover it yet. Decided later, by me.
> Each answer is also logged in [[notes/log/02-decisions-log|02-decisions-log]].
> Features covered so far: 4 (gateway key per app), plus the key search and developers that came out of it; 5 (cost); 6 (budgets); 7 (request log); 8 (fake provider, outage switch); 9 (sign up and login); 10 (roles); 11 (audit); 12 (early timeout); 13 (retries); 14 (backup); 15 (limits); 16 (trace); 17 (usage page: nothing stored, totals are added up from the request log, Q88); 18 (search: ID and status are on the request, app is read through the key); 19 (cap on running requests); 20 (budget alerts); 1, 2, 3 (nothing in the database, see below).
> Costs and prices keep all their decimals (decided 17 Dec), so $0.0002 is never saved as $0.
> **Changed 24 Dec, built 25 Dec:** every table got new names, a number `id`, `created_at` and `modified_at`. The new tables are in [[notes/design/07-schema-table-format|07-schema-table-format]], built in tasks 118–123: that file is how the tables are now. This one has the old names, and why each column exists. Rules that changed are marked.

## Keys
One row per gateway key, working or cancelled.

| Attribute | What it holds | From my answer |
|---|---|---|
| key | The key, stored locked (encrypted) with a secret in `.env`. Admins can unlock and see it | Q9: "go with encrypted" |
| app | Which app the key belongs to | Q3: "the app that was used" |
| cancelled | Yes or no: whether the key has been cancelled. Checked on every request | Q47: "the key itself should say if it's cancelled" |

Rules from my answers:
- Who created or cancelled a key, and when, is only in the audit and read from there (Q46). **Changed 24 Dec:** when it was created is also `created_at` on the key (task 120).
- One working key per app (17/18 Dec decision).
- Admins can search keys by any part of the key. The search runs on Enter only. The results show the app with a "key match" mark, not the full key (22 Dec). Each match counts as a look, and each look is an audit record (Q62, Q63).

## Apps
Only what my answers so far said. The rest comes with later features.

| Attribute | What it holds | From my answer |
|---|---|---|
| name | The app's name, e.g. App 1. Unique: a second app with a taken name is refused, even if the old one was deleted (Q111). Only letters and numbers are compared, so "Survey chat", "survey-chat" and "Survey chat!" are one name, and a name needs at least one letter or number (22 Dec). "invalid" is a reserved name and is refused (Q115). An admin can rename an app; its old request IDs keep the old name (Q118). Old names stay taken, so no two apps' IDs ever start the same (Q119). Old names are read from the audit's rename records (from), not stored again (Q120) | Q107: "name"; Q109: "app name already taken" |
| deleted | Yes or no. A deleted app is kept, so old requests still show its name and that it was deleted | Q110: "the app name and that it was deleted" |
| requests_per_minute | Saved with the app from task 44, used from task 74, like the two below (22 Dec). How many requests the app may send per minute. Set by an admin; a change applies straight away | Q80: "admin sets them per app, new limits apply straight away" |
| tokens_per_minute | How many tokens the app may use per minute. Same rules | Q80 |
| max_running | Most requests the app may have running at once. On restart after a crash, requests still "started" are marked failed with reason "gateway crashed" (Q90), and the money reserved for them goes back to the budget (Q91). Set by an admin. How many are running = its requests with status "started", counted, not stored | Q89: "admin sets it per app, counts requests with status started" |

Who added the app, and when, is only in the audit and read from there (Q107, Q108). **Changed 24 Dec:** when is also `created_at` on the app (task 118).

When an app is deleted: its key is cancelled and its budgets stop topping up (Q112).

## Developers
Everyone who works on an app (not dashboard users). Each one is stored once (Q101).

| Attribute | What it holds | From my answer |
|---|---|---|
| name | Their name | Q100: "name and email" |
| email | Their email. Capitals don't count (22 Dec). Unique: adding a developer with a taken email is refused (19 Dec decision). Changed in one place only | Q100; Q101: "her email is stored once" |

Which developer works on which app: a link between the two, holding only who works on each app now. Recorded by the admin when adding the app; developers can be added and removed (Q4–5: "a field that stores who is working on the app", "ability to remove and add devs").

Rules from my answers (developers and keys):
- An app only lists who works on it now. When a developer was added or removed is kept only in the audit and read from there (Q102, Q103: "only in the audit").
- A developer who works on no apps any more is removed from the developer list; the audit still has their name and email (Q106). **Changed 24 Dec:** their row stays, on no app (task 117).
- The developer list holds each developer once (Q101). An app can have many developers and a developer many apps, so which developer works on which app is a separate link between the two, not a column on either (follows from Q4–5 and Q101).
- Removing a developer cancels the app's key and makes a new one at once. The admin sends it to the remaining developers. The app doesn't work until they put it in.
- If the last developer is removed, the new key is still made. It stays unused until an admin adds a new developer and sends them the key, or the app is deleted (changed 19 Dec).

## Requests
Only what my answers so far said. The rest comes with features 5 to 20.

| Attribute | What it holds | From my answer |
|---|---|---|
| request_id | `app1_20261217_163045_8f3k`: app, date, time, random part. For a made-up key: the word `invalid` where the app goes, e.g. `invalid_20261217_163045_8f3k` (Q114) | Q14–16 |
| key | Which key sent it. Empty for a made-up key | Q1–2 |
| status | started, done, failed (HLD, 17 Dec) or refused | Q32: "see it was refused" |
| reason | Why it was refused or failed, in plain words, e.g. "out of money", "invalid key", "provider failed" | Q32: "just out of money or something should be stored"; Q33: invalid key is another reason; Q34: "provider failed"; Q82: "too many requests, and which limit was hit" (e.g. "too many requests: tokens per minute") |
| prompt | The full request the app sent | 17 Dec decision: keep the full prompt and reply |
| reply | The full reply sent back | 17 Dec decision |
| reserved_amount | How much money this request reserved from the budget. Used to release it when the request finishes or after a crash | Q124: "on the request, reserved amount" |
| budget_month_id | Which budget month holds the reserved money. Empty if nothing was reserved. Needed because when a stopped top-up starts again, the old and new month can both be today, so the date can't tell them apart | 22 Dec decision |
| sent_at | When the app sent the request (when it reached the gateway) | Q35: "time sent" |
| received_at | When the reply came back. Empty when no reply came back, e.g. refused (Q36). Time taken = received_at − sent_at, worked out, not stored | Q35: "time received"; follow-up: time taken is the difference |

Which app sent a request isn't stored on it: it's read from the key (Q116, Q117: "only on the key").

Deliberate copies (Q86): status and reason are kept on the request even though they could be worked out from the checks and parts. It's clearer to read and faster to show and search. Both are written once, when the request ends, and never change after, so the copy can't drift.

Model, tokens, prices and cost are not on the request: they're in each company's part, below (Q71). Nor is the company it switched to: that's read from the parts and shown (Q72: "only in the part, drop it"). Nor is why it switched (Q78–80): for a normal switch it's the error on the failed part before the backup; for an outage switch it's worked out from the audit (company marked down at that time).

## Parts
One part per try at a company. A normal request has one part; one that switched to the backup has two; a retry is its own part too, even at the same company (Q69, Q71: "only in the part, not on the request"; Q75: "two parts, one per try, both openai").

| Attribute | What it holds | From my answer |
|---|---|---|
| request | Which request it's part of | Q69 |
| company | Which company did this part (e.g. OpenAI) | Q69: "openai how much used and claude how much used" |
| started_at | When this part started. The earlier part went first; a later one is the backup | Q73: "by the time each part started" |
| ended_at | When this try ended. Time taken = ended_at − started_at, worked out, not stored | Q87: "when it ended, time taken is calculated" |
| failed | Whether this try failed | Q74: "that it failed" |
| error | The error this try got. Empty if it didn't fail | Q74: "the error" |
| model | The model this company used | Q19: "model input price"; Q70 |
| tokens_in | Tokens sent | Q19 |
| tokens_out | Tokens received | Q19 |
| input_price | The model's real input price when the request was sent | Q20: "show that this was the price then" |
| output_price | The model's real output price when the request was sent | Q20 |
| real_cost | Cost at the real price list, at the time it was sent. Never worked out again. Charged to this company's budget | Q17: "what was available at that time", plus requirement 5 (a request shows both costs); Q69 |
| demo_cost | Cost of this part at the demo price list, at the time. Empty when the real price list is in use. The request's demo total is these added up, not stored | Q17, Q18, requirement 5; Q113: "each part shows its own demo cost, request adds them up" |

Rules from my answers (backup):
- If the first company stops halfway and the backup takes over, the first company's budget pays for the half it wrote. The request's cost shows both parts added together (Q68).
- What each company used on a request is kept separately (OpenAI's part, Anthropic's part). The total is worked out from the parts, not stored (Q69).
- Each company's part keeps: model, tokens in, tokens out, and the prices at that time (Q70), plus how much it used (Q69).
- A failed try that was retried is its own part (Q75). It keeps that it failed and the error (Q74). When it was retried is the next part's started_at, read from there, not stored again.
- If the gateway crashes while a reply is coming in, that part is marked failed with error "gateway crashed", and its tokens and cost are left empty (unknown, not zero). Nothing is counted while the reply arrives. The real number is on the company's own usage page. Known limit: in a crash the budget comes out very slightly under what was really spent (Q92).
- A try that failed straight away, before writing anything: model empty, prices empty (no model, so no prices), tokens zero, cost zero (Q76, Q77).

## Checks
What the gateway does before asking a company and after the reply, for the trace (feature 16). One per check per request.

| Attribute | What it holds | From my answer |
|---|---|---|
| request | Which request it was for | Q84 |
| check | Which check: key, limits, reserve money, settle the cost | Q84: "each check" |
| started_at | When it started | Q84: "when it started" |
| ended_at | When it ended | Q84: "and ended" |
| result | Passed or failed | Q85: "each check shows its result pass or failed" |

## Budgets
One per app per company (17 Dec: "each app has a separate budget for each company").

| Attribute | What it holds | From my answer |
|---|---|---|
| app | Which app | 17 Dec decision |
| company | Which company (OpenAI, Anthropic, or the fake provider since 20 Dec) | 17 Dec decision; 20 Dec: "pretend price + budget" |
| monthly_amount | Added every month, e.g. $50 | Q22: "50 should be added in Jan" |
| alert_amount | The warning goes off when the money left is this amount or less (e.g. $40 or less left), Q95. Set by an admin, per app per company | Q93: "admin sets it per app per company, as a dollar amount" |

Rules from my answers (alerts):
- Only one email, when the money left first drops to the alert amount or below. Not one for every request after that (Q96). If a top-up lifts it back above and it drops again, one more email (Q97). The gateway must remember the email was sent, even after a restart (Q98). It's kept on the budget month (alert_sent, Q99).

## Budget months
One per budget per month, so past months stay visible. A "month" starts on the top-up date, which isn't always the 1st (Q27).

| Attribute | What it holds | From my answer |
|---|---|---|
| budget | Which app's budget at which company | Q22 follow-up: December's spending still visible in January |
| starts_on | The day this month's $50 was added, e.g. 10 May. The next one starts a month later, e.g. 10 June. Set on the 31st: the last day of a shorter month, then the 31st again (22 Dec) | Q22 follow-up, Q27: "10 June" |
| added | What was added that month, e.g. $50. Stays even if the monthly amount changes later | Q31: "50" |
| spent | What was spent that month | Q22 follow-up |
| reserved | Stored here and changed as requests start and finish (Q123: "stored on the budget month"). A deliberate copy: it equals the reserved_amount of the requests still "started", added up. Every start and finish updates both in the same transaction, so they can't drift (Q125).  Money held right now by requests still waiting for a reply | Q28: "they should be able to see that 2 is reserved" |
| carried_over | Money carried in from the month before, e.g. $20. A deliberate copy: it could be worked out, but that means going back through every month, so it's stored at the top-up. Changed 22 Dec (was "never changed"): only the money that isn't reserved carries over at the top-up, and what the waiting requests don't use is added when they're done | Q121, Q122: "store it on each budget month" |
| alert_sent | Yes or no: whether the budget alert email went out this budget month | Q99: "on the budget month, alert sent yes or no" |

Rules from my answers:
- Unspent money carries over: $20 left in December + $50 = $70 for January (Q22 follow-up).
- No use for 3 months: the admins get an alert, and the top-up stops by itself (Q23, Q24).
- Lowering the monthly amount doesn't touch what's left; the new amount comes at the next top-up: $35 left + $20 = $55 (Q30). Raising it counts right away: this month's `added` goes up to the new amount (changed 23 Dec).
- A request is checked against the money that isn't reserved, straight away. Not enough: refused. A retry after earlier requests finish can go through (Q29).
- With the top-up stopped, the app can still spend what's left. At $0, the top-up starts again and the $50 is added straight away (Q25, Q26). From then on it comes on that date each month (Q27).
- "At $0" means the money left can't cover a request; that request then goes through (20 Dec).
- A new budget tops up on the same day each month, counted from the day it was set: set 15 Dec, next 15 Jan (20 Dec).
- A request still waiting at a top-up is paid by the old month, the one it was sent in (22 Dec).
- "Not used for 3 months" means no request passed the budget check. That the top-up has stopped isn't stored, it's worked out (22 Dec).
- The gateway was off for several top-up dates: every missed month is added (22 Dec).

## Companies
OpenAI, Anthropic and the fake provider.

| Attribute | What it holds | From my answer |
|---|---|---|
| is_down | Whether an admin has marked it down right now (outage switch) | Q37: "admin should be able to see what is down and up currently" |

Rules from my answers:
- Using the switch goes in the audit, who and when (Q43). When a request finds a company down, that goes in the audit too (Q37 follow-up).
- Only the first 2 requests in one outage go in the audit: the first shows it's down, the second confirms it (Q39, Q40). Each new outage gets its own 2 (Q41). After a restart, the gateway reads the audit to tell whether it's still the same outage (Q42).
- The fake provider's mode isn't stored. After a restart it goes back to its default mode, which is answering normally like a real provider (Q44, Q126).

## Audit records
Who did what and when (requirement 11). Only what my answers so far said; feature 11 comes later.

| Attribute | What it holds | From my answer |
|---|---|---|
| who | The admin who did it, including using the outage switch. Empty when a request found a company down; empty means that. **Changed 24 Dec:** stored as the person's ID (task 123) | Requirement 11; Q38: "no who here, leave it NA so NA means down" |
| what | What was done | Requirement 11 |
| app | Which app it was about (e.g. App 1) | Q59: "the app and company too" |
| company | Which company it was about (e.g. OpenAI) | Q59 |
| key | For anything about a key (created, cancelled, looked at): which key, by its id. Never the key itself. When the key was made is read from its "key created" record (Q131) | Q130: "store the key id in the audit record"; Q131 |
| person | The username of the person it was done to (e.g. approved, promoted). Empty when not about a person. **Changed 24 Dec:** stored as the person's ID (task 123) | Q60: "the username of the person" |
| developer_name | For a developer added or removed: their name as it was then. **Changed 24 Dec:** replaced by the developer's ID, today's name is shown (task 123) | Q104: "the audit should store her name and email"; Q105: "as they were at the time" |
| developer_email | Their email as it was then. A snapshot, not a duplicate: it never changes, even if theirs does later. **Changed 24 Dec:** replaced by the developer's ID (task 123) | Q104, Q105 |
| from | The value before the change (e.g. $50) | Q58: "changed from x to y" |
| to | The value after the change (e.g. $20) | Q58 |
| when | When | Requirement 11 |

Rules from my answers:
- Audit records can't be edited or deleted, by anyone (Q61), and are kept forever, never cleaned up (Q66).
- Every time an admin looks at a key, it's an audit record (Q62). There's no separate key looks list; "last looked at, and by whom" is read from the audit (Q63: "only in the audit, drop the key looks list").

## People
Everyone with a dashboard account.

| Attribute | What it holds | From my answer |
|---|---|---|
| username | Name they log in with. Unique, even among removed people. Capitals don't count: "Raj" and "raj" are the same (22 Dec). Can't be changed once signed up (Q127) | Q45; Q55: "already taken" |
| email | Their email (for budget alerts). Unique, even among removed people. Capitals don't count (22 Dec) | Q45; 17 Dec decision; Q55 |
| password | Stored as a hash (Argon2, 22 Dec), never as plain text | Requirement 9 |
| role | Admin or viewer | Requirement 10 |
| status | Waiting, approved, rejected or removed | 18 Dec to-do note; Q54: "add a 4th status called removed" |

Rules from my answers:
- Who approved them and when is only in the audit and read from there (Q46).
- A removed person stays, with status "removed", so the audit still shows their username (Q53, Q54). An admin can set them back to approved, always as a viewer; an admin can promote them again (Q56, Q57).
- The blocked list is just the sign-ups with status "rejected": username and email come from here, when they were blocked from the audit (Q49). No separate table.
- Removing someone from the blocked list deletes their old sign-up, so they can sign up again (Q48). **Changed 24 Dec:** they go back to "waiting" and keep their account (task 117).
| signed_up_at | When they signed up | Q45 |

## Logins
Who is logged in right now (HLD basic tables).

| Attribute | What it holds | From my answer |
|---|---|---|
| person | Who is logged in | Q50: "who they are" |
| logged_in_at | When they logged in | Q50: "when they logged in" |
| last_used_at | When they last used the dashboard. The login ends a day after this | Q52: "from when they stopped using it" |

Rules from my answers:
- A removed person is logged out straight away (17 Dec decision).
- A login ends a day after they last used it (Q51, Q52).
- One person can be logged in on several devices at once; each is its own login (Q129). Removing a person ends all of them.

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

| Table | Primary key | Candidate / alternate keys | Foreign keys | Why, from my answers |
|---|---|---|---|---|
| Apps | app id | name (unique) | none | Name is unique (Q109) but can change (Q118). A key that changes would have to change everywhere it's used, so the name is the alternate key and an id is the primary key |
| Developers | developer id | email (unique, 19 Dec decision) | none | Email is unique (19 Dec decision) but can change (Q101), so it's the alternate key, not the primary key. Name isn't unique |
| Developer ↔ app link | (developer, app) | none | developer → Developers, app → Apps | One row per developer per app, current only (Q101–103) |
| Keys | key id | none | app → Apps | The key itself is encrypted (Q9) and may be replaced; an id is used instead. One working key per app (Q6) |
| Requests | request_id | none | key → Keys (empty for a made-up key, Q13), budget_month_id → Budget months (empty if nothing was reserved, 22 Dec) | request_id is already unique by design (Q14–16, Q114). It holds the app name as it was then (Q118) |
| Parts | part id | none | request → Requests, company → Companies | Several parts per request (Q69, Q75); nothing answered makes one part unique by itself |
| Checks | (request, check) | none | request → Requests | Each check happens once per request (Q84) |
| Budgets | budget id | (app, company) | app → Apps, company → Companies | One budget per app per company (17 Dec) |
| Budget months | budget month id | (budget, starts_on) | budget → Budgets | One per budget per top-up (Q27) |
| Companies | company name | none | none | Companies come from the settings file (features 1–3); is_down is kept per company (Q37) |
| Audit records | audit id | none | app → Apps, company → Companies, key → Keys (Q130) | Never edited or deleted (Q61). Who and person are usernames stored as text, not foreign keys: an unblocked person's sign-up is deleted (Q48), and the record must stay. **Changed 24 Dec:** everything is a foreign key, because nobody is deleted any more (tasks 117, 123) |
| People | username | email (unique) | none | Username and email stay unique, even for removed people (Q55), and a username never changes once signed up (Q127), so it can be the primary key. **Changed 24 Dec:** a number `id` is the primary key, like in every table (task 119) |
| Logins | login id | none | person → People | One person can be logged in on several devices at once (Q129), so person alone isn't unique; each login gets an id |

Super keys: any primary or candidate key plus more columns (e.g. request_id + status). They're not used on their own.

### 3. Functional dependencies (what decides what)
- Each primary key decides every other column in its table.
- key id → app (Q116). That's why app isn't on Requests: request_id → key → app would be a transitive dependency.
- (app, company) → monthly_amount, alert_amount on Budgets.
- model does **not** decide input_price and output_price, because prices change over time (Q17, Q20). The price on a part is what was paid then, so it belongs to the part.
- tokens and prices → real_cost on the same part. real_cost is kept anyway: it's the cost at the time and is never worked out again (Q17).
- Derived, so not stored: time taken (Q35, Q87), the request's total cost (Q69), which company it switched to (Q72), why it switched (Q78–80), the last key look (Q63), usage totals (Q88), how many requests are running (Q89).

### 4. Anomalies avoided
- **Update:** a developer's email is changed in one place (Q101). Who did what and when lives only in the audit (Q46, Q103, Q108).
- **Insert:** a developer can exist before working on an app, because the link is its own table (Q101). A company's is_down exists without any request.
- **Delete:** people and apps are never deleted, only marked (Q53–54, Q110), so old requests and audit records still show them. Audit records are never deleted (Q61, Q66).

### 5. ER diagram

```mermaid
erDiagram
    APPS ||--o{ KEYS : has
    APPS ||--o{ DEVELOPER_APP : "worked on by"
    DEVELOPERS ||--o{ DEVELOPER_APP : "works on"
    APPS ||--o{ BUDGETS : has
    COMPANIES ||--o{ BUDGETS : "budget at"
    BUDGETS ||--o{ BUDGET_MONTHS : "one per top-up"
    KEYS ||--o{ REQUESTS : sends
    BUDGET_MONTHS |o--o{ REQUESTS : "holds money for"
    REQUESTS ||--o{ PARTS : "one per try"
    COMPANIES ||--o{ PARTS : answers
    REQUESTS ||--o{ CHECKS : "one per check"
    PEOPLE ||--o{ LOGINS : "logged in as"
    APPS |o--o{ AUDIT_RECORDS : about
    COMPANIES |o--o{ AUDIT_RECORDS : about
```

Requests with a made-up key have no key, so KEYS → REQUESTS is optional on the request side.

### 6. Normalization: 3NF
- **1NF:** one value per cell. Several developers per app went to their own link table, not a list in one cell (Q4–5, Q101). Several tries per request went to Parts (Q69–71).
- **2NF:** in the tables with a two-column key (link, Checks), every other column depends on the whole key.
- **3NF:** no column depends on another non-key column, apart from the 4 deliberate copies (status, reason, carried_over, reserved), each kept on purpose (Q86, Q122, Q125). app was taken off Requests for this (Q117).
- **BCNF:** every table above is also in BCNF, because each one's only determinants are its candidate keys (apart from the deliberate copies).

### 7. Indexes
On what my answers search or join often:

| Table | Index on | Because |
|---|---|---|
| Requests | status | Search by status (feature 18); counting running requests (Q89) |
| Requests | key, sent_at | Per-minute limits (Q80) and the cap (Q89) count one app's recent requests |
| Requests | sent_at | Usage by day (Q88) |
| Parts | request | Trace and total cost read a request's parts (Q69, Q73) |
| Checks | request | Trace (Q84) |
| Keys | app | Find an app's working key |
| Budget months | (budget, starts_on), unique | The current month's budget check on every request |
| Audit records | when; app; what | Last key look (Q63), old app names (Q120), outage records (Q39–42) |
| People | username, email, both unique | Login and the "already taken" check (Q55) |
| Apps | name, unique | "Name already taken" (Q109) |

Primary keys are indexed automatically. Key search by any part of the key (Q12) can't use an index, because the keys are encrypted: every key is unlocked and compared. **Changed 24 Dec:** that's only the admins' search. An app's request finds its key by an indexed fingerprint (task 120).

### 8. Transactions and ACID
Each of these succeeds or fails as one:
- **Request starts:** check money left minus reserved, then reserve and set reserved_amount on the request (Q28–29, Q124–125). Two requests together, money for one: exactly one passes (requirement 6).
- **Request ends:** settle the real cost into spent, take its reserved_amount off reserved, write status and reason (Q86, Q125). If a new month started while it waited, what it didn't use is added to the new month's carried_over in the same transaction (22 Dec).
- **Crash recovery:** requests still "started" → failed with "gateway crashed", and their reserved money released (Q90–91).
- **Any admin change and its audit record** save together or not at all (requirement 11).
- **Removing a developer:** remove the link, cancel the key, make the new key, write the audit records (Q6, Q103).
- **Deleting an app:** mark it deleted, cancel its key, stop its top-ups (Q110, Q112).
- **Top-up:** new budget month with added and carried_over (Q22, Q122), where carried_over is the money that isn't reserved (22 Dec); alert_sent starts as no (Q99).

## Not in the database
- Feature 1, one endpoint: just one address in the code. The key on each request tells which app it is.
- Feature 2, same format for both companies: the model list (model, which company, input and output price, for the real and demo price lists) lives in the settings file, not the database. Adding a company means changing only the settings file. Parts keep their own copy of the prices, so old requests stay right when prices change. (AI suggested, I agreed.)
- Feature 3, provider keys: kept in `.env` on the gateway's server, never in the database, never shown or logged.
