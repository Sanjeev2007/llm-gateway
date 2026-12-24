# Audit and people (tasks 35–43)

> **Phase 1.** Written 22 Dec 2026 by AI from my notes. Requirements, stories and "Done when" lines are copied word for word.
> If this file and the [decisions log](../../log/02-decisions-log.md) disagree, the log wins.
> **Status:** built on the branch `pr-6-audit-and-people` (draft PR 6), not on `main` yet.
> All questions for these tasks are answered (22 Dec). The picks are in section 9.
>
> **Changed 24 Dec, built 25 Dec** ([file 11](11-phase-1-feedback-tasks-114-144.md)). This file describes the app as it was before. Where it differs, these points win:
> - Unblocking puts someone back to "waiting", with the account they had. Nothing is deleted (117)
> - The audit stores IDs and shows today's names (123)
> - Viewers don't get People (135)
> - The Audit gets a search, a timeframe and one "Change" column (128, 133, 134). People gets a search, "Load more" and the number waiting (136, 137)
> - The look is v6 now, not v5 (125–128)
> - "Company" becomes "provider" everywhere (115, 116), and tables and columns get new names, listed in [07-schema-table-format](../07-schema-table-format.md) (118–123)
> - The backend files move into folders by type (114)

## 1. Goal

Every change is recorded: who, what, when, old and new value. A change and its record save together or not at all (ACID). Admins approve, reject, promote and remove people, and there's always at least one admin.

## 2. Scope

| In | Not in, and where it is |
|---|---|
| The audit table and the "both or neither" helper | Audit records about apps, keys and budgets (tasks 44–52) |
| Approve, reject, unblock | Records about companies (tasks 60, 61, 63) |
| Change a role, remove, bring back, new password | Sign-up and login (tasks 28–32) |
| People page, Person page, Audit page | "Forgot password" page (cut) |

## 3. Requirements and user stories

### Requirements

| # | Feature | It must | Test |
|---|---|---|---|
| 9 | Sign up and login | Sign-up asks for a username, password and email. First account becomes admin. Others wait for approval and see nothing until then. Passwords are never stored as plain text | A new account can't open any page until approved |
| 10 | Roles | Admin does everything. Viewer only looks. The backend checks it, not just the screen. A removed person loses access straight away. The last admin can't step down or be removed | A viewer sends "create key" directly and gets refused. The only admin tries to become a viewer and gets refused |
| 11 | Audit (ACID) | Record who did what and when for apps, keys, budgets, people and roles. The change and its record save together or not at all. Entries can't be edited in the dashboard. Only admins can see it | Force a failure midway: neither the change nor the record is saved |

*Sign-up, login and the role check itself are in tasks 28–31.*

### User stories

#### US-09b: Approve

**As an** admin, **I want** to approve or reject people who signed up, **so that** only people I trust can see the gateway.

- **Given** someone is waiting, **when** I approve them, **then** they can log in as a viewer, and the audit records it.
- **Given** someone is waiting, **when** I reject them, **then** they can't log in, their username and email go on a blocked list, and the audit records it. *(Changed 19 Dec: the email is blocked too, decided 18 Dec.)*
- **Given** a username or an email is on the blocked list, **when** someone tries to sign up with either one, even with a new username and the same email, **then** it's refused.
- **Given** I'm an admin, **when** I open the blocked list, **then** I see every blocked username with its email, and who blocked it and when.
- **Given** I'm an admin, **when** I remove someone from the blocked list, **then** their old sign-up is deleted, their username and email can be used to sign up again, and the audit records it. *(Changed 24 Dec: they go back to "waiting" and keep their account, from task 117.)*
- **Given** I'm a viewer, **when** I try to change the blocked list, **then** I'm refused.

- **US-09c** **Given** I forgot my password, **when** I ask an admin, **then** the admin can set a new one for me (no "forgot password" page for now).

#### US-10 Roles: admin and viewer

**As an** admin, **I want** viewers to only look, never change, **so that** only admins control apps, keys, budgets and people.

- **Given** I'm a viewer, **when** I send "create key" or any other change straight to the backend, **then** I'm refused. The backend checks, not just the screen.
- **Given** I'm an admin, **when** I make a viewer an admin or an admin a viewer, **then** it's saved and goes in the audit.
- **Given** I'm the only admin, **when** I try to become a viewer, or another admin tries to remove me, **then** it's refused (there must always be at least one admin).
- **Given** someone is logged in, **when** an admin removes them, **then** they're logged out straight away and can't open another page.
- **[DBMS: delete anomaly]** **Given** a person who made changes is removed, **when** I open the audit, **then** their past records are still there with their name.

#### US-11 Audit (ACID)

**As an** admin, **I want** a record of who did what and when, **so that** I can check every change and who has access.

- **Given** an admin changes an app, key, budget, per-minute limit, cap, alert level, person, role, the blocked list, the outage switch or the fake provider's mode, **when** the change saves, **then** an audit record with who, what and when saves with it. *(Changed 19 Dec: fake provider's mode added, from the 19 Dec decision "the change goes in the audit".)*
- **Given** an admin changes a value, **when** the audit record saves, **then** it shows the old and the new value, and which app and company, like "App 1's OpenAI budget changed from $50 to $20". *(Added 19 Dec, from the 18 Dec decision "An audit record of a change shows the old and new value and which app and company".)*
- **Given** an admin does something to a person (for example approves or promotes them), **when** the audit record saves, **then** it shows that person's username. *(Added 19 Dec, from the 18 Dec decision "An audit record about a person shows that person's username".)*
- **Given** an audit record from long ago, **when** I open the audit, **then** it's still there. Audit records are kept forever, never cleaned up. *(Added 19 Dec, from the 18 Dec decision "Audit records are kept forever, never deleted, even when old".)*
- **Given** a change is made, **when** saving the audit record fails, **then** the change isn't saved either (both or neither).
- **Given** a company is marked down with the outage switch, **when** a request finds it down, **then** an audit record saves what happened and when, with "who" left empty. An empty "who" means a company was found down, since no person did it. *(Added 19 Dec, decided 18 Dec.)*
- **Given** one outage, **when** many requests find the company down, **then** only the first 2 go in the audit: the first shows it's down, the second confirms it. The rest don't.
- **Given** a company was marked up and then down again, **when** requests find it down, **then** this new outage gets its own 2 audit records.
- **Given** I'm an admin, **when** I open the audit, **then** there's no way to edit or delete a record.
- **Given** I'm a viewer, **when** I try to open the audit, even from the backend, **then** I'm refused.
- **Given** I'm an admin, **when** I open People, **then** I see who currently has access and with which role.

*Here: the helper, records about people, and the Audit page. Records about apps, keys and budgets: tasks 44–52. "Found down" and its 2-record rule: task 63.*

- **US-09a** **[DBMS: candidate/alternate key]** **Given** a username or email already used, **when** someone signs up with it again, **then** it's refused with "already taken", even if two people try at the same moment.

## 4. How it works

### A change and its record, together

```mermaid
sequenceDiagram
    participant S as Dashboard
    participant B as Backend
    participant D as Database
    S->>B: approve raj
    B->>B: logged in? admin?
    B->>D: start
    B->>D: raj is approved
    B->>D: audit: who, what, person, old, new, when
    alt both worked
        B->>D: save both
        B-->>S: done
    else either failed
        B->>D: undo both
        B-->>S: error, nothing changed
    end
```

Every change in the project goes through this one helper. The database itself refuses to change or delete an audit record.

### What can happen to a person

```mermaid
stateDiagram-v2
    [*] --> waiting: signs up
    waiting --> approved: Approve, as viewer
    waiting --> rejected: Reject
    rejected --> [*]: Remove from blocked list (sign-up deleted)
    approved --> removed: Remove
    removed --> approved: Bring back, as viewer
```

| Action | What happens | Asks first? |
|---|---|---|
| Approve | waiting → approved, as a viewer | No |
| Reject | waiting → rejected. Username and email can't sign up again | Yes |
| Remove from blocked list | The old sign-up is deleted. They can sign up again and wait for approval. **From task 117:** back to waiting, same account | Yes |
| Make admin / make viewer | The role changes, from their next click | No |
| New password | The new hash replaces the old. All their logins end | No |
| Remove | approved → removed. All their logins end at once. Username and email stay taken | Yes |
| Bring back | removed → approved, always as a viewer | No |

The blocked list isn't a table. It's the people with status "rejected". Who blocked them and when is read from the audit.

### Always one admin

Before an admin becomes a viewer or is removed, the backend counts the admins, in the same database step as the change. If two admins demote each other at the same moment, one is refused.

## 5. Data

### `audit_records`

| Column | What it holds |
|---|---|
| `id` | Primary key |
| `who` | The admin's username. Empty = a request found a company down |
| `what` | What was done |
| `app_id` | Which app, if any |
| `company` | Which company, if any |
| `key_id` | Which key, if any. Never the key itself |
| `person` | The username it was done to, if any |
| `developer_name`, `developer_email` | As they were then. **From task 123:** the developer's ID instead |
| `from`, `to` | Old and new value |
| `when` | When |

- Kept forever. Can't be changed or deleted.
- `who` and `person` are plain text, not links to People: an unblocked person's sign-up is deleted, and the record must stay. **From task 123** they are links, because nobody is deleted any more.
- Indexes: `when`, `app_id`, `what`.

### Columns of `people` used here

`username`, `email`, `password`, `role` (admin, viewer), `status` (waiting, approved, rejected, removed). `logins` rows are deleted when someone is removed.

### What each action records

| Action | person | from → to |
|---|---|---|
| Approve | yes | waiting → approved |
| Reject | yes | waiting → rejected |
| Remove from blocked list | yes | rejected → (empty) |
| Change role | yes | viewer → admin, or back |
| New password | yes | Both empty. Never the password |
| Remove | yes | approved → removed |
| Bring back | yes | removed → approved |

Signing up and logging in aren't in the audit: they're not in US-11's list.

## 6. API

Exact addresses are chosen when building. All of them need an admin, except the two that only read people.

| Action | In | Out | Errors |
|---|---|---|---|
| List people | | Waiting, people, blocked | 401 |
| Open a person | username | Username, email, role, status | 401, 404 |
| Approve, reject | username | The person | 409 if they aren't waiting any more |
| Remove from blocked list | username | Done | 409 if they aren't blocked |
| Change role | username, role | The person | 409 "there must always be at least one admin" |
| New password | username, new password | Done | 400 too short |
| Remove, bring back | username | The person | 409 "there must always be at least one admin" |
| List audit records | who, kind, from date, to date | Newest first, 50 at a time | 403 for a viewer |

A viewer calling any changing address gets 403. No address changes or deletes an audit record.

## 7. UI

### People page

Title **People**: "Who can open the dashboard. Click a person to approve, change their role or remove them."

| List | Columns |
|---|---|
| Waiting for approval | Username, Status, Signed up |
| People | Username, Status (approved or removed), Role |
| Blocked | Username, Status, Blocked by, Blocked on |

The email is under the username. Each list shows its count.

### Person page

Username, status, email and role, with the buttons that fit:

| Status | Buttons |
|---|---|
| Waiting | **Approve as Viewer**, **Reject and block** |
| Approved | **Make Admin** or **Make Viewer**, **Reset password**, **Remove** |
| Removed | **Approve again (as Viewer)** |
| Blocked | **Remove from blocked list** |

Below: "Recent changes about …", read from the audit. Only admins see it, and the backend doesn't send it to viewers. Viewers see both pages with no buttons at all. **From task 135** viewers don't get either page.

| Box | Says |
|---|---|
| Reject and block | Their username and email can't sign up again until an admin removes them from the blocked list |
| Remove | They're logged out at once. Their username and email stay taken |
| Remove from blocked list | Their old sign-up is deleted, and they can sign up again |

Pop-up messages after an action, like "Approved as Viewer". The only admin's change shows "there must always be at least one admin".

### Audit page (admins only)

Title **Audit**: "Who did what and when. Kept forever."

- **Filters:** who ("Anyone", each admin, "The gateway" for an empty who), kind of change, and two dates. The number of entries is next to them.
- **Columns:** When, Who, Kind, What, Old value, New value.
- No edit or delete.

### States

| State | People | Audit |
|---|---|---|
| Empty | "Only you so far". v4's "Invite person" button is left out: no story has it | "Nothing has changed yet. Every change to apps, budgets, keys or people will be recorded here." |
| Loading | v5's grey loading look | Same |
| Error | "Can't reach the gateway" with **Try again** | Same |
| Nothing matches the filters | | A line saying nothing matches |

## 8. Failures and edge cases

| What happens | Result |
|---|---|
| Saving the audit record fails | The change isn't saved either |
| Two admins approve and reject the same person at once | The first counts. The second is told the person isn't waiting any more |
| Two admins demote each other at once | One is refused |
| The only admin tries to become a viewer or is removed | Refused |
| A removed person is logged in on three devices | All three end |
| A removed person signs up again | "already taken" |
| A blocked email with a new username | "This username or email is blocked" |
| Someone unblocked signs up again | Waits for approval. The audit still shows the earlier rejection |
| An admin who made changes is removed | Their records stay, with their name |

## 9. Decisions that apply

A blank "Why" means none was recorded.

| Date | Decision | Why |
|---|---|---|
| 17 Dec | Only admins see the audit. Removed people lose access straight away | |
| 17 Dec | There must always be at least one admin | Otherwise nobody can manage the gateway |
| 17 Dec | Removing a person logs them out straight away | |
| 17 Dec | A change and its audit record save together or not at all (ACID) | |
| 18 Dec | A rejected person's username goes on a blocked list and can't sign up again until an admin removes it from the list | |
| 18 Dec | The blocked list blocks the email as well as the username | Otherwise a rejected person could sign up again under a new name with the same email |
| 18 Dec | Using the outage switch goes in the audit after all (who and when), as decided 17 Dec. Also, when a request finds a company down, that goes in the audit. Only whether each company is down right now is kept on the company | The gateway needs the audit to tell one outage from the next |
| 18 Dec | When a request finds a company down, its audit record has no "who" (empty). Empty "who" means a company was found down | No person did it |
| 18 Dec | Who did something and when (approved a person, created or cancelled a key) is kept only in the audit and read from there, not also on the person or key | Each fact in one place |
| 18 Dec | Removing someone from the blocked list deletes their old sign-up, so they can sign up again (replaced 24 Dec: back to "waiting", same account, task 117) | |
| 18 Dec | No separate blocked list table: the blocked list is just the sign-ups with status "rejected". When they were blocked is read from the audit | Username and email aren't stored twice |
| 18 Dec | A removed person isn't deleted: their status becomes "removed" (a 4th status), so the audit still shows their username | Their past actions stay readable |
| 18 Dec | A removed person's username and email stay taken: signing up with either is refused | |
| 18 Dec | A removed person can be brought back: an admin sets them back to approved, always as a viewer. An admin can promote them again | Undo a removal made by mistake |
| 18 Dec | An audit record of a change shows the old and new value and which app and company ("App 1's OpenAI budget changed from $50 to $20") | Readable later without guessing |
| 18 Dec | An audit record about a person (approved, promoted) shows that person's username | |
| 18 Dec | Audit records can't be edited or deleted; trying is refused | Mistakes can't be hidden |
| 18 Dec | Key looks go only in the audit. The separate key looks list is dropped; the last look is read from the audit | Each look stored in one place, and the audit shows everything |
| 18 Dec | A key-look audit record shows the app and when that key was made, not the key itself | The key stays encrypted and in one place, and isn't shown to whoever reads the audit |
| 18 Dec | Audit records are kept forever, never deleted, even when old | |
| 19 Dec | Usernames can't be changed once signed up | Username can be the primary key of People (replaced 24 Dec: a number `id` is, task 119. Usernames still can't change) |
| 19 Dec | Audit records about a key store the key's id (a foreign key), never the key itself | Links each key-created, cancelled and looked-at record to the exact key |
| 19 Dec | key_made_at dropped from audit records; when a key was made is read from its "key created" record (replaced 24 Dec: read from the key's `created_at`, task 123) | Each fact in one place |
| 19 Dec | General rule: never store a fact twice. Always read it from the original, unless the copy has a real use or makes it faster (then it's a deliberate copy, written down as one) | Each fact in one place, with planned exceptions |
| 19 Dec | People and Audit are two separate pages in the menu | |
| 19 Dec | A viewer doesn't see admin buttons at all (hidden, not greyed out) | |
| 19 Dec | Every final action (delete app, cancel key, remove developer, reject a sign-up, remove a person, mark a company down) first shows an "Are you sure?" box saying what will happen, with Confirm and Cancel | |
| 19 Dec | A rejected or removed person who tries to log in sees "wrong username or password", the same as a wrong password | |
| 19 Dec | People page has three lists (Waiting, People, Blocked). Clicking a person opens their page, where the buttons are | |
| 19 Dec | Removed people stay in the People list, marked "removed" | |
| 19 Dec | Sign-up with a blocked username or email says "This username or email is blocked" | |
| 19 Dec | "Are you sure?" also before Remove from blocked list, but not before marking a company back up | "not for company back up but for removing someone from the blocked list" |
| 19 Dec | Audit page has filters: who, kind of change, and dates | |
| 19 Dec | A viewer can open a person's page, look only (replaced 24 Dec: viewers don't get People at all, task 135) | |
| 22 Dec | Someone rejected while on the Waiting screen goes to Login with "You've been logged out", like a removed person | |
| 22 Dec | When an admin sets a new password for a person, all of that person's logins end | |
| 22 Dec | Long lists (Audit, Requests) show the newest 50, then "Load more" | |
| 22 Dec | The Person page's buttons use v4's words: "Approve as Viewer", "Reject and block", "Make Admin", "Make Viewer", "Reset password", "Remove", "Approve again (as Viewer)" | |
| 22 Dec | "Recent changes" on the Person page is built, for admins only. Accepts clash 10 in `notes/work/tasks.md` | |
| 22 Dec | v4's "Invite person" button is left out | |

## 10. Tasks

#### 35. Audit records and "change and record together"

- **Build:** the Audit records table and one helper that saves a change and its audit record together or not at all. The database refuses to edit or delete an audit record.
- **Done when:** I force the audit save to fail → the change isn't saved either. Trying to change or delete an audit row in the database is refused.
- **From:** US-11, schema (Audit records), requirement 11
- **Note:** this is the audit half of "ACID used somewhere". All later changes use this helper.

#### 36. Approve a person

- **Build:** an admin approves a waiting person, who becomes a viewer. The audit records it with the person's username.
- **Done when:** after approval they can log in and see the viewer's dashboard. The audit shows who approved whom and when. A viewer calling the address directly is refused.
- **From:** US-09b

#### 37. Reject a person: the blocked list

- **Build:** an admin rejects a waiting person. Their username and email are then blocked from signing up.
- **Done when:** the rejected person logging in gets "wrong username or password". Signing up with that username, or a new username with that email → "This username or email is blocked". The audit records the rejection.
- **From:** US-09b, 18–19 Dec

#### 38. Remove from the blocked list

- **Build:** an admin removes someone from the blocked list. Their old sign-up is deleted.
- **Done when:** afterwards the same username and email can sign up again and wait for approval. The audit records it and still shows the earlier rejection.
- **From:** US-09b, 18 Dec

#### 39. Change a role, and the last admin

- **Build:** an admin makes a viewer an admin or an admin a viewer. There must always be one admin.
- **Done when:** the change is saved and in the audit. The only admin trying to become a viewer is refused.
- **From:** US-10

#### 40. Remove a person, and bring them back

- **Build:** removing sets the status to "removed" and ends all their logins at once. Their username and email stay taken. An admin can bring them back, always as a viewer.
- **Done when:** a logged-in person I remove can't open another page. Signing up with their username or email → "already taken". Brought back → they log in as a viewer. The only admin can't be removed. Their old audit records still show their username.
- **From:** US-10, 18 Dec

#### 41. An admin sets a new password

- **Build:** an admin sets a new password for a person. All of that person's logins end (22 Dec).
- **Done when:** the person logs in with the new password and the old one fails. The audit records that it was changed, never the password. The person's open logins end.
- **From:** US-09c (no "forgot password" page)

#### 42. People page and Person page

- **Build:** the People page with three lists (Waiting, People, Blocked), removed people marked "removed". Clicking a person opens their page with the buttons that fit their status: Approve, Reject, change role, new password, Remove, Bring back, Remove from blocked list. Final actions ask "Are you sure?". The Person page also lists "Recent changes" about that person from the audit, for admins only (22 Dec).
- **Done when:** I do each action from the Person page and the lists update. As a viewer I see both pages with no buttons.
- **From:** US-09b, US-10, 19 Dec, v5

#### 43. Audit page

- **Build:** the list of audit records with filters for who, kind of change and dates. Admins only, checked on the backend. No way to edit or delete.
- **Done when:** the changes from tasks 36–41 are all listed with who, what, when, old and new value. Each filter narrows the list. A viewer calling the audit address directly is refused.
- **From:** US-11, 19 Dec (filters), v5

## 11. Testing

### Automated

| Task | Tests |
|---|---|
| 35 | The audit save fails: no change. The change fails: no record. Changing or deleting a record in the database is refused |
| 36 | Approved as viewer and in the audit. A viewer is refused |
| 37 | Rejected can't log in. Same username, and new username with the same email: blocked |
| 38 | Can sign up again. The earlier rejection is still in the audit |
| 39 | Role changes both ways. The only admin is refused. Two at once: one admin is left |
| 40 | All logins end. Name and email stay taken. Comes back as a viewer. The only admin can't be removed |
| 41 | The new password works, the old one fails, and all their logins end. The audit has no password in it |
| 42 | The right buttons for each status. No buttons and no "Recent changes" for a viewer |
| 43 | Each filter narrows the list. A viewer is refused |

### By hand

Use two browsers: an admin, and a second person.

| Task | Do | See |
|---|---|---|
| 35 | In the database: `delete from audit_records;` | Refused |
| 36, 37 | Approve one person, reject another | The first gets in. The second sees "wrong username or password" and can't sign up again |
| 38 | Remove them from the blocked list | They can sign up again |
| 39 | Make a viewer an admin. Then try to demote the only admin | Works. Refused |
| 40 | Remove someone while they're using the dashboard | Their next click goes to Login |
| 41 | Set a new password | Only the new one works |
| 42 | Do each of these from the Person page. Look as a viewer | Lists update. No buttons |
| 43 | Open the audit and use each filter | Every action above is there, with who and when |

## 12. What I have to do

**Decisions:** none left for these tasks. My picks from 22 Dec are used here.

**Keys and credits:** none.

**Checks:** the "By hand" table.

**Be ready to explain in review:**

- What "both or neither" protects against: a change nobody can trace, or a record of something that never happened.
- Why the audit can't be edited even by admins: mistakes can't be hidden.
- Why people are marked removed and not deleted: their past actions stay readable.
- Why "who approved whom" is only in the audit: each fact in one place.
- Why there's always one admin: otherwise nobody can manage the gateway.
