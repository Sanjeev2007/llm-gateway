# Requirements (draft, 17 Dec 2026)

> Written by AI from the agreed scope, for me to check and change. Each line is also the spec and the test.
> **(default)** = a number or rule AI picked. Not decided by me yet.
> "Company" for OpenAI, Anthropic and Northwind AI is called "provider" since 24 Dec.

## Phase 1

| # | Feature | It must | Test |
|---|---|---|---|
| 1 | One endpoint | Take every app's request at one address and return the AI's reply | Two different apps use the same address and both get replies |
| 2 | OpenAI and Anthropic | Accept the same request format whichever company answers | Change only the model name, and the app's code still works |
| 3 | Provider keys hidden | Keep the real keys on the server and never return, show or log them in full | Search replies, logs and browser traffic: no real key |
| 4 | Gateway key per app | Only an admin can create or cancel a key. The key is stored locked (encrypted), not as a hash, and an admin can see it at any time (changed 19 Dec: was "shown once"; decided 18 Dec). A cancelled or wrong key is refused. A request finds its key by a fingerprint, without decrypting (added 24 Dec, task 120). | Cancel a key, and the next request fails |
| 5 | Cost per request | Work out cost from tokens in, tokens out and that model's price. Keep all the decimals. Two price lists, real and demo: the one in use counts towards budgets, and a request shows both costs | The real cost matches one worked out by hand (changed 18 Dec: the demo cost isn't checked by hand), and a $0.0002 request isn't saved as $0 |
| 6 | Budget per app (ACID) | Give each app a separate monthly budget per company. Once one is spent, block that app from that company with a clear error, without affecting other apps. The app can choose the other company | Two requests together, money for one: exactly one passes |
| 7 | Request log | Save every request, including blocked and failed ones: ID, app, model, status, tokens, cost, time taken, plus the full prompt and reply | Send 10 mixed requests, find 10 rows |
| 8 | Fake provider | Act like a real one and, on command, answer normally, be slow, never start, stop halfway, give errors, say "too many requests", say "out of money" or say the request is written wrong. Costs no real money: it has a pretend price and its own budget per app, so budgets can be tested on it (changed 20 Dec: was "costs nothing", 6 modes). A switch makes the gateway treat a real company as down | Switch to each mode and see that behaviour. Mark OpenAI as down, and the real Anthropic answers |
| 9 | Sign up and login | Sign-up asks for a username, password and email. First account becomes admin. Others wait for approval and see nothing until then. Passwords are never stored as plain text | A new account can't open any page until approved |
| 10 | Roles | Admin does everything. Viewer only looks. The backend checks it, not just the screen. A removed person loses access straight away. The last admin can't step down or be removed. Viewers don't get the People page (changed 24 Dec, task 135). | A viewer sends "create key" directly and gets refused. The only admin tries to become a viewer and gets refused |
| 11 | Audit (ACID) | Record who did what and when for apps, keys, budgets, people and roles. The change and its record save together or not at all. Entries can't be edited in the dashboard. Only admins can see it. It stores IDs, so old entries show today's names (changed 24 Dec, task 123). | Force a failure midway: neither the change nor the record is saved |

## Phase 2

| # | Feature | It must | Test |
|---|---|---|---|
| 12 | Early timeout (my idea) | Ask the provider for the reply in pieces, collect them, and send the app one full reply. Switch to the backup if no words arrive within 10 seconds, if they stop for 10 seconds, or if it's still writing after 60 seconds | Fake provider never starts: backup within about 10 seconds. It stops halfway: backup takes over and the app gets one complete reply, not a mix |
| 13 | Retries | Retry a quick temporary error 1 more time, then switch to the backup. A timeout goes straight to the backup with no retry. Don't retry a bad request or an empty account | Temporary error: retried. Bad request: not retried |
| 14 | Backup | If the first company still fails, send the request to the other one. If both fail, return a clear error | Fail OpenAI, and Anthropic answers |
| 15 | Request and token limits | Each app has its own limits per minute. Going over is refused with "too many requests" and when to try again | Flood from one app, and another app still works |
| 16 | Trace | Show each step of one request in order, with its result and time | Open a request that used the backup and see every step |
| 17 | Usage page | Show cost, tokens, requests and errors by app, model and day, matching the request log. Also for one app, on its own page (added 25 Dec, task 154) | Totals equal the sum of the log |
| 18 | Search | Find requests by ID, app and status. Also by any text in the input or output (added 24 Dec, task 131). | Search an ID and get exactly that request |
| 19 | Cap on simultaneous requests | Each app has a maximum number of requests running at once. The next one is refused with "too many at once, try again" | Start one more than the cap together: exactly one is refused |
| 20 | Budget alerts | An admin sets an alert level, a dollar amount, for each app and company. When the money left drops to it, show a warning on the dashboard and email the admins once (changed 19 Dec: was "when spending reaches it"; one email per drop) | Spend past the level: the warning shows and the email arrives |

## How well it should work (non-functional)

- Pop-up messages (toasts) go away by themselves, fading or sliding out. They never pile up on screen (20 Dec)
- **Correct:** spending stays right even when requests arrive together
- **Safe:** passwords and keys are never stored or shown in plain form where they don't need to be
- **Fast:** the gateway's own checks add less than 100 ms
- **Clear:** every error says what happened, e.g. "over budget", not just "error"
- **If the database is down:** requests are blocked with a clear error
- **If the gateway is down:** the app shows "AI is unavailable, try again", and the gateway is restarted
- **General:** a second company runs on the same code by changing only the settings file
- **Local:** runs on one laptop

## Database design (DBMS topics from the internship, 18 Dec 2026)
All of these must show up in the project's database. The aim is to use each one to **prevent** problems, never to create problems on purpose to show them off. Where a topic is about something going wrong (like anomalies), the design must avoid or handle it.

| # | Topic | What it means for this project |
|---|---|---|
| 1 | DBMS types: relational vs NoSQL | Pick one for the gateway and write down why |
| 2 | Relational model and keys: super, candidate, primary, alternate, foreign | Every table has a primary key. Name the candidate and alternate keys (e.g. unique email), and link tables with foreign keys |
| 3 | Functional dependencies | Write down what decides what in each table, and use it to check the design |
| 4 | Anomalies: insert, update, delete | No insert, update or delete anomalies. Each fact is stored in one place |
| 5 | ER to table mapping | Draw the ER diagram, then turn it into the tables |
| 6 | Normalization, 1NF to BCNF | At least 3NF. BCNF only if it's worth it (maybe not) |
| 7 | Indexing | Indexes on the columns that are searched or joined often |
| 8 | Transactions and ACID | Changes that belong together (e.g. a request and its spending) succeed or fail together, so spending stays right |

## I need to decide
- [x] Request log keeps the full prompt and reply, with the useful info saved separately each time
- [x] Only admins see the audit
- [x] A removed person loses access straight away
- [x] There must always be at least one admin
- [x] Are the other defaults OK? (monthly budgets, 2 retries, under 100 ms, block if the database is down) **Yes (18 Dec), except retries: 1, decided 17 Dec**
- [x] How to log the cost of a reply that was given up on (the exact token count may be missing). **Decided 17 Dec:** charged at our own estimate from the words received; 18 Dec: if the backup takes over, the first company's budget pays for its half
