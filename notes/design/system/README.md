# Design files, by task

> Written 22 Dec 2026 by AI from my notes. Each file is complete on its own: goal, scope, requirements, stories, how it works, data, API, UI, failures, decisions, tasks, testing, and what I have to do.
> If a file and the [decisions log](../../log/02-decisions-log.md) disagree, the log wins.
> The questions in files 02 to 09 were all answered on 22 Dec. The picks are in section 9 of each file and in the log.

## Phase 1 (tasks 1–66 and 102)

One pull request per file, with the same number: file 04 is PR 4. File 03 is split into two: PR 3a (tasks 16–20) and PR 3b (tasks 21–24).

| File | Tasks | Status | Waits for |
|---|---|---|---|
| [01 Setup, first request and keys](01-setup-first-request-and-keys-tasks-1-9.md) | 1–9 | Built, on `phase-1` | Nothing |
| [02 Key check, request log and cost](02-key-check-request-log-and-cost-tasks-10-15.md) | 10–15 | Built, on `phase-1` | Nothing |
| [03 Budgets](03-budgets-tasks-16-24.md) | 16–24 | Built, on `phase-1` | Nothing |
| [04 Real companies: OpenAI and Anthropic](04-real-companies-tasks-25-27.md) | 25–27 | Built, on `phase-1`, tried with the real keys | Both real keys, $5 credit at each |
| [05 Sign-up, login and roles](05-sign-up-login-and-roles-tasks-28-34.md) | 28–34 | Built, on `phase-1` | Nothing |
| [06 Audit and people](06-audit-and-people-tasks-35-43.md) | 35–43 | Built, on `phase-1` | Nothing |
| [07 Apps, developers and keys: the backend](07-apps-developers-and-keys-backend-tasks-44-52.md) | 44–52 | Built, on `phase-1` | Nothing |
| [08 Apps screens](08-apps-screens-tasks-53-59.md) | 53–59 | Built, on `phase-1` | Nothing |
| [09 Outage switch and request pages](09-outage-switch-and-request-pages-tasks-60-66.md) | 60–66 | Built, on `phase-1`, tried with the real keys | Nothing |
| [10 Survey chat, the first demo app](10-survey-chat-task-102.md) | 102 | Built, on `phase-1`, tried with the real keys | Nothing. Both real keys for the demo |

## Phase 1 feedback (tasks 114–155): before Phase 2

| File | Tasks | Status | Waits for |
|---|---|---|---|
| [11 Phase 1 feedback](11-phase-1-feedback-tasks-114-144.md) | 114–144 | Built, on `main` (25 Dec) | Nothing |
| [12 What my test found](12-what-my-test-found-tasks-145-155.md) | 145–159 | Built, on `main` (25 Dec) | Nothing |
| [13 Ideas from my review](13-ideas-from-my-review-tasks-160-167.md) | 160–167 | Built, on `main` (25 Dec) | Nothing |

The tables are in [07-schema-table-format](../07-schema-table-format.md). Files 01 to 10 say at the top what these tasks change in them.

## Phase 2 (tasks 67–113): files not written yet

| File | Tasks |
|---|---|
| 13 Retry, backup, timeout and streaming | 67–73, 109 |
| 14 Limits, floods, trace and search | 74–82, 108 |
| 15 Usage, alerts, emails and live map | 83–95, 110, 113 |
| 16 Choosing the model, final checks, demo and README | 96–99, 101, 104, 107, 111, 112 |

### Kept for the Phase 2 files

From the older design files. It moves into files 13–16 when they're written.

**When a company fails**

| What happened | Retry same company | Backup | Note |
|---|---|---|---|
| Quick temporary error | Once | Yes | |
| Too many requests | No | Yes | |
| Out of money | No | Yes | |
| Request written wrong | No | No | The app is told |
| No words within 10 s | No | Yes | |
| Words stop for 10 s | No | Yes | The 10 s restarts with each new piece |
| Still writing after 60 s | No | Yes | |

- Money is reserved from the app's budget for the backup company first. Not enough: "over budget for …" and nothing is sent.
- A half-written reply is charged to the first company's budget, estimated from the words received. The app gets one complete reply, never a mix.
- Both fail: a clear error with the request ID, saved as "provider failed".
- Limits are checked after the key and before the budget, so a flood is stopped before any money work.
- Each check saves its start, end and passed or failed. The trace shows those, with the parts, in order.
- Usage totals are added up from the request log, never stored.

**Gaps to decide**

| # | Question | Tasks |
|---|---|---|
| G1 | A switch after a failure needs a second reservation from another budget. A request has one `reserved_amount`, and Checks allows one "reserve" per request. How are two stored? | 69 |
| G4 | Does the backup model also get one retry? | 68–70 |
| G7 | How are tokens estimated from the words of a half-written reply? | 73 |
| G8 | "Per minute": the last 60 seconds, or each clock minute? | 74, 75 |
| G9 | Token limit: a request's tokens aren't known before the reply. What is counted at the check? | 75 |
| G10 | Two requests checking the cap at once could both pass. What stops that? | 76 |
| G12 | Error code for too many requests | 74 |
| G13 | How are alert emails sent? (open Q7) | 90 |
| G14 | Does a closed warning bar come back for an admin? (open Q8) | 89 |
| G15 | Live map: how updates arrive, what "keeps failing" means, how long "blocked" shows (open Q9) | 91, 92 |

G5 was answered on 22 Dec: `northwind-1`'s backup is `gpt-6-luna`. G2, G3, G6, G11 and the error codes for Phase 1 (G12) were answered the same day, in files 02, 03, 05 and 09. So was G16: each demo page calls the gateway through its own small server.

## Sources

The files are made from these, and these stay the originals:

- [Scope](../01-scope.md), [requirements](../03-requirements.md), [user stories](../04-user-stories.md), [schema](../07-schema.md)
- [Tasks](../../work/tasks.md), [test cases](../../work/11-test-cases.md), [decisions log](../../log/02-decisions-log.md)
- [HLD whiteboard](https://claude.ai/artifact/CA5rjGTLysfuG5FhaEUzaZ), [UI flows whiteboard](https://claude.ai/artifact/Ucf1BsJorUwL8BuuP8m3zv), [v6 prototype](../../ui/ui-prototype-v6.html), the final look (24 Dec), and [v5](../../ui/ui-prototype-v5.html), which Phase 1 was built from

## Out of date on the whiteboards

The boards were not changed. Rows from 24 Dec aren't built yet. The files follow the later decision.

| Board says | Now |
|---|---|
| Keys are scrambled and shown once | Encrypted, an admin can see them any time (18 Dec) |
| No preference goes to OpenAI | The model name decides the company (20 Dec) |
| Alert when spending reaches a level, set on the app | Money left drops to a level, set on the budget (18 Dec) |
| Fake provider costs nothing, 6 modes, no name | Pretend price, 8 modes, Northwind AI (20 Dec) |
| Demo company still open | Veridian Insights (20 Dec) |
| Companies | Providers (24 Dec) |
| A viewer can look at People | Viewers don't get it (24 Dec) |
| Unblocked people sign up again | They go back to "waiting" (24 Dec) |
| The old tables | The [new table format](../07-schema-table-format.md) (24 Dec) |
