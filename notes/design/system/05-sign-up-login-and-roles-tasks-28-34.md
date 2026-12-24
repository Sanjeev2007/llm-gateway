# Sign-up, login and roles (tasks 28–34)

> **Phase 1.** Written 22 Dec 2026 by AI from my notes. Requirements, stories and "Done when" lines are copied word for word.
> If this file and the [decisions log](../../log/02-decisions-log.md) disagree, the log wins.
> **Status:** built on the branch `pr-5-login-and-roles` (draft PR 5), not on `main` yet.
> All questions for these tasks are answered (22 Dec). The picks are in section 9.
>
> **Changed 24 Dec, built 25 Dec** ([file 11](11-phase-1-feedback-tasks-114-144.md)). This file describes the app as it was before. Where it differs, these points win:
> - Viewers don't get People (135)
> - Forms show what's invalid about a second after typing stops (129)
> - The look is v6 now, not v5 (125–128)
> - "Company" becomes "provider" everywhere (115, 116), and tables and columns get new names, listed in [07-schema-table-format](../07-schema-table-format.md) (118–123)
> - The backend files move into folders by type (114)

## 1. Goal

People sign up and log in. The first one is the admin, everyone else waits for approval. The backend checks who is asking on every dashboard address. The real dashboard's frame is there: sidebar, theme, 7 empty pages, pop-up messages and the "Are you sure?" box.

## 2. Scope

| In | Not in, and where it is |
|---|---|
| Sign up, log in, log out | Approving and rejecting people (tasks 36–38) |
| Logins that end after a day without use | Changing roles, removing people, new passwords (tasks 39–41) |
| One role check for every dashboard address | The People page (task 42) |
| Login, Sign-up and Waiting screens | What's on the 7 pages (tasks 42, 43, 53–66, 84–95) |
| The dashboard's frame, pop-up messages, the confirm box | "Forgot password" page (cut: an admin sets a new one) |

Flagged, not built: slowing down someone who guesses passwords. It's in none of my notes.

## 3. Requirements and user stories

### Requirements

| # | Feature | It must | Test |
|---|---|---|---|
| 9 | Sign up and login | Sign-up asks for a username, password and email. First account becomes admin. Others wait for approval and see nothing until then. Passwords are never stored as plain text | A new account can't open any page until approved |
| 10 | Roles | Admin does everything. Viewer only looks. The backend checks it, not just the screen. A removed person loses access straight away. The last admin can't step down or be removed | A viewer sends "create key" directly and gets refused. The only admin tries to become a viewer and gets refused |

How well it should work:

- Pop-up messages (toasts) go away by themselves, fading or sliding out. They never pile up on screen (20 Dec)
- **Safe:** passwords and keys are never stored or shown in plain form where they don't need to be

*Here for 10: the check itself. Changing roles, the last admin and removing someone: tasks 39 and 40.*

### User stories

#### US-09a: Sign up

**As a** new person, **I want** to sign up with a username, password and email, **so that** I can ask for access to the dashboard.

- **Given** nobody has an account yet, **when** the first person signs up, **then** they become the admin straight away.
- **Given** an admin exists, **when** someone else signs up, **then** they're marked "waiting for approval" and can't open any page except a "waiting" message.
- **Given** someone signs up, **when** their password is saved, **then** only a hash is stored, never the password.
- **[DBMS: candidate/alternate key]** **Given** a username or email already used, **when** someone signs up with it again, **then** it's refused with "already taken", even if two people try at the same moment.

#### US-09c: Log in

**As an** approved person, **I want** to log in with my username and password, **so that** I can use the dashboard.

- **Given** the right username and password, **when** I log in, **then** I see the dashboard for my role.
- **Given** a wrong password, **when** I log in, **then** I see "wrong username or password", without saying which one was wrong.
- **Given** I forgot my password, **when** I ask an admin, **then** the admin can set a new one for me (no "forgot password" page for now).

*An admin setting a new password is task 41.*

- **US-10** **Given** I'm a viewer, **when** I send "create key" or any other change straight to the backend, **then** I'm refused. The backend checks, not just the screen.
- **US-NF1** **Given** two copies running side by side, **when** someone logs in to one with an account from the other, **then** it fails.

## 4. How it works

### Getting in

```mermaid
flowchart TD
    L[Login page] -->|Sign up link| S[Sign-up page]
    S -->|first person ever| M[Dashboard, as admin]
    S -->|everyone else| W[Waiting screen]
    W -->|Log out| L
    L -->|right details, approved| M2[Dashboard for their role]
    L -->|still waiting| L1[Stays here: Your account is still waiting for approval]
    L -->|wrong, rejected or removed| L2[Stays here: wrong username or password]
```

### Sign up

1. The person types a username, password and email.
2. On the blocked list? "This username or email is blocked" (from task 37).
3. Already used? "already taken". The database refuses duplicates, so two people at the same moment can't both get it.
4. The password is stored as a hash: a one-way scramble (Argon2) that can be checked but not read back.
5. Nobody has an account yet → approved admin. Otherwise → waiting. Two "first" people at the same moment: only one becomes the admin.

"Raj" and "raj" are the same username. The same goes for emails. A password needs at least 8 characters.

### Log in and stay logged in

1. The backend checks the username and the hash.
2. It makes a login row and gives the browser a cookie that the page's own code can't read.
3. Every request from the dashboard brings the cookie. The backend finds the login and updates "last used".
4. More than a day since last use: the login is refused, and the person sees Login with "You've been logged out".
5. Log out deletes that one login. Other devices stay logged in.

### The role check

Every dashboard address goes through one check, in this order:

```mermaid
flowchart LR
    A[Request] --> B{Logged in?} -->|no| X1[401]
    B -->|yes| C{Approved?} -->|no| X2[403]
    C -->|yes| D{Admin needed?} -->|no| OK[Go on]
    D -->|yes, and is admin| OK
    D -->|yes, but viewer| X3[403]
```

An address without the check can't be added by accident: a test lists every dashboard address and tries each with no login.

| Who | Can do |
|---|---|
| Not logged in | Sign up, log in |
| Waiting | See the Waiting screen, log out |
| Viewer | See everything except the audit, and from task 135 also not People. Change nothing |
| Admin | Everything |

## 5. Data

### `people`

| Column | What it holds |
|---|---|
| `username` | Primary key. Can't be changed. Stays taken, even after removal |
| `email` | Unique. Stays taken, even after removal |
| `password` | The hash, never the password |
| `role` | admin or viewer |
| `status` | waiting, approved, rejected or removed |
| `signed_up_at` | When they signed up |

### `logins`

| Column | What it holds |
|---|---|
| `id` | Primary key |
| `person` | Must exist |
| `logged_in_at` | When they logged in |
| `last_used_at` | When they last used the dashboard. The login ends a day after this |

One person can have several logins, one per device. What identifies a login in the cookie is random and can't be guessed.

## 6. API

Exact addresses are chosen when building. Errors have the same shape as for apps, without a request ID: `{ "error": { "type": "…", "message": "…" } }`.

| Action | In | Out | Errors |
|---|---|---|---|
| Sign up | username, password, email | The person's status and role, and a login | 400 something missing, or a password under 8 characters; 409 "already taken"; 403 "This username or email is blocked" |
| Log in | username, password | Username and role, and a login | 401 "wrong username or password"; 403 "Your account is still waiting for approval" |
| Log out | | Done | |
| Who am I | | Username, role, status, company name | 401 |

For every dashboard address:

| Code | Meaning |
|---|---|
| 400 | Something in the request is wrong or missing |
| 401 | Not logged in, or the login ended |
| 403 | Logged in, but not allowed |
| 409 | Clashes with something: "already taken", "app name already taken" |

`/health` stays open without a login, so the operator can check the gateway.

## 7. UI

The look is v5 (`notes/ui/ui-prototype-v5.html`): Inter font, Geist Mono only for the key box and for prompts and replies, pure black dark theme, green for buttons and healthy states. Buttons and boxes have 8px corners, tables sit in their own thin box inside a card, and rows have two lines (name, then ID, key or email under it). Built with ui-sdk. Dark by default, with a toggle.

### Login page

| Part | Text |
|---|---|
| Fields | Username, Password |
| Button | Log in |
| Link | Sign up |
| Logged out by the gateway | You've been logged out |
| Wrong password, or a rejected or removed person | wrong username or password |
| Still waiting | Your account is still waiting for approval |

### Sign-up page

| Part | Text |
|---|---|
| Fields | Username, Password, Email |
| Button | Sign up |
| Link | Already have an account? Log in |
| Username or email used | already taken |
| On the blocked list | This username or email is blocked |

### Waiting screen

A message that they're waiting for approval, and **Log out**. No other page opens. The screen checks their status every few seconds ("Who am I"). Once an admin approves them, the dashboard opens by itself. If the check can't reach the gateway, it stays on the Waiting screen and tries again.

### Dashboard frame

- **Sidebar, on the left of every page:** the logo with "LLM Gateway" and the company name. Then Live map, Usage, Requests, Apps, Companies, People, Audit. At the bottom: who I am and my role, "Light theme" or "Dark theme", and **Log out**.
- **Viewers don't see Audit.** If they type its address: "Only admins can see the audit". **From task 135** the same goes for People.
- **Top of the page:** where I am, like "Apps / Survey chat".
- **Landing page:** the Live map. Since 23 Dec it's a small real one (part of task 91): my own apps, the gateway and the three companies, with the requests of the last hour, as of when the page was opened. It replaced the preview with made-up numbers (22 Dec). Tasks 91–94 add the rest in Phase 2.
- v5's "Running · 184 req/min" line needs live numbers. It comes with the live map (task 92).
- The task 4 status page goes away.

### Shared pieces

| Piece | How it behaves |
|---|---|
| Pop-up message | Shows what was done, then fades by itself. A new one replaces the old one, so they never pile up |
| "Are you sure?" box | Says what will happen. **Confirm** does it. **Cancel** closes it and nothing happens |

The box comes before: delete app, cancel key, remove developer, reject a sign-up, remove a person, mark a company down, remove from the blocked list. Not before marking a company back up.

### States

| State | What shows |
|---|---|
| Loading | v5's grey loading look. The button can't be pressed twice while waiting |
| Error, gateway not reachable | **Can't reach the gateway**, "The dashboard couldn't load this page. Requests from apps may still be working. Check that the gateway is running, then try again.", **Try again** |
| Empty | Each page has its own, in its own file. The Live map and Apps: "No apps yet". Usage: "No usage yet" |

Task 99 checks these states on every page (Phase 2).

## 8. Failures and edge cases

| What happens | Result |
|---|---|
| Two people sign up first at the same moment | One admin, one waiting |
| Two people take one username at the same moment | One gets it, the other sees "already taken" |
| A rejected or removed person logs in | "wrong username or password", so they can't tell |
| Removed while using the dashboard | The next click sends them to Login with "You've been logged out" |
| Logged in on two devices, logs out on one | The other still works |
| Rejected while on the Waiting screen | Their login ends, and the next check sends them to Login with "You've been logged out" |
| Gateway restarted | Logins still work, because they're in the database |
| An account from another copy of the gateway | Fails: each copy has its own database |
| A viewer changes the page to show admin buttons | The backend still refuses |

## 9. Decisions that apply

A blank "Why" means none was recorded.

| Date | Decision | Why |
|---|---|---|
| 17 Dec | Scope cut to 18 features + a demo app. Admin approves new sign-ups | To create some slack |
| 17 Dec | Only the admin creates an app's gateway key and sends it to the developer. Two roles stay | Keeps roles, control and access intact |
| 17 Dec | Only admins see the audit. Removed people lose access straight away | |
| 17 Dec | There must always be at least one admin | Otherwise nobody can manage the gateway |
| 17 Dec | Removing a person logs them out straight away | |
| 17 Dec | Sign-up also asks for an email, so budget alerts can be sent to admins | |
| 18 Dec | The blocked list blocks the email as well as the username | Otherwise a rejected person could sign up again under a new name with the same email |
| 18 Dec | A dashboard login ends after a day without use, counted from when they last used it | Not logged out in the middle of work |
| 18 Dec | A removed person isn't deleted: their status becomes "removed" (a 4th status), so the audit still shows their username | Their past actions stay readable |
| 18 Dec | A removed person's username and email stay taken: signing up with either is refused | |
| 19 Dec | Usernames can't be changed once signed up | Username can be the primary key of People |
| 19 Dec | One person can stay logged in on several devices at once | |
| 19 Dec | People and Audit are two separate pages in the menu | |
| 19 Dec | A viewer doesn't see admin buttons at all (hidden, not greyed out) | |
| 19 Dec | Pages: admin has Usage, Requests, Apps, People, Audit, Live map. A viewer has the same without Audit, and People is look-only (replaced 24 Dec: a viewer has no People either, task 135) | Matches "a viewer can look at everything except the audit" |
| 19 Dec | Admins and viewers both land on the Live map after logging in | |
| 19 Dec | Every final action (delete app, cancel key, remove developer, reject a sign-up, remove a person, mark a company down) first shows an "Are you sure?" box saying what will happen, with Confirm and Cancel | |
| 19 Dec | A rejected or removed person who tries to log in sees "wrong username or password", the same as a wrong password | |
| 19 Dec | Someone not logged in always sees the Login page first, with a "Sign up" link | |
| 19 Dec | After signing up (not the first person), they go straight to the "waiting for approval" screen, with a Log out button | |
| 19 Dec | Someone logged out by the gateway (a day without use, or removed) sees the Login page with a "You've been logged out" line | |
| 19 Dec | Sign-up with a blocked username or email says "This username or email is blocked" | |
| 19 Dec | Sign-up page has "Already have an account? Log in" linking back to Login | |
| 19 Dec | A person still waiting for approval who logs in stays on Login, which says "Your account is still waiting for approval" | |
| 19 Dec | Menu is a sidebar on the left of every page. Order: Live map, Usage, Requests, Apps, Companies, People, Audit (viewers: no Audit). Log out sits at the bottom of the sidebar, nowhere else | "put the log out in the bottom of the menu if its a sidebar" |
| 19 Dec | "Are you sure?" also before Remove from blocked list, but not before marking a company back up | "not for company back up but for removing someone from the blocked list" |
| 20 Dec | Dashboard theme: light and dark, with a toggle in the sidebar | |
| 20 Dec | Use ui-sdk (ui-sdk.dev, Vercel's React component library) for the dashboard. In the prototype only a few parts are real ui-sdk (selects, the Usage metric pick, the New app dialog, toasts, the theme switch), loaded from a CDN with no build step; the rest stays plain HTML. If the CDN can't load, plain controls show instead | I want to see how it looks in the prototype without much prototype work. ui-sdk is React-only, which fits the real React + Vite dashboard |
| 20 Dec | Trying in the prototype, not final: dark by default, light/dark toggle kept | |
| 20 Dec | **UI design locked: v4 (`notes/ui/ui-prototype-v4.html`) is the final design.** The "trying in the prototype" picks that v4 shows are now final: pure black, green option C, one colour per app on Usage, green/red KPI trend lines, research-based layout. Font settled the same day: Geist | "i wanna lock in v4 as the final design" |
| 20 Dec | In the real app, pop-up messages (toasts) disappear by themselves, fading or sliding away. Not done in the prototype | Persistent ones pile up |
| 20 Dec | Font for the real app: Geist, with Geist Mono for IDs, keys and figures (was "only for the prototype") | |
| 22 Dec | The status page from task 4 goes away when the real dashboard arrives (task 33) | |
| 22 Dec | A dashboard login travels in a cookie that the page's own code can't read. Closes gap G11 |  |
| 22 Dec | `/health` stays open without a login |  |
| 22 Dec | The dashboard's error codes: 400 something wrong or missing, 401 not logged in, 403 not allowed, 409 already taken |  |
| 22 Dec | A password needs at least 8 characters |  |
| 22 Dec | Capitals don't count in usernames and emails: "Raj" and "raj" are the same |  |
| 22 Dec | Passwords are hashed with Argon2 |  |
| 22 Dec | The Waiting screen checks by itself every few seconds, and lets the person in once an admin approves them |  |
| 22 Dec | Until the real Live map is built (tasks 91 to 95), its page shows v4's Live map with the prototype's made-up numbers, and everyone lands on it after logging in | "its just there to show what itll look like" |
| 22 Dec | That preview has a small label, like "Preview: example numbers" |  |
| 23 Dec | A small real Live map replaces the preview (part of task 91), and a small real Usage page the empty one (part of tasks 83 and 85) | "this is something basic why isnt this in phase 1", "the usage tab earlier was just blank" |
| 23 Dec | On a wide window the pages are centred beside the sidebar, at the same width as before | "everything is not alligned properly its to the left" |
| 22 Dec | A viewer who types the Audit page's address sees "Only admins can see the audit" |  |
| 22 Dec | Someone rejected while on the Waiting screen goes to Login with "You've been logged out", like a removed person | |
| 22 Dec | **UI design locked: v5 (`notes/ui/ui-prototype-v5.html`) is the final design. Replaces v4.** Font Inter instead of Geist, 8px corners on buttons and boxes, tables in a thin box inside a card, two-line rows. Green buttons and dark by default stay (replaced 24 Dec: v6 is final, tasks 125–128) | |

## 10. Tasks

#### 28. People table and sign-up

- **Build:** the People table and a sign-up address taking a username, password and email. The first account becomes an approved admin; everyone after is "waiting". Passwords are stored as a hash.
- **Done when:** first sign-up → admin. Second → waiting. A username or email already used → "already taken", even when two people try at the same moment. No password is readable in the database.
- **From:** US-09a, schema (People)

#### 29. Login

- **Build:** the Logins table and a login address. A person can be logged in on several devices at once.
- **Done when:** the right details → logged in. A wrong password → "wrong username or password". A waiting person → "Your account is still waiting for approval". Logged in on two browsers → both work.
- **From:** US-09c, 19 Dec

#### 30. Log out, and logins that end

- **Build:** log out. A login ends one day after it was last used.
- **Done when:** after logging out, the old login is refused. A login I age by more than a day in the database is refused. One used an hour ago still works.
- **From:** 18 Dec (a day without use), US-09c

#### 31. Role check on the backend

- **Build:** one check that every dashboard address uses: logged in? approved? admin where needed?
- **Done when:** with no login, every dashboard address refuses me. As a viewer, I call an admin-only address directly → refused.
- **Note:** Northwind's mode address (task 15) becomes admin-only here (22 Dec). Task 60 adds the audit record.
- **From:** US-10

#### 32. Login, Sign-up and Waiting screens

- **Build:** the three screens with their messages and links: "Sign up" and "Already have an account? Log in", the waiting message with Log out, and "This username or email is blocked" (it shows once task 37 exists). The Waiting screen checks every few seconds and lets the person in once they're approved (22 Dec).
- **Done when:** someone not logged in always lands on Login. The first person signs up and goes straight in. The second lands on the Waiting screen and can't open any other page. I approve someone on the Waiting screen → the dashboard opens for them without reloading.
- **From:** US-09a, US-09c, 19 Dec (screens)
- **Note:** "blocked" can only happen once task 37 exists.

#### 33. Dashboard shell

- **Build:** the left sidebar in the order Live map, Usage, Requests, Apps, Companies, People, Audit, with Log out at the bottom, the light/dark toggle, v5's colours and Inter font. Each page is an empty placeholder for now, except the Live map: it shows v5's map with the prototype's made-up numbers and a small label, "Preview: example numbers", and everyone lands on it (22 Dec). Viewers don't get Audit.
- **Done when:** as an admin I can click through all 7 pages; as a viewer I see 6 and typing the Audit address doesn't show it. Log out works. A login that the gateway ended sends me to Login with "You've been logged out". After logging in I land on the Live map preview, with its label.
- **From:** 19 Dec (menu, landing page), v5, 20 Dec (theme), 22 Dec (font)
- **Note:** the task 4 page is removed here (22 Dec).

#### 34. Shared pieces: pop-up messages and the "Are you sure?" box

- **Build:** pop-up messages that fade away by themselves and never pile up, and one confirm box that says what will happen, with Confirm and Cancel.
- **Done when:** on a test page, three messages in a row each fade by themselves. The confirm box runs the action only on Confirm.
- **From:** 20 Dec (toasts), 19 Dec (confirm box)

## 11. Testing

### Automated

| Task | Tests |
|---|---|
| 28 | First is admin, second is waiting. Taken username and email. Two at the same moment, also for "first". No readable password in the database |
| 29 | Right details, wrong password, unknown username (same message), waiting. Two logins at once |
| 30 | A logged-out login is refused. More than a day old: refused. An hour old: works, and "last used" moves |
| 31 | Every dashboard address with no login: refused. As waiting: refused. As a viewer on an admin address: refused |
| 32 | The three screens with each message and link. Approved while on the Waiting screen: the dashboard opens without reloading |
| 33 | 7 pages for an admin, 6 for a viewer. Audit address as a viewer. The logged-out line. Landing on the Live map preview, with its label |
| 34 | Three messages fade and don't pile up. The box acts only on Confirm |

### By hand

| Task | Do | See |
|---|---|---|
| 28 | Sign up twice with different names, then with a used one. Look in `people` | Admin, waiting, "already taken", no readable password |
| 29 | Log in with right and wrong details, in two browsers | Works in both. One message for anything wrong |
| 30 | Log out and go back. Make a login 2 days old in the database | Login page both times |
| 31 | Call an admin address with a viewer's login | 403 |
| 32 | Go through sign-up as the first and the second person | In at once; Waiting screen. Approve them: the dashboard opens by itself |
| 33 | Click through all pages as admin, then as viewer | 7 pages; 6 pages |
| 34 | On the test page, press for three messages, then open the box | They fade. Only Confirm acts |

## 12. What I have to do

**Decisions:** none left for these tasks. My picks from 22 Dec are used here.

**Keys and credits:** none.

**Checks:** the "By hand" table. Try it with two browsers, one as admin and one as viewer.

**Be ready to explain in review:**

- Hash or encrypt: passwords are hashed because nobody ever needs to read them. Gateway keys are encrypted because an admin does.
- Why the backend checks roles and not just the screen: anyone can call the backend directly.
- Why logins are rows in the database: removing a person can end them all at once.
- Why the first person becomes admin: someone has to approve the others.
- Why "already taken" is a database rule: two people at the same moment.
