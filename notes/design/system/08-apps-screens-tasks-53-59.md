# Apps screens (tasks 53–59)

> **Phase 1.** Written 22 Dec 2026 by AI from my notes. Requirements, stories and "Done when" lines are copied word for word.
> If this file and the [decisions log](../../log/02-decisions-log.md) disagree, the log wins.
> **Status:** built, reviewed and joined on the branch `phase-1` (23 Dec), not on `main` yet. The look is the locked prototype, v5.
> All questions for these tasks are answered (22 Dec). The picks are in section 9.
>
> **Changed 24 Dec, built 25 Dec** ([file 11](11-phase-1-feedback-tasks-114-144.md)). This file describes the app as it was before. Where it differs, these points win:
> - The Apps page also searches by developer and shows 50 at a time (138). The search runs on the gateway, not in the browser
> - Forms show what's invalid about a second after typing stops (129)
> - The look is v6 now, not v5 (125–128)
> - "Company" becomes "provider" everywhere (115, 116), and tables and columns get new names, listed in [07-schema-table-format](../07-schema-table-format.md) (118–123)

## 1. Goal

An admin does everything about an app on the dashboard: find it, add it, manage its key, developers and budgets, and delete it. A viewer sees the same pages with no buttons and only the start of the key.

## 2. Scope

| In | Not in, and where it is |
|---|---|
| Apps page with search, also by key | The backend actions behind the buttons (tasks 44–52) |
| New app form | The Limits section on the app's page (task 77, Phase 2) |
| App page: Details, Key, Developers, Budgets | The alert warnings (task 89, Phase 2) |
| Deleted app page | |

## 3. Requirements and user stories

### Requirements

| # | Feature | It must | Test |
|---|---|---|---|
| 4 | Gateway key per app | Only an admin can create or cancel a key. The key is stored locked (encrypted), not as a hash, and an admin can see it at any time (changed 19 Dec: was "shown once"; decided 18 Dec). A cancelled or wrong key is refused | Cancel a key, and the next request fails |
| 6 | Budget per app (ACID) | Give each app a separate monthly budget per company. Once one is spent, block that app from that company with a clear error, without affecting other apps. The app can choose the other company | Two requests together, money for one: exactly one passes |
| 10 | Roles | Admin does everything. Viewer only looks. The backend checks it, not just the screen. A removed person loses access straight away. The last admin can't step down or be removed | A viewer sends "create key" directly and gets refused. The only admin tries to become a viewer and gets refused |

How well it should work:

- Pop-up messages (toasts) go away by themselves, fading or sliding out. They never pile up on screen (20 Dec)
- **Safe:** passwords and keys are never stored or shown in plain form where they don't need to be

### User stories

#### US-04d: See or find an app's key *(added 19 Dec, from the 18 Dec decisions)*

**As an** admin, **I want** to see an app's key whenever I need it, **so that** I can send it to a developer who joins the app later, without making a new key.

- **Given** an app has a working key, **when** I open the app's page, **then** the key is hidden until I click to see it. *(Decided 19 Dec.)*
- **Given** an app has a working key, **when** I click to see it, at any time after it was made, **then** I see the full key. *(Replaces "shown once", 18 Dec.)*
- **Given** I'm an admin, **when** I type any part of a key and press Enter, **then** I see the keys that contain it. Nothing shows while I'm still typing.
- **Given** I click to see a key, or it comes up in a search, **when** it's shown, **then** an audit record saves who looked and when, with the app and when that key was made, never the key itself. Each key shown in the search results counts as a look. *(Changed 22 Dec: the results show the app with a "key match" mark, not the full key. A match still counts as a look.)*
- **Given** a key has been looked at, **when** another admin opens it, **then** they see when it was last looked at and by whom (read from the audit).
- **Given** I'm a viewer, **when** I open an app's page, **then** I see only the start of its key (like `gw_8f3k…`), never the full key. *(Decided 19 Dec.)*
- **Given** I'm a viewer, **when** I try to see a full key or search keys, even by calling the backend directly, **then** I'm refused.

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

- **US-04e** **Given** I'm an admin adding an app, **when** I save it without at least one developer (name and email), **then** it's refused. *(Decided 18 Dec, confirmed 19 Dec.)*
- **US-04e** **Given** I'm an admin, **when** I add a developer to an app by typing their name and email, **then** they're listed on the app, and the audit records it with their name and email as they were at the time.
- **US-04e** **Given** I open an app, **when** I look at its developers, **then** I see only the ones working on it now. When each was added or removed is read from the audit.
- **US-04e** **Given** I'm a viewer, **when** I try to add, remove or change a developer, even by calling the backend directly, **then** I'm refused.
- **US-05** **Given** the demo price list is in use, **when** anyone opens the dashboard, **then** it says "Demo prices".
- **US-06a** **Given** a month has ended, **when** I open the app's budget, **then** I still see that month's spending and what was added that month.
- **US-06a** **Given** I open an app's budget, **when** requests are still waiting for a reply, **then** I see the money left and, separately, the money reserved by those requests.
- **US-07** **Given** an app has been deleted, **when** I open the Apps page, **then** it's still listed, marked deleted. *(Decided 19 Dec.)*
- **US-07** **Given** an app has been deleted, **when** anyone looks for a way to bring it back, **then** there is none: deleting is final. *(Decided 19 Dec.)*
- **US-07** **[DBMS: delete anomaly]** **Given** a deleted app with past requests, **when** I open those requests, **then** they still show the app's name and that it was deleted.
- **US-10** **Given** I'm a viewer, **when** I send "create key" or any other change straight to the backend, **then** I'm refused. The backend checks, not just the screen.

## 4. How it works

```mermaid
flowchart LR
    L[Apps page] -->|New app| F[New app form]
    F -->|Save app| P[App page]
    L -->|click an app| P
    L -->|click a deleted app| D[Deleted app page]
    P -->|Delete app, Confirm| D
```

- Each page asks the backend for its data. The backend leaves out what a viewer may not see, so a viewer's page never receives a full key.
- After a change, the page shows the new state and a pop-up message.

### Searching

1. While typing, app names filter at once. Nothing about keys shows.
2. **Enter** (admins only): the backend unlocks every key and compares. At least 3 characters after `gw_`, because every key starts with `gw_` and one letter would match nearly all of them.
3. The matching app shows with a "key match" mark, not the full key: that's one click further, on its page. Each match counts as a look and goes in the audit.
4. Cancelled keys are found too, marked cancelled.

### Showing and copying a key

- **Show** asks the backend for the key. That's a look.
- **Copy** also gives the full key, so it's a look too, even while the key is hidden.
- Leaving the page hides the key again.

## 5. Data

No new tables. What each screen reads:

| Shown | From |
|---|---|
| Name, deleted | `apps` |
| Start of the key, cancelled keys | `keys`. The start is unlocked by the backend |
| Who cancelled a key and when, last looked at | `audit_records` |
| Developers | `developers` through `developer_app` |
| Monthly amount, alert level | `budgets` |
| Money left, reserved, past months | `budget_months`. Left and reserved include money still held in the old month for a request that was waiting at the top-up |
| Requests in 7 days, last used | `requests`, through the app's keys |
| Spent this month | `budget_months`: `spent` of each company's current month, added up, Northwind AI included |

## 6. API

The changing actions are the ones from tasks 44–52: add, rename, delete an app; create, see, cancel a key; add and remove a developer, change their email; set budgets. Reading, for these screens:

| Action | Who | In | Out | Errors |
|---|---|---|---|---|
| List apps | All | | Each row of the Apps page | 401 |
| Open an app | All | app | Everything on its page. The full key is never included | 401, 404 |
| Search keys | Admin | part of a key | Matching apps, and if the key is cancelled | 400 too short; 403 for a viewer |

## 7. UI

### Apps page

Title **Apps**: "Apps that call the AI through the gateway. Each has one gateway key."

| Part | Admin | Viewer |
|---|---|---|
| **New app** button | Yes | Not shown |
| Search box | "Search apps by name, or any part of a key" | "Search apps by name" |
| List | Same | Same |

| Column | Shows |
|---|---|
| App | The name, with the start of the key under it, like `gw_8f3k…`; "no key"; or "cancelled" |
| Status | active, unused 3 months, or deleted. "unused 3 months" only if no request passed a budget check at any company (22 Dec) |
| Developers | How many |
| Requests (7 d) | A count |
| Spent this month | Dollars |
| Last used | Like "2 min ago" or "never" |

The last four columns are v5 extras: in v5, but in no story. First to cut if time runs short. "Demo prices" shows next to the spending when that list is in use.

### New app form

A box over the page. Title **New app**: "Register an app that already exists. You'll create its key on the app's page."

| Field | Starts as | Help |
|---|---|---|
| Name | Empty | "Must be unique. Old names of renamed apps stay taken." |
| Developer name, Developer email | Empty | **+ Add another developer** adds a row |
| OpenAI: monthly amount, alert level | Empty | Dollars |
| Anthropic: monthly amount, alert level | Empty | Dollars |
| Northwind AI (fake): monthly amount, alert level | Empty | Dollars, pretend money. Each company needs a monthly amount: $0 means the app can't use it |
| Requests per minute | 60 | |
| Tokens per minute | 60,000 | |
| Most running at once | 5 | |

Buttons: **Cancel** and **Save app**. Messages show next to the field: "app name already taken", "at least one developer is needed", or a missing amount. What was typed stays. After saving: "App saved. Next: create its key.", and the app's page opens.

### App page

Title: the app's name, and "Last used …".

**Details**

| Part | Behaviour |
|---|---|
| App name, **Save** | "Renaming keeps old request IDs as they were." |
| **Delete app** | Asks first |

**Gateway key**

| State | Shows |
|---|---|
| No key yet | "No key yet. The app can't call the gateway until you create one." **Create key** |
| Just created | The full key once, with **Copy**: "Copy it and give it to the developers. Later it stays hidden until you click Show, and each look goes in the audit." |
| Working | Hidden key, **Show**, **Copy**, "last looked at by …, when", **Cancel key** |
| Cancelled keys | A list: the start, cancelled by, when |

v4's button says "Cancel key and make a new one". That was never my pick: it's **Cancel key** and nothing else.

**Developers:** Name, Email and **Remove** on each row. Below: Name, Email, **Add developer**. Each row's email can be changed with **Save** (22 Dec, not in v4), and every app that developer is on shows the new one.

**Budgets**, one block per company, with "Demo prices" when in use:

| Part | Shows |
|---|---|
| Monthly amount | A box |
| Alert when left drops to | A box |
| Bar | How much is left, and how much is reserved |
| Line | "$22.15 left · $1.10 reserved by requests still waiting · unspent money carries into next month" |
| Months | Each past month: added and spent |

One **Save** for all blocks.

A viewer sees all sections with values only: no boxes, no buttons, and only the start of the key.

### "Are you sure?" boxes

| Button | Says |
|---|---|
| Delete app | It can't be undone. Its key is cancelled, its top-ups stop, and its developers are taken off |
| Cancel key | The app stops working at once, until a new key is created |
| Remove (developer) | The app's key is cancelled and a new one is made. You need to send it to the others |

### Deleted app page

The name marked **deleted**, its cancelled key ("Key cancelled when the app was deleted."), its past months, "No developers." No buttons for anyone, and no way back.

### States

| State | Apps page | App page |
|---|---|---|
| Empty | **No apps yet**, "Add an app to give it a key, limits and a budget.", **New app** (admins) | Sections say "No key yet", "No developers." |
| Search finds nothing | "No apps match" | |
| Loading | v5's grey loading look | Same |
| Error | "Can't reach the gateway" with **Try again** | Same |

Task 99 checks these on every page (Phase 2).

## 8. Failures and edge cases

| What happens | Result |
|---|---|
| The name is taken while the form is open | The message shows on the form, nothing typed is lost |
| **Save app** is pressed twice | One app |
| Another admin cancelled the key while this page was open | **Show** says there's no working key, and the page reloads |
| Budget box has text or a number below 0 | A message, nothing saved |
| A viewer types a key and presses Enter | Only names are searched. Calling the key search directly: 403 |
| An address of an app that doesn't exist | "App not found", with a link to Apps |
| Very long names | Cut with "…", the full name on hover |

## 9. Decisions that apply

A blank "Why" means none was recorded.

| Date | Decision | Why |
|---|---|---|
| 18 Dec | Admins can search keys by any part of the key. Replaces "no key search" from earlier today | Possible again now that keys are locked, not hashed |
| 18 Dec | Other admins can see when a key was last looked at, and by whom | |
| 18 Dec | Key search runs only when the admin presses Enter, nothing shows while typing. Each key shown in the results counts as a look and goes in the list | Search shows full keys, so it's the same as looking |
| 18 Dec | An app's budget page shows the money left and, separately, the money reserved by requests still waiting for a reply | |
| 18 Dec | Key looks go only in the audit. The separate key looks list is dropped; the last look is read from the audit | Each look stored in one place, and the audit shows everything |
| 19 Dec | On an app's page the key is hidden until an admin clicks to see it. Each click is a look in the audit | |
| 19 Dec | A viewer sees only the start of an app's key (like `gw_8f3k…`), never the full key | |
| 19 Dec | A deleted app still shows on the Apps page, marked deleted, and its past spending still counts in the Usage page totals. It isn't shown on the live map | |
| 19 Dec | A viewer doesn't see admin buttons at all (hidden, not greyed out) | |
| 19 Dec | An app's page is one page with sections: key, developers, budgets, limits | |
| 19 Dec | A new app is saved with no key; the admin clicks "Create key" on its page | |
| 19 Dec | One search box at the top of the Apps page finds apps by name, and (admins only) by any part of a key | I also want to search apps at the top of the Apps page, plus search by key |
| 19 Dec | Every final action (delete app, cancel key, remove developer, reject a sign-up, remove a person, mark a company down) first shows an "Are you sure?" box saying what will happen, with Confirm and Cancel | |
| 19 Dec | The New app form has everything: name, at least one developer, each company's monthly amount and alert level, and the limits and cap (filled in at 60, 60,000 and 5) | |
| 19 Dec | On an app's page, each section shows its values in boxes you can type in, with a Save button | |
| 19 Dec | The "Demo prices" label shows only on the money pages (Usage, Requests, a request's page, an app's Budgets section), and says clearly the prices are demo | |
| 19 Dec | A deleted app can be opened from the Apps list, look-only: no buttons, past budgets, its cancelled key, marked deleted | |
| 19 Dec | Apps search: app names filter while typing; key matches show only after Enter | |
| 20 Dec | App page form: label on the left, box on the right (Supabase form). I wasn't sure, so the prototype shows this to judge | |
| 20 Dec | Use ui-sdk (ui-sdk.dev, Vercel's React component library) for the dashboard. In the prototype only a few parts are real ui-sdk (selects, the Usage metric pick, the New app dialog, toasts, the theme switch), loaded from a CDN with no build step; the rest stays plain HTML. If the CDN can't load, plain controls show instead | I want to see how it looks in the prototype without much prototype work. ui-sdk is React-only, which fits the real React + Vite dashboard |
| 20 Dec | **UI design locked: v4 (`notes/ui/ui-prototype-v4.html`) is the final design.** The "trying in the prototype" picks that v4 shows are now final: pure black, green option C, one colour per app on Usage, green/red KPI trend lines, research-based layout. Font settled the same day: Geist | "i wanna lock in v4 as the final design" |
| 20 Dec | In the real app, pop-up messages (toasts) disappear by themselves, fading or sliding away. Not done in the prototype | Persistent ones pile up |
| 20 Dec | Font for the real app: Geist, with Geist Mono for IDs, keys and figures (was "only for the prototype") | |
| 20 Dec | The fake provider has a pretend price in the price lists, and each app gets a Northwind AI budget, so every budget rule can be tested for free. No real money is spent. Replaces "a request to the fake provider costs nothing" (US-08a) | |
| 20 Dec | Cancelling a key stays two steps: Cancel key only cancels, then an admin clicks Create key (17 Dec pick kept). v4's "Cancel key and make a new one" button was never my pick | |
| 20 Dec | The New app form has everything (19 Dec pick kept): name, developers, each company's monthly amount and alert level, limits and cap. v4's box with only name and developer was never my pick | |
| 22 Dec | Key search needs at least 3 characters after `gw_` | |
| 22 Dec | Key search results show the app with a "key match" mark, not the full key. A match still counts as a look. Replaces "search shows full keys" (18 Dec) | |
| 22 Dec | Copy on a hidden key counts as a look and goes in the audit | |
| 22 Dec | The "Demo prices" label is also on the Apps list, next to the spending. Added to the four pages from 19 Dec (Usage, Requests, a request's page, an app's Budgets section) | |
| 22 Dec | When a search on the Apps page finds nothing, it says "No apps match" | |
| 22 Dec | The address of an app that doesn't exist shows "App not found", with a link to Apps | |
| 22 Dec | Northwind's pretend spending counts in "Spent this month" on the Apps page, with the "Demo prices" label when that list is in use. Answers clash 16 in `notes/work/tasks.md` for the Apps page | |
| 22 Dec | **UI design locked: v5 (`notes/ui/ui-prototype-v5.html`) is the final design. Replaces v4.** Font Inter instead of Geist, 8px corners on buttons and boxes, tables in a thin box inside a card, two-line rows. Green buttons and dark by default stay (replaced 24 Dec: v6 is final, tasks 125–128) | |

Where two rows differ, the later one is used: "search shows full keys" (18 Dec) became "the app with a key match mark" (22 Dec).

## 10. Tasks

#### 53. Apps page: the list

- **Build:** the Apps page with the list from v5 (app with the start of the key under it, status, developers, requests in 7 days, spent this month, last used) and a search box that filters app names while typing. Deleted apps stay, marked deleted. "Demo prices" shows next to the spending when that list is in use (22 Dec).
- **Done when:** all apps show, a deleted one is marked, and typing part of a name narrows the list. A viewer sees the same list.
- **From:** US-07, 19 Dec (search), v5 (columns: v5 extra)
- **Note:** the last four columns are v5 extras.

#### 54. New app form

- **Build:** the New app button and form with everything: name, developer name and email, add another developer, each company's monthly amount and alert level, and the limits and cap filled in at 60, 60,000 and 5. After saving, the app's page opens. Viewers don't see the button.
- **Done when:** I add an app with two developers and budgets, and land on its page, which shows them and says it has no key yet. The refusals from task 44 show as messages on the form.
- **From:** US-04e, 19 Dec (the form has everything; saved with no key), v5 (look)
- **Note:** v4's box has only the name and one developer. The real one has everything (20 Dec).

#### 55. Key search on the Apps page

- **Build:** in the same search box, admins can type any part of a key and press Enter. At least 3 characters after `gw_` are needed (22 Dec). Nothing about keys shows while typing. The result is the app with a "key match" mark, not the full key. Each match counts as a look.
- **Done when:** part of a key + Enter → the matching app shows, with a new audit record for that look. While typing, only app names filter. As a viewer, Enter finds no keys, and calling the key search directly is refused.
- **From:** US-04d, 19 Dec

#### 56. App page: Details and Key sections

- **Build:** the app's name with Save, Delete app, and the key section: Create key (full key shown once with Copy), then hidden with Show and Copy, "last looked at", Cancel key, and the list of cancelled keys.
- **Done when:** I rename, create a key, show it, cancel it and delete an app from this page, each final action asking "Are you sure?". Viewers see the name and only the start of the key, with no buttons.
- **From:** US-04a, US-04b, US-04d, 19 Dec (one page with sections), v5

#### 57. App page: Developers section

- **Build:** the list of current developers with Remove, and the name and email boxes with Add developer. Each row's email can be changed with Save (22 Dec).
- **Done when:** I add and remove a developer here. Remove asks "Are you sure?" and says a new key will be made. Viewers see the list with no buttons. I can change a developer's email here.
- **From:** US-04e, v5
- **Note:** changing an email isn't in v4. The backend part is in task 49.

#### 58. App page: Budgets section

- **Build:** for each company: monthly amount and alert level with Save, money left, money reserved by waiting requests, and each past month's added and spent. The "Demo prices" label shows when the demo list is in use.
- **Done when:** the numbers match the database. While a slow request is waiting, "reserved" shows its amount, then goes back to 0. Viewers see values only.
- **From:** US-06a, 19 Dec (demo label), v5

#### 59. Deleted app page

- **Build:** a deleted app opens look-only for everyone: its name marked deleted, its cancelled key, its past months, no developers, no buttons.
- **Done when:** clicking a deleted app in the list opens this page, and there's no way to bring the app back.
- **From:** 19 Dec, US-07

## 11. Testing

### Automated

| Task | Tests |
|---|---|
| 53 | All apps show, deleted marked. Typing filters by name. Same list for a viewer |
| 54 | Two developers and all budgets are sent. Each refusal shows as a message. Opens the new page |
| 55 | Nothing about keys while typing. Enter finds the app and adds one audit record per match. Too short: refused. A viewer: refused |
| 56 | Create, show, copy, cancel, rename, delete. The box comes first. A viewer has no buttons, and the full key isn't in what the page received |
| 57 | Add, change an email and remove. A taken email shows a message. The box says a new key will be made |
| 58 | Numbers match the database. Reserved goes up and back to 0 |
| 59 | No buttons, no way back |

### By hand

| Task | Do | See |
|---|---|---|
| 53 | Type part of a name | The list gets shorter |
| 54 | Add an app with two developers and budgets | Its page, "No key yet" |
| 55 | Type 4 letters from the middle of a key, press Enter | The app with "key match", and a new audit record |
| 56 | Create, copy and use the key. Show it, cancel it | It works, then "key cancelled" |
| 57 | Change a developer's email, then remove them | The new email shows. A box, then a new key |
| 58 | Set Northwind to slow and send a request while this page is open. Reload | "reserved" shows its amount, then $0 |
| 59 | Delete the app and open it from the list | Look-only page |
| All | Do the same tour as a viewer | No buttons anywhere |

## 12. What I have to do

**Decisions:** none left for these tasks. My picks from 22 Dec are used here.

**Keys and credits:** none.

**Checks:** the "By hand" table, as admin and as viewer. Compare each page with v5.

**Be ready to explain in review:**

- Why the full key isn't in the page until Show is clicked: a viewer could find it in the browser.
- Why key search runs only on Enter: results count as looks, so half-typed searches would fill the audit.
- Why buttons are hidden for viewers but the backend still checks: hiding isn't protection.
- Why creating a key is its own step: my pick was to save the app without a key. No reason is recorded, so have an answer ready.
