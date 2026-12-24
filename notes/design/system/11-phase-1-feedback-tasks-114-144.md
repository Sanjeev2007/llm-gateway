# Phase 1 feedback (tasks 114–144)

> **Before Phase 2.** Written 24 Dec 2026 by AI from [phase-1-feedback](../../work/phase-1-feedback.md), my picks and the code on `main`.
> If this file and the [decisions log](../../log/02-decisions-log.md) disagree, the log wins.
> **Status:** not started. Built only when I say so. All questions are answered (24 Dec). The AI's own small choices are in section 9, for me to check.
> The "Build" and "Done when" lines are in [tasks](../../work/tasks.md) and aren't repeated here.

## 1. Goal

Phase 1 works, and the review showed what to improve. After these tasks:

- the database has one clear format, and the code is easy to find your way in
- everything can be searched, over all rows
- the pages stay usable with 1,000 apps and 1,000 people, and look like v6
- the word is "provider" everywhere

## 2. Scope

| In | Not in, and where it is |
|---|---|
| Backend folders, "providers" (114–116) | New features in the path of a request (Phase 2) |
| All 12 tables in the new format (117–124) | The Checks table (78) and other new Phase 2 tables. They follow the same format |
| The v6 look, errors while typing (125–129) | The Limits section on an app's page (77) |
| Searches, timeframes, "Load more" (130–140) | Picks for app and status on the Requests page (82) |
| The Live map's four tiles (141) | "Needs attention", status line, limit bars (94). A map that moves by itself (92) |
| No duplicate code, last check (142–144) | |

## 3. User stories

New or changed by the feedback. The older ones that changed are corrected in [04-user-stories](../04-user-stories.md).

#### US-22: Find anything (B2–B5)

- **Given** I'm on the Requests page, **when** I type a request's ID or any text from its input or output, **then** I see the requests it's in, out of all requests.
- **Given** I'm an admin on the Audit page, **when** I type something the "What" column shows, **then** I see the entries that show it.
- **Given** I'm an admin on the People page, **when** I type part of a username or email, or a role or status, **then** all three lists show only who fits.
- **Given** I'm on the Apps page, **when** I type part of a developer's name or email, **then** I see every app they're on.
- **Given** I type, **when** I stop for about half a second, **then** the search runs by itself. Only the key search waits for Enter.

#### US-23: Pick a timeframe (D3, D4)

- **Given** I'm on the Live map or the Audit page, **when** I open the dropdown, **then** I can pick last hour, 1 day, 3 days, 1 week, 1 month, or custom with my own From and To.
- **Given** I picked one, **when** I reload the page, **then** it's still picked.

#### US-24: Big lists (C2, D2)

- **Given** there are 1,000 apps, **when** I open the Live map, **then** I see the 20 with the most requests in the timeframe, how many more there are, and a search for the others.
- **Given** there are more than 50 apps, or people in one list, **when** I open the page, **then** I see 50 and a "Load more" button.

## 4. How it works

### Folders (114)

| Folder | What's in it | From today's files, for example |
|---|---|---|
| `core/` | What everything uses and that knows nothing about apps or people | `settings`, `db`, `clock`, `errors`, `dashboard_errors`, `key_lock`, `passwords`, `login_cookie`, `text`, `request_ids` |
| `models/` | The tables | `models` |
| `schemas/` | The shape of what comes in: the request bodies that sit in the `dashboard_…` files today | `NewApp`, `SignUp`, `BudgetChange`, `chat_format` |
| `services/` | What the gateway does, one file per subject. The code that calls OpenAI, Anthropic and Northwind AI stays together in `services/providers/` | `budgets`, `keys`, `people`, `audit`, `gateway`, `top_ups`, `role_check` |
| `routers/` | The addresses. They read the question, call a service and give the answer | `dashboard_apps`, `dashboard_audit`, without the `dashboard_` in front |

`main.py` stays where it is. The database scripts (`alembic/`), `scripts/` and `tests/` don't move.

### Changing a table without losing data (118–123)

PostgreSQL can only add a column at the end, so to get the picked column order each migration builds the table again:

```mermaid
flowchart LR
    A[Rename the old table] --> B[Create the new one<br/>with rules and indexes]
    B --> C[Copy every row over]
    C --> D[Point the links<br/>of other tables at it]
    D --> E[Compare the row counts]
    E --> F[Drop the old table]
```

All of it is one transaction. If any step fails, the table is as it was before.

- **IDs that exist stay the same** (apps, developers, keys, attempts, budgets, budget months, audit). So links and addresses keep working. Tables without a number get one in the order the rows were created.
- After copying, the counter for new IDs is set past the highest one, or the next new row would clash.
- **Order:** each table goes after the ones it points at. The audit is last, because it points at almost everything. Until its own turn, a table keeps pointing at the old name columns, which stay unique (`ai_providers.name`, `dashboard_users.username`).
- **Where `created_at` comes from on old rows:**

| Table | Date |
|---|---|
| People, requests, logins, attempts, audit | The date they have today, renamed |
| Apps, keys | Their "app added" and "key created" entry in the audit |
| Developers, and who is on which app | The first, and the latest, "developer added" entry |
| Budgets | Their app's date |
| Budget months | The day the month starts |
| Providers, and anything the audit doesn't know | The moment of the change |

### Nobody is deleted (117)

```mermaid
stateDiagram-v2
    [*] --> waiting: Signs up
    waiting --> approved: Approve
    waiting --> rejected: Reject and block
    rejected --> waiting: Unblock (changed)
    approved --> removed: Remove
    removed --> approved: Bring back
```

- Unblocking keeps the username, email and password. The audit gets "rejected → waiting". Any login they still had ends, as today.
- They stay a viewer when they're approved again, like everyone.
- Taking a developer off an app only removes the link. Adding the same email later uses the same developer.

### Finding a key (120)

```mermaid
flowchart LR
    K[Key sent by the app] --> F[Fingerprint<br/>HMAC-SHA256 with a secret]
    F --> L[One lookup in gateway_keys]
    L -->|found| C[App deleted? Key cancelled?]
    L -->|not found| R[Refused: invalid key]
```

- The same key always gives the same fingerprint, so an index finds it. Encrypting gives another text each time, which is why every key is decrypted today.
- The fingerprint uses a second secret made from `GATEWAY_KEY_SECRET`. `.env` needs nothing new.
- The encrypted key stays, for **Show** and for the admin's search by any part.
- Every place that makes a key fills the fingerprint through the same function, also `scripts/seed.py` and the dummy script. If one is missed, that key shows fine but is refused.

### The audit with IDs (123)

- Each entry holds who did it, what it's about and the action, all as IDs and an enum. Names are read from the other tables when the page is shown, in the same query.
- So an old entry shows **today's** name. The old name isn't lost: a rename is its own entry, with old and new value.
- "When was this app added?" and "when was this key made?" are now read from `created_at` on the row, not from the audit. **Who** did it is still only in the audit.
- The database refuses changes to audit entries. The migration lifts that rule inside its transaction and puts it back before the end. A test checks that it's back.

### Searching (131, 134, 136, 138)

The page waits until typing stops, then asks the gateway. The gateway searches all rows and gives the first 50. A late answer to an older search is dropped.

| Page | Looks in | How |
|---|---|---|
| Requests | `request_code` exactly, or any part of `prompt` or `reply` | No index: about 0.24 s for 100,000 requests |
| Audit | The "What" sentence | The database puts the sentence together from the same templates the page uses, so the two can't differ |
| People | Any part of username or email, or the start of a role or status, as the page writes them ("blocked", not "rejected") | |
| Apps | Any part of the app's name, or of a developer's name or email | |
| Keys | Any part of a key | Unchanged: admins, Enter, at least 3 characters, each match is a look in the audit |

Capitals don't count. `%` and `_` are plain characters, not wildcards.

### Load more

Each list has a fixed order. "Load more" sends the last row shown and gets the 50 after it, as Requests and Audit do today. Unlike page numbers, nothing is skipped or shown twice when a new row arrives meanwhile.

### Timeframe (132, 133, 139)

| Choice | Means |
|---|---|
| Last hour, 1 day, 3 days, 1 week, 1 month | The last 1 hour, 24 hours, 3 × 24 hours, 7 × 24 hours, 30 × 24 hours, up to now |
| Custom | From the start of one day to the end of another, in the gateway's own time zone. That's how the Audit's From and To work today |

One function on the gateway turns the choice into a start and an end. The Audit and the Live map both use it.

### The Live map (139–141)

- **On the map:** the 20 apps with the most requests in the timeframe, busiest first. If fewer than 20 had requests, the rest is filled up by name. Then "+980 more". Deleted apps aren't drawn.
- **Search:** finds apps like the Apps page does. Picking one adds it to the map with its numbers for the timeframe.
- **The four tiles:**

| Tile | Is | Small line under it |
|---|---|---|
| Requests per minute | All requests ÷ minutes in the timeframe | Change from the period before, in % |
| Answered | Done ÷ (done + failed + refused) | Change in points, and how many were refused and failed |
| Reply time, p95 | The time that 95 of 100 answered requests beat | Change in seconds, and the median |
| Spent this month | The spending of every app's current budget month, the same sum as on the Apps page. **Doesn't follow the timeframe** | Its share of the monthly budgets, and "Demo prices" when in use |

"The period before" is just as long: for 3 days, the 3 days before that. With nothing to compare to, no change is shown.

### What's invalid shows right away (129)

- One shared piece of code waits about a second after typing stops, then checks the boxes that were typed in. Boxes not reached yet stay quiet. Typing again hides the message. **Save** still checks everything.
- It only shows what the page can know by itself: empty, too long, not an email, not an amount, password under 8 characters, the same email twice. "Already taken" still comes from the gateway on Save.
- The New app form has these rules already (`findProblems`). The other forms get theirs in the same way.

## 5. Data

The tables, unique rules and indexes are in [07-schema-table-format](../07-schema-table-format.md), which is final. Added here:

| Enum | Values |
|---|---|
| Request status | `started`, `done`, `failed`, `refused` |
| Role | `admin`, `viewer` |
| Person status | `waiting`, `approved`, `rejected`, `removed` |
| Audit action | Today's 23 actions, written with `_` (`app_added`), and `provider_…` instead of "company …" |

- `modified_at` is set by the gateway each time it changes a row. One shared piece of code gives both dates to every table.
- Phase 2 adds actions to the audit's enum with a migration.

## 6. API

Only what changes. All of it is under `/api`. The first commit of round 8 fixes these names, so that the lanes can build against them.

| Address | Changes | Who | Task |
|---|---|---|---|
| `/companies…` | Becomes `/providers…`, and `company` in every answer becomes `provider` | As today | 115 |
| `GET /requests` | `search` | Everyone approved | 131 |
| `GET /audit` | `search`. `timeframe`, with `from` and `to` only for `custom`. Without one: 1 week | Admins | 133, 134 |
| `GET /people` | `search`. Gives each list's first 50, its total, and whether there's more | **Admins only** | 135, 136 |
| `GET /people/more` | New: `list` and `after`. The next 50 of one list | Admins | 136 |
| `GET /people/person` | | **Admins only** | 135 |
| `GET /people/waiting` | New: how many are waiting | Admins | 137 |
| `POST /people/unblock` | The person stays, as "waiting" | Admins | 117 |
| `GET /apps` | `search`, `after`. 50 at a time, with the total | Everyone approved | 138 |
| `GET /live-map` | `timeframe` as above, without one: last hour. `also`: an app to add. Gives the tiles and how many apps aren't shown | Everyone approved | 139–141 |

Timeframe values: `hour`, `day`, `3-days`, `week`, `month`, `custom`.

What apps call (`/v1/chat/completions`) doesn't change, and neither do the request IDs they get.

## 7. UI

The look is [v6](../../ui/ui-prototype-v6.html), at 1440×900 and 1920×1080, light and dark. Where v6 and a pick differ, the pick wins:

| v6 shows | Built |
|---|---|
| "Companies", "AI companies" | "Providers" |
| Unblock: "Their old sign-up is deleted, and they can sign up again" | "They go back to waiting, and an admin has to approve them again" |
| Request search by ID only | By ID or message |
| Tiles compare with "last hour" | With the period before |
| "Under pace: day 20 of 31" under Spent this month | Left out: each budget has its own top-up day |
| No number next to People | How many are waiting, for admins. Nothing at 0 |

| State | What shows |
|---|---|
| A search finds nothing | "No … match", and the box keeps the text |
| No requests in the timeframe | The map without traffic, tiles with "–" |
| A custom timeframe isn't complete yet | The last one stays until both dates are there |

## 8. Failures and edge cases

| What happens | Result |
|---|---|
| A migration fails halfway | Everything is rolled back. The table is as before |
| An old audit entry names someone who isn't in the database | The migration stops and names the entry. None in `llm_gateway_phase1` (checked 24 Dec) |
| A stored key can't be decrypted | Its fingerprint stays empty and its ID is printed. That key is refused, as today |
| No stored key can be decrypted | The secret in `.env` is wrong. The migration stops |
| Someone unblocked signs up again instead of logging in | "Already taken". They're waiting already |
| An admin gives a developer the email of one who is on no app | "Another developer has this email". That developer isn't shown on any page |
| Two people sign up while the page is open | The number next to People changes the next time a page opens |
| A viewer opens `/people` by typing it | "Only admins can see People", like on the Audit page. Calling the gateway directly: 403 |
| An app outside the top 20 is added to the map, then the timeframe changes | It stays, with the new numbers |
| A dummy app got an audit entry, e.g. its key came up in a key search | It can't be deleted. The script says which ones stay |

**Known limits**

- A request's input is saved as the app sent it, with the words around the messages. So searching "role" or "user" finds nearly every request.
- An input with special characters written in code (`\u00e9` for é) isn't found by typing é.
- While the dummy data is in, Usage, Requests and the Live map count it too.

## 9. Decisions that apply

My picks are in the [decisions log](../../log/02-decisions-log.md), all from 24 Dec, and point by point in [phase-1-feedback](../../work/phase-1-feedback.md).

**Older decisions these tasks replace.** The older files are corrected and say so.

| Before | Now | Task |
|---|---|---|
| Unblock deletes the sign-up, and they sign up again (18 Dec, Q48) | Back to "waiting", same account | 117 |
| A developer on no app is removed from the list (18 Dec, Q106) | The row stays | 117 |
| The audit keeps names and emails as they were (18 Dec, Q104, Q105) | IDs only, today's name is shown | 123 |
| When an app was added is only in the audit (18 Dec, Q107) | Also `created_at` on the app. Who added it is still only in the audit | 118 |
| Username, company name and request ID are primary keys (18 Dec) | A number `id` in every table | 118–122 |
| Every key is decrypted for each request | One lookup by fingerprint | 120 |
| Viewers see the People page without buttons (19 Dec) | Viewers don't get it at all | 135 |
| Companies | Providers | 115, 116 |
| v5 is the final look (22 Dec) | v6 | 125–128 |
| Two-line rows (22 Dec) | One-line rows | 125 |
| Form errors show on Save | About a second after typing stops | 129 |
| The Live map shows the last hour and every app (23 Dec) | A timeframe, and the 20 busiest | 139, 140 |

**Small choices by the AI, for me to check**

1. "1 month" is 30 days, and "1 day" the last 24 hours, not since midnight.
2. The gateway sets `modified_at`. A change typed by hand in TablePlus doesn't update it.
3. On old rows, `modified_at` starts equal to `created_at`: nothing says when they last changed.
4. A budget month's `created_at` is the day it starts.
5. The number of waiting people is read when a page opens and after an approval, not every few seconds.
6. Dummy people have no usable password, so nobody can log in as one, not even as a dummy admin.
7. Dummy requests all went to Northwind AI, so the numbers of OpenAI and Anthropic stay real.
8. Dummies are named "Dummy app 0001" and `dummy-0001`, which is how the script finds them again.
9. The Live map's timeframe and an app added by search are in the page's address.

## 10. Tasks

The full text is in [tasks](../../work/tasks.md). What runs side by side is under "Rounds" there: 6 to 9.

| Tasks | Read here |
|---|---|
| 114–116 | Section 4: Folders. Section 6: first row |
| 117 | Section 4: Nobody is deleted |
| 118–124 | Section 4: Changing a table, Finding a key, The audit. Section 5, and [07-schema-table-format](../07-schema-table-format.md) |
| 125–129 | Section 7, and What's invalid shows right away |
| 130 | Section 9, small choices 6 to 8 |
| 131–138 | Section 4: Searching, Load more, Timeframe. Section 6 |
| 139–141 | Section 4: Timeframe, The Live map |
| 142–144 | Sections 7 and 8 |

## 11. Testing

### Automated

| Tasks | Tests |
|---|---|
| 114, 115 | The tests that exist, with only imports and names changed |
| 117 | Unblock → waiting → approve → the old password works. A developer off their last app is still there, and comes back with the same ID |
| 118–123 | Each migration on a filled database in the old format: same rows, same amounts, right dates, right links. Each unique rule still refuses. A failure halfway changes nothing |
| 120 | A request decrypts no key. Working, cancelled, made-up and undecryptable keys |
| 123 | Each of the 23 actions shows the same sentence as before. Changing or deleting an entry is refused after the migration |
| 129 | Nothing before the pause, a message after it, gone when typing. Boxes not reached stay quiet |
| 130 | Add, then remove: every table has as many rows as before, and no new audit entries |
| 131, 134, 136, 138 | A match past the first 50. Capitals, `%` and `_`. No match. A late answer is dropped |
| 132 | Start and end of each choice, with a fixed clock. To before From is refused |
| 135 | A viewer is refused at **every** People address |
| 140 | Exactly 20, the right order, the right "+… more", and an added app |
| 141 | Each tile against numbers added up by hand. No requests at all. No period before |

### By hand

| Task | Do | See |
|---|---|---|
| 117 | Block someone, unblock them, approve them | They log in with their old password |
| 124 | Look at the tables in TablePlus | The new names, and a clear order of columns |
| 129 | Type "abc" as an email on each form and wait | The message, without Save |
| 131 | Search a word from an old reply | That request |
| 134 | Search "marked down" | Every outage |
| 135 | Log in as a viewer | No People in the menu, and `/people` says only admins can see it |
| 137 | Sign up someone in another browser, open another page | The number next to People goes up |
| 138 | Search a developer's email | All their apps |
| 139 | Switch between the timeframes, then reload | The numbers change, and the choice stays |
| 140 | Search an app that isn't drawn | It's added to the map |
| All | The same tour on a big screen, in light and dark | It looks like v6 |

## 12. What I have to do

**Decisions:** check the 9 small choices in section 9.

**Say when:** each round starts, and when the real demo database may be changed (124).

**Checks:** the "By hand" table, as admin and as viewer.

**Be ready to explain in review:**

- Why a number `id` everywhere: links hold one small number, and a name can change without touching other tables.
- Why the audit shows today's name: my pick was IDs only. The old name is in the rename entry.
- Why a fingerprint and also the encrypted key: one finds the key fast, the other lets an admin see it.
- Why the fingerprint needs a secret: someone who can write to the database still can't add a key of their own.
- Why searching messages has no index: 0.24 s for 100,000 requests is fast enough, and the index would need more than twice the table's space.
- Why "Load more" sends the last row and not a page number: new rows would shift the pages.
- Why viewers are refused by the gateway too: hiding a menu entry isn't protection.
