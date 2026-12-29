# User stories and acceptance criteria (reviewed 18 Dec 2026)

> **Reviewed by me on 18 Dec. Updated 19 Dec** to match the 18 Dec decisions: locked keys (US-04a, new US-04d), carry-over budgets (US-06a), deleting an app (US-04b, US-06a, US-07), blocked email (US-09b), companies found down in the audit (US-11), fake provider on the live map (US-21). Later on 19 Dec: answers to the new questions (keys on the app page, deleted apps, 3-month alert, alert emails in US-20, fake provider always on the map) and a new US-04e for app developers. Later still on 19 Dec: audit details in US-11, the Companies page in US-08a and US-08b, and no new key when an app is deleted (US-07). Lines changed on 19 Dec are marked. A few questions at the bottom are still open. Written by AI from [[notes/design/03-requirements|03-requirements]], [[notes/design/01-scope|01-scope]] and the decisions in [[notes/log/02-decisions-log|02-decisions-log]].
> **Changed 24 Dec** after the Phase 1 review: unblock, developers on no app, names in the audit, People for viewers, searching messages, the Live map. Each line says so. Where it says "company" for OpenAI or Anthropic, read "provider". New stories (US-22 to US-24) are in [file 11](system/11-phase-1-feedback-tasks-114-144.md), and US-25 to US-27 (25 Dec) in [file 12](system/12-what-my-test-found-tasks-145-155.md).
> **?** = AI wasn't sure. Listed again in "Questions for me" at the bottom.
> **[DBMS]** = added 18 Dec for the DBMS topics in [[notes/design/03-requirements|03-requirements]]. They make sure the database prevents problems. Only topics you can see from the outside are here. Keys, functional dependencies, normalization and ER mapping go in the table design.

## The format

**Story:** As a [who], I want [what], so that [why].
**Acceptance criteria:** Given [situation], when [action], then [result].

- The story says who needs it and why. The criteria say exactly when it counts as done.
- Each "Given / When / Then" is written so it can become a test later.
- Story numbers match the feature numbers in the scope (US-06 = feature 6). Big features have more than one story (US-06a, US-06b).

## Who's who

| Who | Meaning |
|---|---|
| **Admin** | Manages the gateway on the dashboard: apps, keys, budgets, people, the outage switch. The first account is the admin |
| **Viewer** | An approved person who can look at everything except the audit, but change nothing |
| **New person** | Has signed up and is waiting for an admin to approve them |
| **App developer** | Builds an app that calls the gateway instead of OpenAI or Anthropic |
| **App user** | Uses that app, e.g. someone filling in the survey chat. Never sees the gateway |
| **Operator** | Whoever installs and runs the gateway for a company, using the settings file |

---

# Phase 1: it works and it's controlled

## US-01 One endpoint all apps call

**As an** app developer, **I want** one address that all our apps send AI requests to, **so that** no app has to talk to OpenAI or Anthropic directly.

- **Given** two apps with working gateway keys, **when** both send a request to the same gateway address, **then** both get the AI's reply.
- **Given** an app that used to call OpenAI, **when** its developer changes only the address and the key to the gateway's, **then** the app works without other code changes.
- **Given** a request with no model or no message, **when** it reaches the gateway, **then** the app gets a "bad request" error saying what's missing, and nothing is sent to a company.

## US-02 OpenAI and Anthropic support

**As an** app developer, **I want** to send the same request format whichever company answers, **so that** switching company doesn't mean rewriting my app.

- **Given** a request that works with an OpenAI model, **when** I change only the model name to an Anthropic model, **then** I get a reply in the same format.
- **Given** any request, **when** the gateway receives it, **then** the model name decides the company: an OpenAI model goes to OpenAI, an Anthropic model to Anthropic, `northwind-1` to the fake provider. The model is always required (US-01). *(Changed 20 Dec: was "a request that doesn't name a company goes to OpenAI". From task 111 on, a request without a model uses the app's default model, US-33.)*
- **Given** a request that asks for Anthropic, **when** that app has Anthropic budget left, **then** Anthropic answers.
- **Given** a request that doesn't ask for a long reply, **when** the gateway sends it on, **then** it asks the company for a short reply.

## US-03 Real provider keys hidden on the server

**As an** admin, **I want** the real OpenAI and Anthropic keys to stay on the server, **so that** a leak from an app or the dashboard can't spend our company credit.

- **Given** the real keys are in `.env`, **when** I search the gateway's replies, request log, server logs and browser traffic, **then** no real key appears in full.
- **Given** any person, admin or viewer, **when** they open any dashboard page, **then** they can't see a real key.

## US-04 A gateway key for each app

**US-04a: Create a key**
**As an** admin, **I want** to create a gateway key for an app, **so that** I can give its developer access without giving out our real company keys.

- **Given** I'm an admin and an app has no working key, **when** I create a key, **then** the full key is shown and I can copy it.
- **Given** a key has been created, **when** I look in the database, **then** the key is stored locked (encrypted) with a secret kept in `.env`, not readable as it is, and not as a hash. *(Changed 19 Dec: was "only a hash is stored". Decided 18 Dec.)*
- **Given** an app already has a working key, **when** I try to create another, **then** I'm told to cancel the old one first (one working key per app).
- **Given** I'm a viewer, **when** I try to create a key, even by calling the backend directly, **then** I'm refused.

**US-04d: See or find an app's key** *(added 19 Dec, from the 18 Dec decisions)*
**As an** admin, **I want** to see an app's key whenever I need it, **so that** I can send it to a developer who joins the app later, without making a new key.

- **Given** an app has a working key, **when** I open the app's page, **then** the key is hidden until I click to see it. *(Decided 19 Dec.)*
- **Given** an app has a working key, **when** I click to see it, at any time after it was made, **then** I see the full key. *(Replaces "shown once", 18 Dec.)*
- **Given** I'm an admin, **when** I type any part of a key and press Enter, **then** I see the keys that contain it. Nothing shows while I'm still typing.
- **Given** I click to see a key, or it comes up in a search, **when** it's shown, **then** an audit record saves who looked and when, with the app and when that key was made, never the key itself. Each key shown in the search results counts as a look. *(Changed 22 Dec: the results show the app with a "key match" mark, not the full key. A match still counts as a look.)*
- **Given** a key has been looked at, **when** another admin opens it, **then** they see when it was last looked at and by whom (read from the audit).
- **Given** I'm a viewer, **when** I open an app's page, **then** I see only the start of its key (like `gw_8f3k…`), never the full key. *(Decided 19 Dec.)*
- **Given** I'm a viewer, **when** I try to see a full key or search keys, even by calling the backend directly, **then** I'm refused.

**US-04e: An app's developers** *(added 19 Dec, from the 18 and 19 Dec decisions)*
**As an** admin, **I want** to record who develops each app, and add or remove them, **so that** I know who has the app's key, and a developer who leaves can't keep using it.

- **Given** I'm an admin adding an app, **when** I save it without at least one developer (name and email), **then** it's refused. *(Decided 18 Dec, confirmed 19 Dec.)*
- **Given** I'm an admin, **when** I add a developer to an app by typing their name and email, **then** they're listed on the app, and the audit records it. *(Changed 24 Dec: the audit points at the developer and shows today's name and email, was "as they were at the time". Built in task 123.)*
- **Given** I open an app, **when** I look at its developers, **then** I see only the ones working on it now. When each was added or removed is read from the audit.
- **[DBMS: candidate/alternate key]** **Given** the email I type already belongs to a developer (for example on another app), **when** I save, **then** that same developer is linked to this app, not saved a second time. Two developers can never have the same email. *(Decided 19 Dec.)*
- **Given** the email I type belongs to a developer saved under a different name, **when** I save, **then** their name changes to the one I typed, and the audit records it. *(Decided 19 Dec.)*
- **Given** a developer joins an app that already has a working key, **when** they need the key, **then** I can click to see it (US-04d) and send it to them myself.
- **[DBMS: update anomaly]** **Given** a developer works on several apps, **when** I change their email, **then** it's changed in one place and every app shows the new email.
- **Given** a developer leaves or I remove them from an app, **when** it saves, **then** that app's key is cancelled, a new key is made straight away, and the audit records the removal.
- **Given** a new key was made after a developer left, **when** I send it to the app's remaining developers, **then** the app works again only once they put the new key in. Until then its requests are refused (US-04b). The gateway doesn't send the key itself.
- **Given** I remove an app's only developer, **when** it saves, **then** the old key is still cancelled and a new one made. The app and its new key stay unused until an admin adds a new developer and sends them the key, or the app is deleted. *(Changed 19 Dec: a new developer can be added later.)*
- **Given** a developer is now on no apps, **when** they're removed from their last app, **then** they stay in the database, on no app, and adding their email to an app again uses the same developer. *(Changed 24 Dec: was "dropped from the developer list". Built in task 117.)*
- **Given** I'm a viewer, **when** I try to add, remove or change a developer, even by calling the backend directly, **then** I'm refused.

**US-04b: Cancel a leaked or lost key**
**As an** admin, **I want** to cancel a key straight away, **so that** a leaked key stops working before anyone can use it.

- **Given** a working key, **when** I cancel it, **then** the next request with that key is refused with "key cancelled".
- **Given** an app with a working key, **when** an admin deletes the app (US-07), **then** its key is cancelled too, and the app's next request is refused with "app deleted". *(Added 19 Dec. Key cancelled: decided 18 Dec. Reason "app deleted": decided 19 Dec.)*
- **Given** a cancelled key, **when** I open the app's keys, **then** it's still listed, marked cancelled, with who cancelled it and when.
- **Given** I cancelled an app's key, **when** I create a new one, **then** only the new key works.
- **[DBMS: delete anomaly]** **Given** a cancelled key with past requests, **when** I open those requests, **then** they still show which app and key sent them.

**US-04c: Wrong key**
**As an** app developer, **I want** a clear error when my key is wrong, **so that** I can tell a key problem from an AI problem.

- **Given** a request with a missing or made-up key, **when** it reaches the gateway, **then** it's refused with "invalid key", before any limit or budget check.

## US-05 Cost per request

**As an** admin, **I want** each request's cost worked out from its tokens and the model's price, **so that** I know what every app is spending.

- **Given** a reply with known tokens in and out, **when** the cost is saved, **then** it matches (tokens in × input price) + (tokens out × output price), worked out by hand.
- **Given** a request that costs $0.0002, **when** it's saved, **then** it's stored with all its decimals, not as $0. It's only rounded when shown on screen.
- **Given** the operator chose the demo price list in the settings file, **when** a request finishes, **then** the demo cost counts towards the budget, and the request shows both the demo cost and the real cost.
- **Given** the demo price list is in use, **when** anyone opens the dashboard, **then** it says "Demo prices".
- **Given** the gateway is running, **when** anyone looks on the dashboard, **then** there's no way to switch price list (only the operator can, in the settings file, before starting).

## US-06 Budget per app for each company (ACID)

**US-06a: Set a budget**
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

**US-06b: Blocked when it runs out**
**As an** admin, **I want** an app to be blocked from a company once its budget there is spent, **so that** spending never goes over the limit I set.

- **Given** an app has no OpenAI budget left, **when** it sends an OpenAI request, **then** it gets "over budget for OpenAI", the request is not sent, and it's told it can choose Anthropic.
- **Given** an app has no budget at all at Anthropic, or $0 a month and nothing left, **when** it sends an Anthropic request, **then** it gets "no budget for Anthropic" and the request is not sent. *(Added 22 Dec.)*
- **Given** one app is over budget, **when** another app sends a request, **then** the other app isn't affected.
- **Given** an app has money left for exactly one request, **when** two requests arrive at the same moment, **then** exactly one passes and the other is refused (the check and the reserve are one step in the database).

**US-06c: Reserve, then charge the real cost**
**As an** admin, **I want** money reserved before a request is sent and the real cost charged after, **so that** the budget is always right even while replies are still coming.

- **Given** a request passes the budget check, **when** it's sent to the company, **then** the expected cost is reserved from the app's budget.
- **Given** a reply is complete, **when** the real cost is known, **then** the real cost is charged and the rest of the reserved money is released.
- **Given** a reply stopped halfway, **when** it's given up on, **then** it's charged at an estimate from the words received.
- **Given** the gateway crashed with requests still marked "started", **when** it restarts, **then** their reserved money is released and they're marked "failed", so the money isn't released twice.
- **[DBMS: ACID, insert/update anomaly]** **Given** an app's spending shown on the dashboard, **when** I add up the charged and reserved amounts in its request log by hand, **then** they match exactly.
- **[DBMS: ACID]** **Given** the gateway crashes in the middle of charging a request, **when** it restarts, **then** either the whole charge is saved or none of it, never half.

## US-07 Log of every request

**As an** admin, **I want** every request saved, including blocked and failed ones, **so that** I can see exactly what happened to any request.

- **Given** 10 requests (some fine, some blocked, some failed), **when** I look at the request log, **then** there are 10 rows.
- **Given** a request comes in, **when** it gets its ID, **then** the ID looks like `app1_20261217_163045_8f3k` (app, date, time, random part).
- **Given** a request is about to be sent to a company, **when** it's saved, **then** its status is "started". It changes to "done" or "failed" when the reply is saved.
- **Given** a finished request, **when** I open it, **then** I see its ID, app, company, model, status, tokens, cost, time taken, and the full prompt and reply.
- **[DBMS: foreign key]** **Given** an app or key that doesn't exist, **when** something tries to save a request for it, **then** the database refuses it.
- **[DBMS: update anomaly]** **Given** an admin renames an app, **when** I open its old requests, the usage page and the audit, **then** they all show the new name, because the name is stored in one place. Only the old request IDs keep the old name, since an ID never changes. *(Changed 19 Dec: renaming was confirmed on 18 Dec, so the "?" is gone.)*

**Deleting an app** *(added 19 Dec, from the 18 Dec decisions)*

- **Given** I'm an admin, **when** I delete an app, **then** it isn't removed: it's kept and marked deleted, and the audit records it.
- **[DBMS: delete anomaly]** **Given** a deleted app with past requests, **when** I open those requests, **then** they still show the app's name and that it was deleted.
- **Given** I delete an app, **when** the delete saves, **then** its key is cancelled (US-04b) and its budgets stop topping up (US-06a).
- **[DBMS: candidate/alternate key]** **Given** an app was deleted, **when** someone adds a new app with its name, or with any old name it had before a rename, **then** it's refused with "app name already taken". An app's names stay taken for good.
- **Given** an app has been deleted, **when** anyone looks for a way to bring it back, **then** there is none: deleting is final. *(Decided 19 Dec.)*
- **Given** I delete an app, **when** the delete saves, **then** its developers are taken off it. A developer who is now on no apps stays in the database (US-04e). *(Decided 19 Dec, changed 24 Dec. Built in task 117.)*
- **Given** I delete an app, **when** its developers are taken off it, **then** no new key is made: only the old key is cancelled. This is not like removing a developer (US-04e). *(Added 19 Dec, from the 18 Dec answer "Deleted app's key and budget: key cancelled, top-up stops", the 18 Dec answer that the new key "stays there until the app is removed", and the 19 Dec decision that a deleted app's page shows "its cancelled key".)*
- **Given** an app has been deleted, **when** I open the Apps page, **then** it's still listed, marked deleted. *(Decided 19 Dec.)*
- **Given** an app has been deleted, **when** I open the Usage page (US-17), **then** its past spending still counts in the totals. *(Decided 19 Dec.)*
- **Given** an app has been deleted, **when** I open the live map (US-21), **then** it isn't shown. *(Decided 19 Dec.)*
- **Given** I'm a viewer, **when** I try to delete an app, even by calling the backend directly, **then** I'm refused.

## US-08 Fake provider and the outage switch

**US-08a: Fake provider**
**As an** app developer testing the gateway, **I want** a fake company that misbehaves on command, **so that** I can test every failure without spending real credit.

- **Given** the fake provider is set to a mode (normal, slow, never starts, stops halfway, error, "too many requests", "out of money", "written wrong"), **when** a request goes to it, **then** it behaves that way. *(Changed 20 Dec: "out of money" and "written wrong" added, so every line of US-13 can be tested on it.)*
- **Given** any request to the fake provider, **when** it's done, **then** it costs no real money. It has a pretend price in the price lists, and each app has a Northwind AI budget, so every budget rule can be tested on it. *(Changed 20 Dec: was "it costs nothing".)*
- **Given** the fake provider, **when** the gateway calls it, **then** it's called the same way as OpenAI and Anthropic, so tests use the real path.
- **Given** I'm an admin, **when** I open the Companies page on the dashboard, **then** the fake provider has its own box, where I pick a mode and press Save. *(Added 19 Dec, from the 19 Dec decisions "The admin sets the fake provider's mode on the dashboard" and "The Companies page has two boxes".)*
- **Given** I change the fake provider's mode, **when** I press Save, **then** the change goes in the audit. *(Added 19 Dec, from the 19 Dec decision "pick a mode, then press Save; the change goes in the audit".)*
- **Given** I'm a viewer, **when** I open the Companies page, **then** I see the fake provider's mode, but no buttons. *(Added 19 Dec, from the 19 Dec decision "Viewers see it without buttons".)*
- **Given** the fake provider is set to any mode, **when** the gateway restarts, **then** the mode isn't kept and it goes back to answering normally. *(Added 19 Dec, from the 18 Dec decisions "The fake provider's mode isn't kept: after a restart it goes back to its default mode" and "The fake provider's default mode, after a restart, is to answer normally".)*

**US-08b: Outage switch**
**As an** admin, **I want** a switch that makes the gateway treat a real company as down, **so that** when a company is having problems, every request goes straight to the other one without waiting for timeouts.

- **Given** I'm an admin, **when** I mark OpenAI as down on the dashboard's Companies page (or on the live map, US-21), **then** the next OpenAI request goes to the real Anthropic. *(Changed 19 Dec: was "on the dashboard". Companies page: decided 19 Dec.)*
- **Given** I'm an admin, **when** I open the Companies page, **then** it has two boxes: OpenAI and Anthropic, each up or down with Mark down / Mark up, and the fake provider's mode (US-08a). *(Added 19 Dec, from the 19 Dec decisions "The outage switch has its own page, Companies" and "The Companies page has two boxes".)*
- **Given** I'm an admin, **when** I open the switch, **then** it lists only the real companies (OpenAI and Anthropic), not the fake provider. The fake provider is only for testing and the demo, and has its own modes (US-08a).
- **Given** OpenAI is marked down, **when** I mark it up again, **then** the next OpenAI request goes to OpenAI.
- **Given** I'm a viewer, **when** I try to use the switch, **then** I'm refused.
- **Given** I'm a viewer, **when** I open the Companies page, **then** I see whether OpenAI and Anthropic are up or down, but no buttons. *(Added 19 Dec, from the 19 Dec decision "Viewers see it without buttons".)*
- **Given** anyone uses the switch, **when** it's turned on or off, **then** the audit records who did it and when.

## US-09 Sign up and login

**US-09a: Sign up**
**As a** new person, **I want** to sign up with a username, password and email, **so that** I can ask for access to the dashboard.

- **Given** nobody has an account yet, **when** the first person signs up, **then** they become the admin straight away.
- **Given** an admin exists, **when** someone else signs up, **then** they're marked "waiting for approval" and can't open any page except a "waiting" message.
- **Given** someone signs up, **when** their password is saved, **then** only a hash is stored, never the password.
- **[DBMS: candidate/alternate key]** **Given** a username or email already used, **when** someone signs up with it again, **then** it's refused with "already taken", even if two people try at the same moment.

**US-09b: Approve**
**As an** admin, **I want** to approve or reject people who signed up, **so that** only people I trust can see the gateway.

- **Given** someone is waiting, **when** I approve them, **then** they can log in as a viewer, and the audit records it.
- **Given** someone is waiting, **when** I reject them, **then** they can't log in, their username and email go on a blocked list, and the audit records it. *(Changed 19 Dec: the email is blocked too, decided 18 Dec.)*
- **Given** a username or an email is on the blocked list, **when** someone tries to sign up with either one, even with a new username and the same email, **then** it's refused.
- **Given** I'm an admin, **when** I open the blocked list, **then** I see every blocked username with its email, and who blocked it and when.
- **Given** I'm an admin, **when** I remove someone from the blocked list, **then** they're back to "waiting", an admin can approve them again, they log in with the password they had, and the audit records it. *(Changed 24 Dec: was "their old sign-up is deleted". Built in task 117.)*
- **Given** I'm a viewer, **when** I try to change the blocked list, **then** I'm refused.

**US-09c: Log in**
**As an** approved person, **I want** to log in with my username and password, **so that** I can use the dashboard.

- **Given** the right username and password, **when** I log in, **then** I see the dashboard for my role.
- **Given** a wrong password, **when** I log in, **then** I see "wrong username or password", without saying which one was wrong.
- **Given** I forgot my password, **when** I ask an admin, **then** the admin can set a new one for me (no "forgot password" page for now).

## US-10 Roles: admin and viewer

**As an** admin, **I want** viewers to only look, never change, **so that** only admins control apps, keys, budgets and people.

- **Given** I'm a viewer, **when** I send "create key" or any other change straight to the backend, **then** I'm refused. The backend checks, not just the screen.
- **Given** I'm an admin, **when** I make a viewer an admin or an admin a viewer, **then** it's saved and goes in the audit.
- **Given** I'm the only admin, **when** I try to become a viewer, or another admin tries to remove me, **then** it's refused (there must always be at least one admin).
- **Given** someone is logged in, **when** an admin removes them, **then** they're logged out straight away and can't open another page.
- **[DBMS: delete anomaly]** **Given** a person who made changes is removed, **when** I open the audit, **then** their past records are still there with their name.
- **Given** I'm a viewer, **when** I look for People, even from the backend, **then** it isn't in my menu and I'm refused. *(Added 24 Dec: viewers could look at it before. Built in task 135.)*

## US-11 Audit (ACID)

**As an** admin, **I want** a record of who did what and when, **so that** I can check every change and who has access.

- **Given** an admin changes an app, key, budget, per-minute limit, cap, alert level, person, role, the blocked list, the outage switch or the fake provider's mode, **when** the change saves, **then** an audit record with who, what and when saves with it. *(Changed 19 Dec: fake provider's mode added, from the 19 Dec decision "the change goes in the audit".)*
- **Given** an admin changes a value, **when** the audit record saves, **then** it shows the old and the new value, and which app and company, like "App 1's OpenAI budget changed from $50 to $20". *(Added 19 Dec, from the 18 Dec decision "An audit record of a change shows the old and new value and which app and company".)*
- **Given** an admin does something to a person (for example approves or promotes them), **when** the audit record saves, **then** it shows that person's username, as it is today. *(Added 19 Dec, from the 18 Dec decision "An audit record about a person shows that person's username".)*
- **Given** an audit record from long ago, **when** I open the audit, **then** it's still there. Audit records are kept forever, never cleaned up. *(Added 19 Dec, from the 18 Dec decision "Audit records are kept forever, never deleted, even when old".)*
- **Given** a change is made, **when** saving the audit record fails, **then** the change isn't saved either (both or neither).
- **Given** a company is marked down with the outage switch, **when** a request finds it down, **then** an audit record saves what happened and when, with "who" left empty. An empty "who" means a company was found down, since no person did it. *(Added 19 Dec, decided 18 Dec.)*
- **Given** one outage, **when** many requests find the company down, **then** only the first 2 go in the audit: the first shows it's down, the second confirms it. The rest don't.
- **Given** a company was marked up and then down again, **when** requests find it down, **then** this new outage gets its own 2 audit records.
- **Given** I'm an admin, **when** I open the audit, **then** there's no way to edit or delete a record.
- **Given** I'm a viewer, **when** I try to open the audit, even from the backend, **then** I'm refused.
- **Given** I'm an admin, **when** I open People, **then** I see who currently has access and with which role.

---

# Phase 2: it survives and explains itself

## US-12 Early timeout

**As an** app user, **I want** a dead reply spotted within about 10 seconds, **so that** I don't wait 90 seconds for nothing.

- **Given** the company sends no words within 10 seconds, **when** the time runs out, **then** the gateway switches to the backup.
- **Given** the words stop for 10 seconds midway, **when** the time runs out, **then** the gateway switches to the backup. The 10 seconds start again each time new words arrive.
- **Given** a reply is still being written after 60 seconds, **when** the time runs out, **then** the gateway switches to the backup.
- **Given** the backup took over halfway, **when** the app gets its reply, **then** it's one complete reply from the backup, not a mix of both.

## US-13 One retry after a small hiccup

**As an** app developer, **I want** a quick temporary error retried once, **so that** a small blip doesn't reach my users.

- **Given** the company returns a quick temporary error, **when** the gateway sees it, **then** it tries the same company 1 more time, then the backup.
- **Given** a timeout, "too many requests" or "out of money" from the company, **when** the gateway sees it, **then** it goes straight to the backup with no retry.
- **Given** the request itself is written wrong, **when** the company refuses it, **then** the gateway stops and tells the app, with no retry and no backup.

## US-14 Switch to a backup company

**As an** app developer, **I want** the other company to answer when the first one fails, **so that** my app keeps working during an outage.

- **Given** OpenAI fails, **when** the app has Anthropic budget left, **then** money is reserved from the Anthropic budget and Anthropic answers.
- **Given** OpenAI fails, **when** the app doesn't have enough Anthropic budget, **then** the app gets "over budget for Anthropic" and the request isn't sent.
- **Given** both companies fail, **when** the gateway gives up, **then** the app gets a clear error with the request ID.

## US-15 Request and token limits per minute

**As an** admin, **I want** each app limited in requests and tokens per minute, **so that** one app flooding the gateway can't slow down the others.

- **Given** I'm an admin, **when** I create an app, **then** its limits start at 60 requests and 60,000 tokens a minute, and I can change both for that app on the Apps page. The change works from the next request and goes in the audit.
- **Given** an app's limit is 60 requests a minute, **when** it sends the 61st within a minute, **then** it gets "too many requests" and when to try again.
- **Given** an app goes over its tokens per minute, **when** it sends another request, **then** it's refused the same way.
- **Given** one app is flooding, **when** another app sends a request, **then** the other app still works.
- **Given** a request comes in, **when** the gateway checks it, **then** the per-minute check runs after the key check and before the budget check.

## US-16 Trace one request through every step

**As an** admin, **I want** to see every step of one request in order, **so that** I can tell exactly where it slowed down or failed.

- **Given** a request that used the backup, **when** I open it, **then** I see every step in order (key check, limits, budget, first company, timeout, backup, reply, charge), each with its result and time.
- **Given** a blocked request, **when** I open it, **then** the steps end at the check that blocked it.

## US-17 Usage page

**As an** admin or viewer, **I want** a page showing cost, tokens, requests and errors, **so that** I can see how the gateway is being used at a glance.

- **Given** requests in the log, **when** I open Usage, **then** I see one line chart, one bar chart and a table, by app, model and day. *(25 Dec: with a timeframe, reply times, and why requests were refused or failed. One line for all apps together. Tasks 152 and 153.)*
- **Given** I click an app, **when** its page opens, **then** I see the same numbers for that app alone (US-27). *(Added 25 Dec, task 154.)*
- **Given** the usage totals, **when** I add up the request log by hand, **then** the totals match.

## US-18 Search requests

**As an** admin or viewer, **I want** to find requests by ID, app and status, **so that** I can find one request quickly when someone reports a problem.

- **Given** a request ID, **when** I search for it, **then** I get exactly that request.
- **Given** any text from a request's input or output, **when** I search for it, **then** I get the requests it's in. *(Added 24 Dec. This and the ID are built in task 131, app and status in 81 and 82.)*
- **Given** I pick an app and the status "failed", **when** I search, **then** I see only that app's failed requests.
- **[DBMS: indexing]** **Given** 100,000 requests in the log, **when** I search by ID, or by app and status, **then** results show in under 1 second.

## US-19 Cap on simultaneous requests per app

**As an** admin, **I want** a limit on how many requests one app can have running at once, **so that** one app can't hold up every connection.

- **Given** I'm an admin, **when** I create an app, **then** its cap starts at 5, and I can change it for that app on the Apps page. The change works from the next request and goes in the audit.
- **Given** an app's cap is 5, **when** it starts 6 requests together, **then** exactly one is refused with "too many at once, try again".
- **Given** one of those 5 finishes, **when** the app sends another, **then** it's accepted.

## US-20 Budget alerts

**As an** admin, **I want** a warning when an app's spending reaches a level I set, **so that** I can act before it's blocked.

- **Given** I'm an admin, **when** I set an app's alert level for a company, as a dollar amount, **then** it's saved and goes in the audit. *(Dollar amount: decided 18 Dec.)*
- **Given** I set App 1's OpenAI alert level to $10, **when** its money left, carry-over included, drops to $10 or less, **then** a warning shows in the notification center *(26 Dec: was a bar on every page)* and every admin gets one email. *(Changed 19 Dec: was "80% of its budget".)*
- **Given** that email has been sent, **when** more requests come in while the money left is still $10 or less, **then** no more emails are sent. *(Changed 19 Dec: was "once a day until the budget resets". One email per drop, decided 19 Dec.)*
- **Given** a top-up lifts the money left back above $10, **when** it drops to $10 or less again, **then** every admin gets one more email.
- **Given** the email has been sent, **when** the gateway restarts, **then** it isn't sent again.
- **Given** I'm a viewer, **when** I try to change an alert level, **then** I'm refused.

> **Added 26 Dec for Phase 2:** US-31 (nobody can guess their way in), US-32 (streaming), US-33 (an app's default model), US-34 (forgot password) and US-35 (the notification center). They're in the [design file](system/14-phase-2-tasks-67-113-168-172.md), section 3.

---

# Extra: on top of the 20

## US-21 Live map

**As an** admin or viewer, **I want** a live picture of the apps, the gateway and the companies, with requests moving between them, **so that** I can see at a glance what's happening and where something is going wrong.

- **Given** I open the Live map, **when** the page loads, **then** I see the 20 busiest apps *(changed 24 Dec: was every app, task 140)* on one side, the gateway in the middle, and OpenAI and Anthropic on the other side, with lines joining them.
- **Given** I open the Live map, **when** the page loads, **then** the fake provider is shown beside OpenAI and Anthropic, under the name **Northwind AI** (model `northwind-1`), with a "fake" label. It's always shown, in every copy of the gateway. *(Added 19 Dec. Shown and labelled: decided 18 Dec. Always shown: decided 19 Dec. Name picked 20 Dec.)*
- **Given** I'm on the Live map, **when** I pick a timeframe, **then** the map and its number tiles show that time. It opens on the last hour. *(Added 24 Dec, tasks 139 and 141.)*
- **Given** an app has been deleted (US-07), **when** I open the Live map, **then** that app isn't shown. *(Decided 19 Dec.)*
- **Given** an app sends a request, **when** it goes through the gateway, **then** the map shows it moving from the app to the gateway to the company that answers, without reloading the page.
- **Given** a request switches to the backup, **when** it happens, **then** the map shows it moving to the other company.
- **Given** a company is marked down with the outage switch, or keeps failing, **when** I look at the map, **then** that company is shown as down.
- **Given** an app is blocked (over budget, too many requests or over its cap), **when** I look at the map, **then** that app is shown as blocked, with the reason.
- **Given** I click a request on the map, **when** it opens, **then** I see its trace (US-16).
- **Given** I'm on the Live map, **when** I click the gateway's box, **then** the Usage page opens with the map's timeframe, provider and model. *(Added 29 Dec, task 183.)*
- **Given** I'm an admin, **when** I click a company on the map and mark it down, **then** it works the same as the outage switch (US-08b): requests move to the other company, and the audit records it. Only OpenAI and Anthropic can be marked down.
- **Given** I'm a viewer, **when** I use the map, **then** I can only look. I can't use the switch from here.

---

# How well it should work (non-functional)

## US-NF1 Runs for any company

**As an** operator, **I want** to run the same code for another company by changing only the settings file, **so that** any company can use the gateway.

- **Given** a second copy with its own settings file (company name, port, database), **when** it starts, **then** it has its own empty pages, people and apps.
- **Given** two copies running side by side, **when** someone logs in to one with an account from the other, **then** it fails.

## US-NF2 Clear errors

**As an** app developer, **I want** every error to say what happened, **so that** I know what to fix.

- **Given** any refused or failed request, **when** the app gets the error, **then** it says why ("over budget", "too many requests", "too many at once", "invalid key"…) and includes the request ID.

## US-NF3 When the gateway or database is down

**As an** app user, **I want** a plain message when the AI can't be reached, **so that** I know to try again instead of waiting.

- **Given** the gateway is down, **when** the app tries to call it, **then** the app shows "AI is unavailable, try again".
- **Given** the database is down, **when** a request comes in, **then** it's refused with a clear error and not sent to a company.

## US-NF4 Fast

**As an** app user, **I want** the gateway to add almost no delay, **so that** the app feels as fast as calling the AI directly.

- **Given** a normal request, **when** I measure the time spent in the gateway's own checks, **then** it's under 100 ms.

---

# Questions for me

- [x] Is the format OK? **Yes** (18 Dec). (Note: Scrum itself doesn't require user stories. The "As a / I want / so that" story and "Given / When / Then" criteria are the formats most Scrum teams use, and scrum.org writes about them, but they come from outside Scrum.)
- [x] Is "Who's who" right? Especially the "operator" and "app user" roles, which aren't in the scope yet. **Yes, operator stays its own role** (18 Dec)
- [x] Defaults to decide: monthly budgets, 60 requests a minute, cap of 5 at once, alert sent once, under 100 ms, block requests when the database is down. **Decided (18 Dec):** monthly; admin sets requests per minute per app, starting at 60; admin sets the cap per app, starting at 5; alert email once a day while over (changed 19 Dec: one email per drop); under 100 ms; block when the database is down
- [x] US-15: what should the tokens-per-minute limit start at? **60,000, and the admin can change it per app** (18 Dec)
- [x] US-18: search speed. **Under 1 s with 100,000 requests** (18 Dec)
- [x] US-21: can an admin use the outage switch from the live map? **Yes, by clicking a company** (18 Dec)
- [x] US-08b: should the outage switch also work on the fake provider, or only on real companies? **Only real companies.** The fake provider is only for the demo (18 Dec)
- [x] US-09b: can a rejected person sign up again, or is the username blocked? **Blocked.** The username goes on a blocked list until an admin removes it (18 Dec)
- [x] US-09b: should the blocked list also block the email, or only the username? With only the username, a rejected person could sign up again under a new name with the same email. **Block the email too** (18 Dec)
- [x] Live map page: it's an extra on top of the 20. Add a story for it, or leave it out? **Added as US-21.** A picture is easier to understand (18 Dec)
- [x] US-21: should the fake provider show on the map during the demo, labelled "fake"? (AI left it out, since the map is a product feature) **Yes, shown and labelled "fake", with a realistic name** (18 Dec)
- [x] Should I add priority (Must / Should / Could) or size (S / M) to each story? **No.** Everything is being built (18 Dec)
- [x] [DBMS] Can an admin rename an app? (US-07 update anomaly criterion assumes yes.) Can an app be deleted, or only have its key cancelled? **Both: an admin can rename and delete apps** (18 Dec)
- [x] [DBMS] Search test size and speed: 100,000 requests, under 1 second? **Yes** (18 Dec)

### New questions from the 19 Dec update

Keys (US-04d)
- [x] On an app's page, is the key hidden until the admin asks to see it, or always shown in full? **Hidden until clicked; each click is a look in the audit** (19 Dec)
- [x] Does a viewer see the start of the key, or nothing? **Only the start, like `gw_8f3k…`** (19 Dec)

Budgets (US-06a, US-20)
- [x] The alert after 3 months without use: dashboard, email, or both? **Both** (19 Dec)
- [x] Budget alert emails: two 18 Dec decisions disagreed ("once a day while over" and "one email per drop"). **One email per drop** (19 Dec). US-20 updated

Deleting an app (US-04b, US-06a, US-07)
- [x] Refusal reason for a deleted app's requests? **"app deleted"** (19 Dec)
- [x] Can a deleted app be brought back? **No, deleting is final** (19 Dec)
- [x] What happens to its developers? **Taken off it; dropped from the developer list if on no other app** (19 Dec)
- [x] Where does it still show? **Apps page (marked deleted) and Usage page totals. Not on the live map** (19 Dec)

Live map (US-21)
- [x] Is the fake provider always on the map, or only during the demo? **Always** (19 Dec)
- [x] Its realistic name: **Northwind AI**, model `northwind-1` (20 Dec).

App developers (US-04e)
- [x] Must a new app have at least one developer? **Yes** (19 Dec; I first picked "no", which clashed with 18 Dec, and kept 18 Dec)
- [x] Can two developers share an email? **No, email is unique** (19 Dec)
- [x] Adding a developer who's already on another app: **type name and email; matched by email** (19 Dec)
- [x] Typed email matches a developer with a different saved name: **their name is updated, and the audit records it** (19 Dec)
- [x] After an app's only developer is removed, can a new developer be added later and given the new key? **Yes. An admin can add a new developer later and send them the app's new key** (19 Dec)
- [x] When an app is deleted and its developers are taken off, is a new key made (as when a developer is removed), or is only the old key cancelled? **Only the old key is cancelled** (19 Dec, from the 18 Dec answers "key cancelled, top-up stops" and "stays there until the app is removed", and the 19 Dec decision that a deleted app's page shows its cancelled key). Added to US-07
