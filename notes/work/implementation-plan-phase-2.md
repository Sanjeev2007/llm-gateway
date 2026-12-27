# Implementation plan: Phase 2 (tasks 67–113, 168–172)

> Written 26 Dec 2026 by AI from the task list, the design file and the code on `main`. **Built in the night and morning of 27 Dec, in one go, because I said so. Rounds 10–12 and 107 are on the branch `phase-2`, not merged. 171 and 170 still wait for my word.**
> It says **in what order, by whom and in which files**. How each part works is in the [design file](../design/system/14-phase-2-tasks-67-113-168-172.md). The "Build" and "Done when" lines are in [tasks](tasks.md). How rounds run is in [building-workflow](building-workflow.md).
> The rules of [implementation-plan-phase-1-feedback](implementation-plan-phase-1-feedback.md), section 3, stay. What's different is in section 3 here.
> If this plan and the [decisions log](../log/02-decisions-log.md) disagree, the log wins.

## 1. The rounds in one picture

```mermaid
flowchart LR
    G{{"I say start round 10"}} --> R10["Round 10: it survives<br/>67–76, 108, 79, 81, 82,<br/>85, 87, 110, 113"]
    R10 --> R11["Round 11: it shows it<br/>77, 78, 80, 88–93,<br/>111, 112, 168"]
    R11 --> R12["Round 12: streaming, demo<br/>109, 94, 169, 101, 104"]
    R12 --> R13["Round 13: checks<br/>96–99, 172, 107"]
    R13 --> S{{"I say go"}}
    S --> D["171, 170<br/>The real database"]
    D --> M["My test, and the<br/>code explained to me"]
    M --> P["One PR to main"]
```

- **43 tasks.** Four of the 42 are already built, five are new.
- **The longest line** is 67 → 73 → 78 → 111, then 109. They all change the path of a request, so they go one after the other. Everything else runs beside it.
- **Time:** rounds 6 to 9d were 54 tasks, from the evening of 24 Dec to the evening of 25 Dec. Phase 2 has fewer, but more of the hard ones. So I'd expect about the same: a day of building, plus my own test and review. The scope says 27 Dec, the deadline is 30 Dec.

## 2. Branch and pull request

As decided on 24 Dec:

| What | Rule |
|---|---|
| Branch | `phase-2`, a new one from `main`. Its own folder: `~/projects/llm-gateway-worktrees/phase-2` |
| Subagents | Each has its own folder, branch and test database, made from `phase-2`. The orchestrator joins them there |
| Commits | One per task, with its number. Fixes too |
| Pull request | **One**, from `phase-2` to `main`, after my test. Merged only when I say so |

Rules 6 and 7 in [AGENTS.md](../../AGENTS.md) already have these lines.

## 3. Rules for every round

The rules of the feedback plan stay: agents never get the real `.env`, nothing touches `llm_gateway_phase1`, each task gets a `/code-review medium` on its own model by someone who didn't build it, `/simplify` on Sonnet · high after joining, `./test.sh` after each task. Added:

- **No test and no agent sends a real email or calls a real provider.** Stand-ins only. The real keys are used once, in 172, by the orchestrator.
- **Three pictures for me:** the notification center (89), the steps of a request (80) and the dot on the map (92). Each lane builds the first version, shows it, and goes on with what doesn't depend on it.
- **One rule, one place:** "in warning", "keeps failing", "blocked" and what follows a failure each exist once. Whoever needs one uses it.

### Order of the table changes

One after another, never two at the same time.

| # | Task | Round | What changes |
|---|---|---|---|
| `0019` | First commit | 10 | Audit actions for 77, 111 and 113 |
| `0020` | 67 | 10 | `request_attempts.failure_kind` |
| `0021` | 68 | 10 | `reserved_amount` and `budget_month_id` move to the attempts |
| `0022` | 78 | 11 | `request_checks` |
| `0023` | 111 | 11 | `apps.default_model_name` |

No other task changes a table, except an index if 81 or 97 turns out to need one: then the agent stops and asks for a number.

## 4. Round 10: it survives

**First commit** (one agent, Sonnet · high), before the lanes start:
- `0019` with the three audit actions.
- A place in the path of a request where the limits are checked: inside the step that reserves the money, after locking the app's row. It allows everything for now.
- The new errors of the design file's section 6, and the new names in `api.ts`.

| Lane | Tasks | Model · effort | Files only this lane changes |
|---|---|---|---|
| Failures | 67 → 68 → 69 → 70 → 71 → 72 → 73 | Opus · medium, then high, 72 xhigh | `services/gateway.py`, `request_attempts.py`, `request_log.py`, `crash_recovery.py`, `budgets.py`, `top_ups.py`, `services/providers/`, `models/requests.py`, `core/settings.py`, `RequestPage.*`, a new `services/next_try.py` |
| Limits | 74 → 75 → 76 → 108 | Opus · high | New `services/limits.py` and `core/tries_count.py`, `services/key_check.py`, `routers/login.py` |
| Requests search | 79 → 81 → 82 | Sonnet · medium, high, medium | `services/request_queries.py`, the list in `routers/requests.py`, `RequestsPage.*`, a new `scripts/many_requests.py` |
| Usage | 87 → 85 | Sonnet · medium | `services/usage.py`, `routers/usage.py`, `pages/usage/`, `UsagePage.*` |
| Emails | 110, then 113 after 108 | Sonnet · medium, then Opus · high | New `services/emails.py`, `routers/people.py`, `services/people.py`, `Login.tsx`, a new `NewPassword.tsx` |

- 68 also changes a few lines in `app_list.py`, `app_budgets.py` and `scripts/dummy_data.py`: they use the two columns that move.
- 81 is joined after 68, so that the 100,000 requests have the money in its new place.
- 110 only calls the email part after a sign-up. `routers/login.py` belongs to 108 until it's joined, then to 113.

## 5. Round 11: it shows it

**First commit** (one agent, Sonnet · high): the alerts' address with its shape and an empty list, a role check that lets viewers in without counting as "using the dashboard" (today's is for admins only), and the names in `api.ts`.

| Lane | Tasks | Model · effort | Files only this lane changes |
|---|---|---|---|
| Steps | 78 → 80 | Sonnet · high | `services/gateway.py`, `request_log.py`, `models/requests.py`, one request in `routers/requests.py`, `RequestPage.*` |
| Default model | 77, then 111 after 78, then 112 | Sonnet · medium, high, medium | `routers/apps.py`, `services/apps.py`, `AppPage.*`, `schemas/chat_format.py`, `demo/survey_chat/`, new `pages/app/Limits.tsx` and `shared/ModelPicker.tsx` |
| Alerts | 88 → 89, then 168 after 91, then 90 | Opus · high, Sonnet · high, Sonnet · high, Opus · medium | New `services/alerts.py`, `Shell.*`, new `shared/NotificationCenter.tsx`, `pages/app/Budgets.tsx`, `services/emails.py`, `top_ups.py`, `main.py` |
| Live map | 91 → 93 → 92 | Opus · high, Sonnet · medium, Opus · high | `services/live_map.py`, `routers/live_map.py`, `LiveMap*`, `pages/live-map/`, a new `services/provider_health.py` |

- 111 changes the path of a request by one line, after 78 is joined.
- `provider_health.py` holds "keeps failing" for the map and for the alert.

## 6. Round 12: streaming and demo

| Lane | Tasks | Model · effort | Files only this lane changes |
|---|---|---|---|
| Streaming | 109 | Opus · xhigh | `services/gateway.py`, `services/providers/base.py`, `schemas/chat_format.py`, `demo/survey_chat/` |
| Live map and models | 94 → 169 | Sonnet · medium | `services/live_map.py`, `LiveMap*`, then `usage.py`, `request_queries.py`, `ProviderPicker.*` |
| Demo | 101 → 104 | Sonnet · medium | New `scripts/demo_data.py` and `scripts/flood.py`, `settings.yaml` |

- 104 is tried out after 109 is joined, because it uses Survey chat beside the flood.

## 7. Round 13: checks

| Lane | Tasks | Model · effort | Files |
|---|---|---|---|
| Speed and outage | 96 → 97 | Opus · medium, then high | The path of a request |
| Viewer | 98 | Opus · high | A new test, fixes where needed |
| Screens | 99 | Sonnet · medium | `frontend/src/pages/` |
| Last check | 172, after those three | Opus · high | Everything, on a copy of my data |
| README | 107, last | Sonnet · medium | `README.md`, screenshots from a test database |

Then I get the review note and the walk through one request, and it stops there.

**171 and 170, when I say so** (orchestrator only, as in 124):

1. A new backup of `llm_gateway_phase1`, read back into another database to see that it works.
2. Rehearsal on a copy: remove the dummies, run `0019` to `0023`, compare every count and money sum.
3. Stop the gateway. The same on the real one.
4. Compare again, start, log in, one request to Northwind.
5. If anything differs: the backup goes back in, and I'm told.

From step 3 on, `main` no longer works with the real database until Phase 2 is merged.

## 8. Where the code easily goes wrong

The orchestrator copies a task's line into the subagent's instructions.

| Task | Watch out for |
|---|---|
| 67 | OpenAI's "out of money" is a 429 too. Read the code inside. An error that isn't in the expected shape must still get a kind |
| 68 | Money. Give back and reserve again in one step. Crash recovery, the 3-month stop and "last used" read the two columns that move: search for every use. "Last used" stays the request's arrival time, or stop dates shift |
| 68 | The migration: every amount has exactly one try to go to, or it stops |
| 69 | Two budgets in one step: always locked in the order of their id. A provider that's marked down between the tries is not called |
| 70 | The provider's own words now reach the app: real keys must be out of them |
| 71, 72 | The timeout belongs around each piece, not around the whole reply. Closing the connection must really happen, or the provider goes on writing |
| 73 | Never more than was reserved, or the budget goes below zero |
| 74–76 | App first, then budget, everywhere. A refused request saves its row outside that step. Six at once must be tested at the same moment, not one after the other |
| 75 | A try's tokens count when it ended, not when its request arrived |
| 108 | The password isn't checked while someone is refused. The counts must not grow without end. Not trusting `X-Forwarded-For`. No key or password in a log |
| 108 | A real key that the gateway hasn't seen since its start must still get through during a flood |
| 79 | It must refuse a database without "test" in its name |
| 81 | Counting stops at 1,000. A search text never gets into a log |
| 85 | A name that starts with `=` |
| 87 | Money as `Decimal`. A budget month that began today has no "per day" yet |
| 110, 90, 113 | Sent after saving, never inside it. An error of Gmail's must not contain the app password |
| 113 | The same answer, and about as fast, whether or not the email exists. The address in the link comes from the settings, not from the request |
| 78 | No extra trip to the database. A refused request has its checks too, although its step was undone |
| 80 | Older requests have no checks |
| 77 | Only what changed is sent |
| 111 | "Model is required" stays an error for an empty or wrong value, only a missing one means the default. The pages read the asked model from the prompt, where there's none now |
| 88 | One query for all budgets, not one per app. "Stopped" isn't saved: the rule in `top_ups.py` decides, not a second one |
| 89, 168 | Asking every 30 seconds mustn't keep someone logged in. Nothing pops up right after logging in |
| 90 | A top-up that stays under the level takes the "sent" mark along. The first run with old data mustn't send one email per app |
| 91 | "Blocked" goes by the newest request, "at its limit" by any in 5 minutes. They aren't the same |
| 92 | The small question every 3 seconds must stay small. No dots from before the page opened. Dots don't pile up in a tab that was hidden |
| 109 | The rest after a hang-up must not be cancelled with the connection. A key split over two pieces. No `[DONE]` after an error |
| 169 | A failed try has no model |
| 101 | A key goes into the demo's `.env`, never onto the screen |
| 96 | The database can also go down in the middle |

## 9. Checks

| When | What | Who |
|---|---|---|
| After each task | `./test.sh`, and `/code-review medium` by someone else | The lane, a reviewer |
| After 73 and after 109 | All paths of money once more: nothing left reserved, spent equals the tries | Orchestrator |
| After each round | Everything joined, all tests, `/simplify` | Orchestrator |
| After round 11 | The Live map's cost for my Mac, measured again: it now asks every 3 seconds | Orchestrator |
| 172 | Every "Done when", the "By hand" table of the design file, admin and viewer, dark and light. With the real keys: a reply, a stream, a switch to the backup, and how long the first word takes | Orchestrator |

## 10. If time runs short

The AI's proposal, first to go on top. I decide.

1. 169 By model: shows the same as by provider today
2. 94 Status line and limit headroom
3. 87 Change from before, and the budget bars of all apps
4. 85 CSV
5. 93 The provider box: the Providers page does the same
6. 112 The model in Survey chat

**Not to cut:** 67–76, 108 (limits, failures, money), 88 and 89 (alerts), 96, 98, 172.

## 11. What I do

| When | What |
|---|---|
| Before | Say "start round 10" |
| During | Look at the three pictures. Finish my walk through the Phase 1 code: Phase 2 changes the path of a request a lot, so it's easier to know it first |
| After round 13 | Say when the dummies go and the real database is changed (171, 170). Then put the Gmail app password in `.env` |
| Then | The "By hand" table, the walk through one request, the quiz |
| Last | Say when it may be merged. Send my mentor the commit hash |

## 12. Flagged, not built

- **The product brief's ideas:** teams, a Developer role, pausing an app, spending per user, and the rest of `notes/design/00-product-brief.md`. I said on 26 Dec that they come later.
- Limits that still count after a restart, or across several gateway processes. That would need a table or a shared store.
- An alert's history: when it came and went. Today it's only there while it's true.
- A count of refused made-up keys on the dashboard. It's only in the gateway's log.
