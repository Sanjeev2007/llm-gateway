# Apps, developers and keys: the backend (tasks 44–52)

> **Phase 1.** Written 22 Dec 2026 by AI from my notes. Requirements, stories and "Done when" lines are copied word for word.
> If this file and the [decisions log](../../log/02-decisions-log.md) disagree, the log wins.
> **Status:** built, reviewed and joined on the branch `phase-1` (23 Dec), not on `main` yet.
> All questions for these tasks are answered (22 Dec). The picks are in section 9.
>
> **Changed 24 Dec, built 25 Dec** ([file 11](11-phase-1-feedback-tasks-114-144.md)). This file describes the app as it was before. Where it differs, these points win:
> - A developer on no app stays in the database (117)
> - The audit stores the developer's ID and shows today's name and email (123)
> - A key is saved with a fingerprint (120)
> - "Company" becomes "provider" everywhere (115, 116), and tables and columns get new names, listed in [07-schema-table-format](../07-schema-table-format.md) (118–123)
> - The backend files move into folders by type (114)

## 1. Goal

An admin can add an app with its developers, budgets and limits, give it a key, see and cancel that key, change its developers, rename it, delete it, and change its budgets. All of it works from the backend, with every change in the audit. The screens come in tasks 53–59.

## 2. Scope

| In | Not in, and where it is |
|---|---|
| Adding, renaming and deleting apps | The Apps page, the form and the app's page (tasks 53–59) |
| Creating, seeing and cancelling keys | Searching keys (task 55) |
| Developers and their link to apps | Refusing requests over a limit (tasks 74–76, Phase 2) |
| Setting monthly amounts and alert levels | Sending budget alerts (tasks 88–90, Phase 2) |
| Saving the limits and the cap | Changing limits later on the app's page (task 77, Phase 2) |

## 3. Requirements and user stories

### Requirements

| # | Feature | It must | Test |
|---|---|---|---|
| 4 | Gateway key per app | Only an admin can create or cancel a key. The key is stored locked (encrypted), not as a hash, and an admin can see it at any time (changed 19 Dec: was "shown once"; decided 18 Dec). A cancelled or wrong key is refused | Cancel a key, and the next request fails |
| 6 | Budget per app (ACID) | Give each app a separate monthly budget per company. Once one is spent, block that app from that company with a clear error, without affecting other apps. The app can choose the other company | Two requests together, money for one: exactly one passes |
| 11 | Audit (ACID) | Record who did what and when for apps, keys, budgets, people and roles. The change and its record save together or not at all. Entries can't be edited in the dashboard. Only admins can see it | Force a failure midway: neither the change nor the record is saved |

### User stories

#### US-04a: Create a key

**As an** admin, **I want** to create a gateway key for an app, **so that** I can give its developer access without giving out our real company keys.

- **Given** I'm an admin and an app has no working key, **when** I create a key, **then** the full key is shown and I can copy it.
- **Given** a key has been created, **when** I look in the database, **then** the key is stored locked (encrypted) with a secret kept in `.env`, not readable as it is, and not as a hash. *(Changed 19 Dec: was "only a hash is stored". Decided 18 Dec.)*
- **Given** an app already has a working key, **when** I try to create another, **then** I'm told to cancel the old one first (one working key per app).
- **Given** I'm a viewer, **when** I try to create a key, even by calling the backend directly, **then** I'm refused.

#### US-04b: Cancel a leaked or lost key

**As an** admin, **I want** to cancel a key straight away, **so that** a leaked key stops working before anyone can use it.

- **Given** a working key, **when** I cancel it, **then** the next request with that key is refused with "key cancelled".
- **Given** an app with a working key, **when** an admin deletes the app (US-07), **then** its key is cancelled too, and the app's next request is refused with "app deleted". *(Added 19 Dec. Key cancelled: decided 18 Dec. Reason "app deleted": decided 19 Dec.)*
- **Given** a cancelled key, **when** I open the app's keys, **then** it's still listed, marked cancelled, with who cancelled it and when.
- **Given** I cancelled an app's key, **when** I create a new one, **then** only the new key works.
- **[DBMS: delete anomaly]** **Given** a cancelled key with past requests, **when** I open those requests, **then** they still show which app and key sent them.

#### US-04d: See or find an app's key *(added 19 Dec, from the 18 Dec decisions)*

**As an** admin, **I want** to see an app's key whenever I need it, **so that** I can send it to a developer who joins the app later, without making a new key.

- **Given** an app has a working key, **when** I open the app's page, **then** the key is hidden until I click to see it. *(Decided 19 Dec.)*
- **Given** an app has a working key, **when** I click to see it, at any time after it was made, **then** I see the full key. *(Replaces "shown once", 18 Dec.)*
- **Given** I'm an admin, **when** I type any part of a key and press Enter, **then** I see the keys that contain it. Nothing shows while I'm still typing.
- **Given** I click to see a key, or it comes up in a search, **when** it's shown, **then** an audit record saves who looked and when, with the app and when that key was made, never the key itself. Each key shown in the search results counts as a look. *(Changed 22 Dec: the results show the app with a "key match" mark, not the full key. A match still counts as a look.)*
- **Given** a key has been looked at, **when** another admin opens it, **then** they see when it was last looked at and by whom (read from the audit).
- **Given** I'm a viewer, **when** I open an app's page, **then** I see only the start of its key (like `gw_8f3k…`), never the full key. *(Decided 19 Dec.)*
- **Given** I'm a viewer, **when** I try to see a full key or search keys, even by calling the backend directly, **then** I'm refused.

*Searching is task 55.*

#### US-04e: An app's developers *(added 19 Dec, from the 18 and 19 Dec decisions)*

**As an** admin, **I want** to record who develops each app, and add or remove them, **so that** I know who has the app's key, and a developer who leaves can't keep using it.

- **Given** I'm an admin adding an app, **when** I save it without at least one developer (name and email), **then** it's refused. *(Decided 18 Dec, confirmed 19 Dec.)*
- **Given** I'm an admin, **when** I add a developer to an app by typing their name and email, **then** they're listed on the app, and the audit records it with their name and email as they were at the time.
- **Given** I open an app, **when** I look at its developers, **then** I see only the ones working on it now. When each was added or removed is read from the audit.
- **[DBMS: candidate/alternate key]** **Given** the email I type already belongs to a developer (for example on another app), **when** I save, **then** that same developer is linked to this app, not saved a second time. Two developers can never have the same email. *(Decided 19 Dec.)*
- **Given** the email I type belongs to a developer saved under a different name, **when** I save, **then** their name changes to the one I typed, and the audit records it. *(Decided 19 Dec.)*
- **Given** a developer joins an app that already has a working key, **when** they need the key, **then** I can click to see it (US-04d) and send it to them myself.
- **[DBMS: update anomaly]** **Given** a developer works on several apps, **when** I change their email, **then** it's changed in one place and every app shows the new email.
- **Given** a developer leaves or I remove them from an app, **when** it saves, **then** that app's key is cancelled, a new key is made straight away, and the audit records the removal.
- **Given** a new key was made after a developer left, **when** I send it to the app's remaining developers, **then** the app works again only once they put the new key in. Until then its requests are refused (US-04b). The gateway doesn't send the key itself.
- **Given** I remove an app's only developer, **when** it saves, **then** the old key is still cancelled and a new one made. The app and its new key stay unused until an admin adds a new developer and sends them the key, or the app is deleted. *(Changed 19 Dec: a new developer can be added later.)*
- **Given** a developer is now on no apps, **when** they're removed from their last app, **then** they're dropped from the developer list, and the audit still has their name and email. *(Changed 24 Dec: they stay in the database, from task 117.)*
- **Given** I'm a viewer, **when** I try to add, remove or change a developer, even by calling the backend directly, **then** I'm refused.

*"When I change their email" isn't in v4. It's built in tasks 49 and 57 (22 Dec).*

#### US-07: Deleting an app *(added 19 Dec, from the 18 Dec decisions)*

- **Given** I'm an admin, **when** I delete an app, **then** it isn't removed: it's kept and marked deleted, and the audit records it.
- **[DBMS: delete anomaly]** **Given** a deleted app with past requests, **when** I open those requests, **then** they still show the app's name and that it was deleted.
- **Given** I delete an app, **when** the delete saves, **then** its key is cancelled (US-04b) and its budgets stop topping up (US-06a).
- **[DBMS: candidate/alternate key]** **Given** an app was deleted, **when** someone adds a new app with its name, or with any old name it had before a rename, **then** it's refused with "app name already taken". An app's names stay taken for good.
- **Given** an app has been deleted, **when** anyone looks for a way to bring it back, **then** there is none: deleting is final. *(Decided 19 Dec.)*
- **Given** I delete an app, **when** the delete saves, **then** its developers are taken off it. A developer who is now on no apps is dropped from the developer list, and the audit still has their name and email (US-04e). *(Decided 19 Dec.)*
- **Given** I delete an app, **when** its developers are taken off it, **then** no new key is made: only the old key is cancelled. This is not like removing a developer (US-04e). *(Added 19 Dec, from the 18 Dec answer "Deleted app's key and budget: key cancelled, top-up stops", the 18 Dec answer that the new key "stays there until the app is removed", and the 19 Dec decision that a deleted app's page shows "its cancelled key".)*
- **Given** an app has been deleted, **when** I open the Apps page, **then** it's still listed, marked deleted. *(Decided 19 Dec.)*
- **Given** an app has been deleted, **when** I open the Usage page (US-17), **then** its past spending still counts in the totals. *(Decided 19 Dec.)*
- **Given** an app has been deleted, **when** I open the live map (US-21), **then** it isn't shown. *(Decided 19 Dec.)*
- **Given** I'm a viewer, **when** I try to delete an app, even by calling the backend directly, **then** I'm refused.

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

*Here: the first line, changing the amount, and a deleted app's top-ups. How top-ups work: tasks 22–24. The 3-month alert: tasks 88–90.*

- **US-07** **[DBMS: update anomaly]** **Given** an admin renames an app, **when** I open its old requests, the usage page and the audit, **then** they all show the new name, because the name is stored in one place. Only the old request IDs keep the old name, since an ID never changes. *(Changed 19 Dec: renaming was confirmed on 18 Dec, so the "?" is gone.)*
- **US-10** **Given** I'm a viewer, **when** I send "create key" or any other change straight to the backend, **then** I'm refused. The backend checks, not just the screen.
- **US-11** **Given** an admin changes an app, key, budget, per-minute limit, cap, alert level, person, role, the blocked list, the outage switch or the fake provider's mode, **when** the change saves, **then** an audit record with who, what and when saves with it. *(Changed 19 Dec: fake provider's mode added, from the 19 Dec decision "the change goes in the audit".)*
- **US-11** **Given** an admin changes a value, **when** the audit record saves, **then** it shows the old and the new value, and which app and company, like "App 1's OpenAI budget changed from $50 to $20". *(Added 19 Dec, from the 18 Dec decision "An audit record of a change shows the old and new value and which app and company".)*
- **US-15** **Given** I'm an admin, **when** I create an app, **then** its limits start at 60 requests and 60,000 tokens a minute, and I can change both for that app on the Apps page. The change works from the next request and goes in the audit.
- **US-19** **Given** I'm an admin, **when** I create an app, **then** its cap starts at 5, and I can change it for that app on the Apps page. The change works from the next request and goes in the audit.
- **US-20** **Given** I'm an admin, **when** I set an app's alert level for a company, as a dollar amount, **then** it's saved and goes in the audit. *(Dollar amount: decided 18 Dec.)*
- **US-20** **Given** I'm a viewer, **when** I try to change an alert level, **then** I'm refused.

## 4. How it works

Every action here: check the admin, change, write the audit record, all saved together or not at all.

### An app's life

```mermaid
flowchart LR
    N[Add app<br/>no key yet] -->|Create key| K[Working key]
    K -->|Cancel key| C[No working key]
    C -->|Create key| K
    K -->|Remove a developer| K2[Old key cancelled,<br/>new key made at once]
    K --> D[Delete app<br/>key cancelled, final]
    N --> D
    C --> D
```

### Add an app (task 44)

In one database step:

1. Check the name isn't taken. It's compared by letters and numbers only (no capitals, spaces, hyphens or other symbols), against apps, deleted apps, and old names in the audit's rename records. "invalid" is refused too, and so is a name with no letter or number, like "!!!".
2. Save the app with its limits.
3. Link at least one developer.
4. Save one budget per company (OpenAI, Anthropic, Northwind AI), each with a first month starting today. Every company needs an amount. $0 means the app can't use it.
5. Write the audit records.

The app has no key yet.

### Keys (tasks 46–48)

| Action | What happens |
|---|---|
| Create | Only if there's no working key. The full key is sent back so it can be copied |
| See | The key is unlocked and shown. Each look is an audit record, saved before the key is sent |
| Cancel | The next request with it gets "key cancelled". Nothing new is made |

"Last looked at, by whom" is read from the audit. So is who cancelled a key and when.

### Developers (tasks 49 and 50)

**Add:** match by email. Capitals don't count.

| Typed email | What happens |
|---|---|
| New | A new developer is saved and linked |
| Known, same name | The existing developer is linked |
| Known, other name | Linked, and the name changes to the typed one, in the audit |
| Already on this app | Refused: they're already on it |

**Remove**, in one step: unlink, cancel the app's key, make a new key, write the audit records. A developer left on no apps is dropped from the list. If the app had no working key, no new one is made. **From task 117** they aren't dropped.

**Change an email:** once, and every app shows it. An email another developer has is refused. The audit keeps the old and the new one.

### Delete an app (task 51)

In one step: mark it deleted, cancel its key (no new one), stop its top-ups, take its developers off, write the audit record. There's no way back. Its next request gets "app deleted", not "key cancelled": the app is checked first.

### Change a budget (task 52)

Raised: this month's added money goes up to the new amount at once, if it's below it, so what's left goes up by the difference. Raising it twice, or lowering it and raising it again, never adds more than that (23 Dec). One exception: a budget with nothing left that's set to $0 counts as none, so its next amount starts a new budget with the full amount. Lowered: the new amount is used from the next top-up, and what's left now and what this month shows as added don't change (18 Dec). The alert level counts at once.

## 5. Data

### `apps`

| Column | What it holds |
|---|---|
| `id` | Primary key |
| `name` | Unique, also for deleted apps, without counting capitals, spaces, hyphens or other symbols |
| `deleted` | Yes or no |
| `requests_per_minute` | Starts at 60. Used from task 74 |
| `tokens_per_minute` | Starts at 60,000. Used from task 75 |
| `max_running` | Starts at 5. Used from task 76 |

### `developers`

| Column | What it holds |
|---|---|
| `id` | Primary key |
| `name` | Their name |
| `email` | Unique. Capitals don't count |

### `developer_app`

| Column | What it holds |
|---|---|
| `developer_id`, `app_id` | Together the primary key. Only who works on it now |

### Used, already there

| Table | Columns |
|---|---|
| `keys` | `id`, `key` (encrypted), `app_id`, `cancelled`. One working key per app |
| `budgets` | `id`, `app_id`, `company`, `monthly_amount`, `alert_amount`. One per app per company |
| `budget_months` | `budget_id`, `starts_on`, `added`, `carried_over`, `spent`, `reserved`, `alert_sent` |
| `audit_records` | `who`, `what`, `app_id`, `company`, `key_id`, `developer_name`, `developer_email`, `from`, `to`, `when` |

### What goes in the audit

| Action | Record |
|---|---|
| Add an app | The app, and one for each developer |
| Rename | from the old name, to the new name. This is where old names are kept |
| Create, cancel or look at a key | The key's id, never the key |
| Add or remove a developer | Their name and email as they were |
| A developer's name or email changes | from → to |
| Remove a developer | Also the old key cancelled and the new one created |
| Delete an app | The app, and its key cancelled |
| Budget or alert level | One per value changed: app, company, from, to |

## 6. API

Exact addresses are chosen when building. All need an admin; a viewer gets 403.

| Action | In | Out | Errors |
|---|---|---|---|
| Add an app | name; developers (name, email); per company: monthly amount, alert level; requests a minute, tokens a minute, at once | The app | 400 no name, a name with no letter or number, no developer, a missing amount, or an amount below $0; 409 "app name already taken" |
| Rename | new name | The app | 400 no letter or number in the name; 409 "app name already taken" |
| Create a key | | The full key | 409 "cancel the old key first" |
| See the key | | The full key | 404 no working key |
| Cancel the key | | Done | 404 no working key |
| Add a developer | name, email | The app's developers | 409 already on this app |
| Remove a developer | developer | The app's developers, and that a new key was made | 404 |
| Change a developer's email | new email | The developer | 409 another developer has it |
| Delete | | Done | 409 already deleted |
| Set budgets | per company: monthly amount, alert level | The budgets | 400 below $0 |

Anyone logged in can read an app: name, status, developers, budgets, limits, the start of its key like `gw_8f3k…`, cancelled keys with who and when. Admins also get "last looked at".

Any change to a deleted app: 409.

For apps sending requests, one new error: **app deleted**, 401, saved as refused.

## 7. UI

Doesn't apply here. These actions get their buttons in tasks 53–59. In these tasks I call the backend directly.

## 8. Failures and edge cases

| What happens | Result |
|---|---|
| Something fails while adding an app | Nothing is saved: no half app without a budget |
| Two admins add the same name at once | One gets it |
| Two admins create a key at once | One gets a key, the other is told to cancel the old one first |
| "Survey chat" exists, someone adds "survey-chat" | "app name already taken" |
| An app was called "Pilot" and was renamed. Someone adds "Pilot" | "app name already taken" |
| The app itself goes back to its own old name | Allowed |
| The only developer is removed | The new key is still made. It waits until someone adds a developer |
| A company's monthly amount is $0 | The app can't use that company once nothing is left there: "no budget for …", 402 |
| A developer is on two apps and is removed from one | They stay on the other. Only this app's key changes |
| A request is running while its app is deleted | It finishes and is charged. The next one is refused |

## 9. Decisions that apply

A blank "Why" means none was recorded.

| Date | Decision | Why |
|---|---|---|
| 17 Dec | Only the admin creates an app's gateway key and sends it to the developer. Two roles stay | Keeps roles, control and access intact |
| 17 Dec | A leaked or lost key is cancelled first, then an admin creates a new one | |
| 18 Dec | One working gateway key per app. The Keys table still keeps cancelled ones | Simpler, and a leaked key is cancelled first anyway |
| 18 Dec | Admin sets each app's requests per minute, starting at 60 | |
| 18 Dec | Admin sets each app's cap on requests at once, starting at 5 | |
| 18 Dec | Admin sets each app's tokens per minute, starting at 60,000 | |
| 18 Dec | An admin can rename and delete apps | |
| 18 Dec | When the admin adds an app to the gateway, they also record who its developer is (confirmed 19 Dec: at least one developer is needed) | To track who has the app's key |
| 18 Dec | An app can have more than one developer. Developers can be added to and removed from an app | Developers leave, and teams share apps |
| 18 Dec | When a developer leaves or is removed from an app, the app's key is cancelled and a new one is made straight away | The person who left still has the old key |
| 18 Dec | After that key change, the admin sends the new key to the app's remaining developers. The app doesn't work until they put it in | Same as the 17 Dec rule: only the admin hands out keys |
| 18 Dec | If the only developer is removed, the old key is still cancelled and a new one made. The app and its new key stay, unused, until the app is deleted (replaced 19 Dec: a new developer can be added later) | |
| 18 Dec | Gateway keys are stored locked (encrypted) with a secret kept in `.env`, not as a hash. The admin can see an app's key any time. Replaces "store only a hash" (17 Dec) and "keys stay scrambled" (earlier today) | Shown once caused problems: a developer added later had no way to get the key |
| 18 Dec | Other admins can see when a key was last looked at, and by whom | |
| 18 Dec | Changing an app's monthly amount mid-month doesn't touch what's left now; the new amount is added from the next top-up (e.g. $35 left + new $20 = $55 in April) | |
| 18 Dec | Each past month keeps what was added that month, even after the monthly amount changes (March still shows $50) | |
| 18 Dec | Who did something and when (approved a person, created or cancelled a key) is kept only in the audit and read from there, not also on the person or key | Each fact in one place |
| 18 Dec | The key itself says whether it's cancelled, so the gateway can check it on every request without searching the audit | Checks must take under 100 ms |
| 18 Dec | An audit record of a change shows the old and new value and which app and company ("App 1's OpenAI budget changed from $50 to $20") | Readable later without guessing |
| 18 Dec | Key looks go only in the audit. The separate key looks list is dropped; the last look is read from the audit | Each look stored in one place, and the audit shows everything |
| 18 Dec | A key-look audit record shows the app and when that key was made, not the key itself | The key stays encrypted and in one place, and isn't shown to whoever reads the audit |
| 18 Dec | An admin sets each app's request and token limits per minute; a change applies straight away | |
| 18 Dec | An admin sets each app's cap on requests running at once; how many are running is counted from requests with status "started" | |
| 18 Dec | Budget alert level is a dollar amount, set by an admin per app per company. It goes off when the money left (carry-over included) is that amount or less | |
| 18 Dec | For each developer the gateway keeps a name and email | Admin can see who they are and contact them |
| 18 Dec | A developer on several apps is stored once, so a change of email is made in one place | Each fact in one place |
| 18 Dec | When a developer was added to or removed from an app is kept only in the audit; the app lists only current developers | Each fact in one place |
| 18 Dec | Audit records about a developer keep their name and email as they were at the time (a snapshot, like prices on a part) (replaced 24 Dec: the developer's ID, today's name is shown, task 123) | The audit can't be edited, so it shows what was true then |
| 18 Dec | A developer on no apps is removed from the developer list; the audit keeps their name and email (replaced 24 Dec: the row stays, task 117) | |
| 18 Dec | An app has a name. Who added it, and when, is only in the audit | Each fact in one place |
| 18 Dec | App names are unique, even after the app is deleted; adding an app with a taken name is refused | |
| 18 Dec | A deleted app is kept and marked deleted, so its old requests still show its name and that it was deleted | Old requests stay readable |
| 18 Dec | Deleting an app cancels its key and stops its budgets topping up | |
| 18 Dec | Apps can be renamed; old request IDs keep the old name (a snapshot) | IDs never change |
| 18 Dec | An app's old names stay taken after a rename | No two apps' request IDs start the same |
| 18 Dec | An app's old names are read from the audit's rename records when checking if a name is taken | Each fact in one place |
| 19 Dec | Audit records about a key store the key's id (a foreign key), never the key itself | Links each key-created, cancelled and looked-at record to the exact key |
| 19 Dec | key_made_at dropped from audit records; when a key was made is read from its "key created" record | Each fact in one place |
| 19 Dec | On an app's page the key is hidden until an admin clicks to see it. Each click is a look in the audit | |
| 19 Dec | A viewer sees only the start of an app's key (like `gw_8f3k…`), never the full key | |
| 19 Dec | A deleted app's requests are refused with the reason "app deleted" | |
| 19 Dec | Deleting an app is final; it can't be brought back | |
| 19 Dec | Deleting an app takes its developers off it. A developer left on no apps is dropped from the developer list (the audit keeps them) (replaced 24 Dec: a developer left on no app stays, task 117) | |
| 19 Dec | Adding an app still needs at least one developer (18 Dec decision kept) | |
| 19 Dec | A developer's email is unique: a second developer with a taken email is refused | |
| 19 Dec | To add a developer, the admin types a name and email. If the email belongs to an existing developer, it's linked to that developer, not stored again | |
| 19 Dec | If the typed email belongs to a developer saved with a different name, their name changes to the typed one, and the audit records it | |
| 19 Dec | After an app's only developer is removed, an admin can add a new developer later and send them the app's new key. Replaces "stay unused until the app is deleted" (18 Dec) | |
| 19 Dec | A new app is saved with no key; the admin clicks "Create key" on its page | |
| 19 Dec | The New app form has everything: name, at least one developer, each company's monthly amount and alert level, and the limits and cap (filled in at 60, 60,000 and 5) | |
| 20 Dec | The fake provider has a pretend price in the price lists, and each app gets a Northwind AI budget, so every budget rule can be tested for free. No real money is spent. Replaces "a request to the fake provider costs nothing" (US-08a) | |
| 20 Dec | Cancelling a key stays two steps: Cancel key only cancels, then an admin clicks Create key (17 Dec pick kept). v4's "Cancel key and make a new one" button was never my pick | |
| 20 Dec | The New app form has everything (19 Dec pick kept): name, developers, each company's monthly amount and alert level, limits and cap. v4's box with only name and developer was never my pick | |
| 20 Dec | A new budget tops up on the same day each month, counted from the day it was set (set 15 Dec, next 15 Jan). One rule for every budget, the same as a restarted top-up | |
| 21 Dec | Apps' `requests_per_minute` waits for Limits (stage I), not built in batch 3 | |
| 21 Dec | The database itself enforces one working key per app (cancelled keys don't count) | |
| 22 Dec | Two app names are the same if they differ only in capitals, spaces or hyphens: "Survey chat" and "survey-chat" can't both exist. Closes clash 11 in `notes/work/tasks.md` for names; the request ID form is still open | |
| 22 Dec | Symbols don't count in app names either: only letters and numbers are compared, so "Survey chat!" is refused when "Survey chat" exists. In the request ID, everything that isn't a letter or a number becomes a hyphen. Closes the rest of clash 11 in `notes/work/tasks.md` | |
| 22 Dec | An app name needs at least one letter or number, also when renaming. A name like "!!!" is refused | |
| 22 Dec | Apps' `tokens_per_minute` and `max_running` wait for the Limits stage too, like `requests_per_minute` | |
| 22 Dec | A gateway key is `gw_` + 43 random characters | |
| 22 Dec | Apps' `requests_per_minute`, `tokens_per_minute` and `max_running` are saved when an app is added (task 44), and start refusing requests in tasks 74–76. Replaces "wait for the Limits stage" (21 and 22 Dec), which clashed with the New app form having everything (19 and 20 Dec) | |
| 22 Dec | Changing a developer's email gets built: a backend action in task 49, and a Save on each developer's row in task 57. Accepts clash 9 in `notes/work/tasks.md` | |
| 22 Dec | The New app form has a budget for all three companies: OpenAI, Anthropic and Northwind AI (marked fake) | |
| 22 Dec | Every company on the New app form needs a monthly amount. $0 means the app can't use that company | |
| 22 Dec | An app whose monthly amount at a company is $0, with nothing left there, gets "no budget for Anthropic", the same as having no budget at all | |
| 22 Dec | Removing a developer makes no new key if the app has no working key at that moment | |
| 22 Dec | "App deleted" gets error code 401 | |
| 22 Dec | An app may take back its own old name. Other apps still can't use it | |
| 22 Dec | Capitals don't count in a developer's email either, like for people's emails | |

Where two rows differ, the later one is used: the limits "wait for the Limits stage" (21 and 22 Dec) became "saved with the app, used from tasks 74–76" (22 Dec).

## 10. Tasks

#### 44. Add an app

- **Build:** the Developers table and the link between developers and apps. An admin adds an app with everything in one go: a name, at least one developer (name and email), each company's monthly amount and alert level, and the limits and cap (60 requests a minute, 60,000 tokens a minute and 5 at once unless changed). The app starts with no key. All of it saves together or not at all.
- **Done when:** an app with no developer is refused. A taken name, "invalid", or a name another app used before → "app name already taken". A saved app has its developers, its budgets with a first month each, and its limits. The audit records the new app and its developer.
- **From:** US-04e, US-06a, US-07, US-15, US-19, 19 Dec (the form has everything, confirmed 20 Dec), schema (Apps, Developers)
- **Note:** the limits are saved here and start refusing requests in tasks 74–76 (22 Dec).

#### 45. Rename an app

- **Build:** an admin renames an app. Its old names stay taken (read from the audit). Old request IDs don't change.
- **Done when:** after a rename, old requests show the new app name but keep their old IDs. A new app can't take the old name.
- **From:** US-07 [DBMS update anomaly], 18 Dec

#### 46. Create a key

- **Build:** an admin creates an app's key. One working key per app. The full key is returned so it can be copied.
- **Done when:** an app with no working key → I get a full key and a request with it works. An app that already has one → refused. A viewer calling it directly → refused. The audit records it by key id, never the key itself.
- **From:** US-04a, 19 Dec (audit stores the key id)

#### 47. See a key

- **Build:** an admin can ask for the full key at any time. Each look is an audit record. The app's data also gives when the key was last looked at and by whom. A viewer only ever gets the start of the key.
- **Done when:** I look twice → two audit records, and "last looked at" shows my name and the time. As a viewer I get only `gw_8f3k…`, and calling the full-key address directly is refused.
- **From:** US-04d

#### 48. Cancel a key

- **Build:** an admin cancels an app's key. Nothing new is made: the app has no working key until an admin creates one (task 46). Cancelled keys stay listed with who cancelled them and when.
- **Done when:** the next request with the old key → "key cancelled". After I create a new key, only the new one works. The cancelled key is still listed. Old requests still show the app and the key that sent them.
- **From:** US-04b [DBMS delete anomaly], 17 Dec (cancel first, then create; confirmed 20 Dec)
- **Note:** cancel and create are two steps (20 Dec).

#### 49. Add a developer to an app

- **Build:** an admin types a name and email. If the email is already a developer's, that same developer is linked, and their name changes to the typed one. An admin can also change a developer's email: once, and every app shows it (22 Dec).
- **Done when:** a new developer is listed on the app, and the audit keeps their name and email as typed. Adding the same email to a second app creates no second developer. A different name with a known email → the name changes, and the audit records it. I change a developer's email → every app they're on shows the new one, and an email that's taken is refused.
- **From:** US-04e [DBMS candidate key]

#### 50. Remove a developer from an app

- **Build:** removing a developer cancels the app's key and makes a new one, in one database step. A developer left on no apps is dropped from the developer list. If the app has no working key, no new one is made (22 Dec).
- **Done when:** after removing one, the old key is refused, a new key exists and the audit shows the removal with their name and email. Removing the only developer still makes the new key, and I can add a new developer later. A developer on no apps is gone from the list but still in the audit.
- **From:** US-04e, schema (transactions)

#### 51. Delete an app

- **Build:** deleting marks the app deleted, cancels its key (no new one), stops its top-ups and takes its developers off, in one database step. It can't be undone.
- **Done when:** the app's next request → "app deleted". Its old requests still show its name, marked deleted. No top-up is added at its next date. Its name can't be reused. A viewer calling it directly is refused.
- **From:** US-07 (deleting an app), US-04b, US-06a

#### 52. Set budgets and alert levels

- **Build:** an admin changes each company's monthly amount and alert level for an existing app, as dollar amounts. Changing the monthly amount doesn't touch what's left now.
- **Done when:** OpenAI $50 and Anthropic $20 are saved separately and in the audit, with old and new values. With $35 left, I change $50 to $20 → still $35 left now, $20 is added at the next top-up, and the current month still shows $50 added.
- **From:** US-06a, US-20, 18 Dec

## 11. Testing

### Automated

| Task | Tests |
|---|---|
| 44 | No developer; a missing amount; a name like "!!!"; taken, deleted, old and "invalid" names; all parts saved; a forced error saves nothing |
| 45 | Old requests show the new name and keep their IDs. The old name stays taken for other apps, but the app itself can go back to it |
| 46 | The new key works. A second is refused. The audit has the key's id only |
| 47 | Two looks, two records. A viewer gets only the start |
| 48 | The old key is refused, a new one works, old requests still show their key |
| 49 | Same email on two apps: one developer. A new name replaces the old one, in the audit. A changed email shows on every app; one that's taken is refused |
| 50 | Old key refused, new key exists. No working key: none is made. The only developer. Dropped from the list, still in the audit |
| 51 | "app deleted". No key, no top-up, no developers. The name stays taken |
| 52 | Separate amounts, old and new values in the audit. $35 left stays $35, then $55 |
| All | A viewer calling each action is refused |

### By hand

| Task | Do | See |
|---|---|---|
| 44 | Add an app with no developer, then properly, then the same name again | Refused, saved, refused |
| 45 | Rename it, then look at an old request | New name, old ID |
| 46, 47 | Create a key and send a request. Look at it twice | A reply. Two records in the audit |
| 48 | Cancel it, send again, create a new one | "key cancelled", then a reply |
| 49, 50 | Add a second developer, change their email, then remove them | The new email shows. The old key stops, a new one exists |
| 51 | Delete the app and send again | "app deleted" |
| 52 | Change $50 to $20 | Left is the same, "added" is the same |

## 12. What I have to do

**Decisions:** none left for these tasks. My picks from 22 Dec are used here.

**Keys and credits:** none.

**Checks:** the "By hand" table.

**Be ready to explain in review:**

- Why removing a developer changes the key: the person who left still has the old one.
- Why every look at a key is recorded: a leak on a past day can be traced.
- Why an old name stays taken: no two apps' request IDs start the same.
- Why developers are linked through their own table: one developer on many apps, one app with many developers, and an email changed in one place.
- Why an app is marked deleted and not removed: old requests still show its name.
- Update, insert and delete anomalies, with an example of each from here.
