# Implementation plan: the rest of Phase 1

> Written 22 Dec 2026 by AI from my notes and picks. Covers tasks 16 to 66 and 102, and the 7 fixes and 8 clean-ups on PR 2. **Nothing is built until I say so.**
> It says **in what order, by whom and in which files**. How each part works is in the [design files](../design/system/README.md). The rounds and rules are in [building-workflow](building-workflow.md).
> **Changed on 23 Dec:** my mentor reviews all of Phase 1 at once, on `main`. PRs 1–6 and 10 are closed without merging. Rounds 4 and 5 are built in one go on the branch `phase-1`, with no pull requests and no stop in between. Where a table or line below names another branch or PR for tasks 44–66, `phase-1` counts. The rules are in [AGENTS.md](../../AGENTS.md), 6 and 7.
> If this plan and the [decisions log](../log/02-decisions-log.md) disagree, the log wins.

## 1. The rounds in one table

| Round | Key tasks I follow | Other tasks | PR | Branch | Starts from |
|---|---|---|---|---|---|
| 0 | The 7 fixes, the 8 clean-ups, a test database per agent | None | 2 | `pr-2-keys-log-cost` | exists |
| 1 (trial) | 18, 19, 20 | 16–17, then 102, then 21–24 | 3a (16–20) | `pr-3a-budget-core` | PR 2 |
| | | | 3b (21–24) | `pr-3b-demo-prices-and-top-ups` | PR 3a |
| | | | 10 | `pr-10-survey-chat` | PR 3b |
| 2 | 29, 30, 31, after 28 | 28, 25–27, 32–33 and 34, all side by side | 4 | `pr-4-real-companies` | PR 10 |
| | | | 5 | `pr-5-login-and-roles` | PR 4 |
| 3 | 35 | 36–43 | 6 | `pr-6-audit-and-people` | PR 5 |
| 4 | 46, 47, 48 | 44, then 60–66, then 45 and 49–52 | 7 | `pr-7-apps-backend` | PR 6 |
| | | | 9 | `pr-9-outage-and-requests` | PR 7 |
| 5 | None | 53–59, then my last check of Survey chat | 8 | `pr-8-apps-screens` | PR 9 |

- From round 2, subagents build everything and the orchestrator only manages (23 Dec). How many run at once depends on the work. The **key-task agent** is the subagent that builds the tasks I follow.
- The PR numbers are the design files' numbers. File 03 is split into PRs 3a and 3b, so each is easier to review (22 Dec). GitHub gives its own (our PR 2 is GitHub's 27).
- The PRs are stacked in the order they're built: **2 → 3a → 3b → 10 → 4 → 5 → 6 → 7 → 9 → 8**.
- When a lower branch changes, it's merged up through the later ones, and the tests run again. No rebase, no force push.

## 2. The demo on Thu 24 Dec

### What must work

All 11 Phase 1 features from the [scope](../design/01-scope.md) (my pick, 22 Dec).

| # | Feature | Where it shows | Tasks |
|---|---|---|---|
| 1 | One endpoint | Survey chat gets its replies | 102 |
| 2 | OpenAI and Anthropic | Real replies from both | 25, 26 |
| 3 | Real keys hidden | A search finds none | 27 |
| 4 | A key per app | Created, used, cancelled, and the app stops | 44, 46–48, 53, 54, 56 |
| 5 | Cost, two price lists | A request's page: demo and real | 21, 66 |
| 6 | Budget per app (ACID) | It runs out: "over budget". The two-at-once test. The monthly top-up, shown by its test | 16–20, 22, 52, 58 |
| 7 | Request log | The list, and a request's page | 65, 66 |
| 8 | Fake company and the switch | A fake error. OpenAI marked down, Anthropic answers | 60–64 |
| 9 | Sign up, approve, login | A second person waits, then gets in by themselves | 28–30, 32, 33, 36, 42 |
| 10 | Roles | A viewer has no buttons. A removed person is out at once | 31, 34, 39, 40, 42 |
| 11 | Audit (ACID) | Every change above is listed | 35, 43 |

### Demo steps, in order

**The day before:** both real keys in `.env`, `price_list: demo`, a new empty database, one full practice run.

| # | I do | They see | Feature |
|---|---|---|---|
| 1 | Sign up as the first person | I'm the admin. The Live map is a preview, with its label. I say so | 9 |
| 2 | In a second browser, sign up as someone else | The Waiting screen | 9 |
| 3 | Approve them on the People page | Their dashboard opens by itself, with no buttons and no Audit | 9, 10 |
| 4 | Add the app "Survey chat": a developer, a small OpenAI budget, bigger ones for Anthropic and Northwind | Its page: "No key yet" | 6 |
| 5 | Create its key, put it in Survey chat's `.env`, start the app | The key, once | 4 |
| 6 | Answer one full survey | Real questions. 4 requests under Survey chat | 1, 2 |
| 7 | Open one request | Prompt, reply, demo cost and real cost | 5, 7 |
| 8 | Mark OpenAI down, answer again. **Say the outage is simulated** | Anthropic answers. "backup" on the request. Then mark it up | 2, 8 |
| 9 | Keep answering until the OpenAI budget can't cover a request | "AI is unavailable", with "over budget for OpenAI" in small text. A refused row | 6 |
| 10 | Set Northwind to Error, send one request with curl | A failed row with its reason. Then back to Normal | 8 |
| 11 | Cancel the key, press **Try again** in Survey chat | "key cancelled" | 4 |
| 12 | Remove the second person | Their next click goes to Login | 10 |
| 13 | Open the Audit | Every step above, with who and when | 11 |
| 14 | Run three tests: two requests at once, the top-up, the search for real keys | All pass | 3, 6 |

**The budget in step 4.** On demo prices a survey request sets aside roughly $0.15 to $0.20 but costs only 1 to 2 cents. So the app is refused while some money still shows as left. That's correct, and worth explaining. About $0.25 for OpenAI should allow one survey and then run out. I find the exact number in the practice run.

**If the keys or credits aren't there:** the demo runs on Northwind (my pick). Survey chat's questions are then made up, and step 8 is left out, because Northwind can't be marked down. Features 2 and 3 and half of 8 can then only be shown by their tests.

### What gets cut first

All of these are built in their own rounds. They're **only** left out if I say that time has run out, and then they're built right after the demo. They stay in Phase 1.

| Order | Tasks | What's missing without it |
|---|---|---|
| 1 | v5's 4 extra columns in 53 | Developers, requests in 7 days, spent this month, last used |
| 2 | 23, 24 | A top-up never stops, so an unused budget keeps growing |
| 3 | 55 | Search finds app names only |
| 4 | 45, 49, 50, 57 | No renaming, no Developers section. Developers are only set when adding the app. Cut these four together |
| 5 | 38, 41 | No "Remove from blocked list" and no "Reset password" button |

- At the start of rounds 1, 3, 4 and 5 the orchestrator asks one question: build everything, or skip this round's cut tasks?
- A skipped task's button isn't shown. No button that does nothing.
- 22 and 40 aren't on this list: without them features 6 and 10 aren't complete.

## 3. The stage rule

`tasks.md` says a stage starts only when the one before is done and tested. Rounds 1, 2 and 4 build parts of two stages side by side.

**What my mentor said:** never said no. The coding is for the AI, and I need to know what it did. That isn't a clear yes, so I still ask once. Until then the rounds stay as they are.

**If the answer is no,** everything is built in this order, one stage at a time:

| Stage | Tasks | PR |
|---|---|---|
| C | 16, 17, 18, 19, 20, then 21–24 | 3a, 3b |
| D | 25–27 | 4 |
| E | 28–34, then 35–43 | 5, 6 |
| F | 44, 46–48, 45, 49–52, then 53–59 | 7, 8 |
| G | 60–66 | 9 |
| Demo app | 102 | 10 |

The PRs are then stacked 2 to 10 in number order. One problem to raise with the mentor: stage D needs the real keys to count as tested, so a strict rule would stop everything after task 24 until the credits are in.

## 4. Before round 0: what I have to do

- [ ] Test PR 2 with the "By hand" tables in files [01](../design/system/01-setup-first-request-and-keys-tasks-1-9.md) and [02](../design/system/02-key-check-request-log-and-cost-tasks-10-15.md), so I know what's there
- [x] The notes are on `main`, without a PR (my pick, 22 Dec)
- [ ] Say "start round 0"
- [ ] Not needed for round 0, but soon: buy the credits and put both keys in `.env`, and ask my mentor about the stage rule

## 5. Rules for every round

### Each agent's own folder

| Thing | Rule |
|---|---|
| Folder | A git worktree with its own branch, made from the round's PR branch |
| Test database | `TEST_DATABASE_URL` points at its own, like `llm_gateway_test_102`. Built in round 0 |
| Running a gateway | Its own settings file (`SETTINGS_FILE`), its own database and a port from 8010 up. Port 8000 is mine |
| `.env` | A new one with a throwaway `GATEWAY_KEY_SECRET`. **The real company keys are never copied into an agent's folder** |
| Graphify | The graph isn't in git, so the agent is given the path in the main folder (`--graph …/graphify-out/graph.json`). It shows the code from before the round |
| Setup | `uv sync` in `backend/`, `npm install` in `frontend/` |

### Which agent gets which model

Each task runs on its own model and effort from `tasks.md`. Neighbours with the same model and effort share one agent. The only exception is 17: it shares 16's agent, so it runs a step higher than it needs.

### How agents never touch the same file

Before agents run side by side, a subagent makes one small **set-up commit**. It adds what they would otherwise add themselves:

- new libraries in `pyproject.toml` and `package.json` (and their lock files)
- empty files for new dashboard addresses, already connected in `main.py`
- empty pages, already connected in `App.tsx`

After that, `main.py`, `models.py`, `App.tsx` and the library files belong to one agent only until the agents are joined. Each round's table says who owns which files.

### Order of the table changes (Alembic)

`0001` to `0004` exist. Each new one follows the one before, and no two are ever made at the same time.

| # | Round | Task | What changes | Made by |
|---|---|---|---|---|
| `0005` | 0 | Fix 4 | `apps`: the name is unique by letters and digits only, and needs at least one | Orchestrator |
| `0006` | 1 | 16 | New: `budgets`, `budget_months` | Subagent |
| `0007` | 1 | 18 | `requests`: `reserved_amount`, `budget_month_id` | Orchestrator |
| `0008` | 1 | 21 | `parts`: `demo_cost` | Subagent |
| `0009` | 2 | 28 | New: `people` | Subagent |
| `0010` | 2 | 29 | New: `logins` | Key-task agent |
| `0011` | 3 | 35 | New: `audit_records`, and the rule that refuses changing or deleting one | Key-task agent |
| `0012` | 4 | 44 | New: `developers`, `developer_app`. `apps`: the three limits | Subagent |

Tasks not in this table change no tables. If one seems to need it, the agent stops and asks.

### Where this plan differs from the design files

My 22 Dec picks from the planning session. In round 0 they're written into the design files, so that agents read the right thing.

| Pick | Changes |
|---|---|
| A request saves which budget month holds its money: `budget_month_id` on `requests`, empty if nothing was reserved | Schema, files 03 and 09 |
| The address for Northwind's mode is for admins only from task 31. Task 60 adds the audit record | Files 02, 05, 09 |
| A request's page shows every part there is. In Phase 1 a request that went to the backup has one part, plus the line "OpenAI was marked down" | File 09, task 66 |
| A new budget month is added whenever the budget is used: before a request, when the gateway starts, and when a page shows the budget. No background job | File 03 |
| The Apps list says "unused 3 months" only if no request passed a budget check at any company | File 08 |

### Where the code easily goes wrong

The [code rules](code-rules.md) count for every task. These are the spots where a reviewer would look first. The orchestrator copies a task's line into the subagent's instructions.

| Tasks | Watch out for |
|---|---|
| 18, 19, 20 | `handle_chat` in `gateway.py` is already 50 lines. The money steps are functions in `budgets.py`, and `gateway.py` only calls them. The budget row is never locked while a company is being asked |
| 21 | One place picks the price that's charged. Not an "if demo" in several files |
| 22, 23, 24 | One function brings a budget up to date. The request, the start of the gateway and the pages all call that one |
| 25, 26 | One HTTP client per company, not one per request. Only what both really share goes in `base.py` |
| 28, 29 | Hashing a password is slow on purpose. It runs in a thread, or every other request waits |
| 31 | One role check that addresses plug in. Not the same lines in each address |
| 32, 33 | One function in `src/api.ts` for calling the gateway and its errors. Pages don't repeat it |
| 35 | A plain function. No event system, no base class |
| 36–41 | The actions share how a person is found, locked and recorded. Each action stays its own short function. No general "action" machine |
| 42, 43, 53, 65 | One query for the whole list, not one per row. The database filters and limits. 65 doesn't load prompts and replies |
| 45, 49–52 | They come late and reuse a lot: names from `app_names.py`, keys from `keys.py`, the helper from 35 |
| 62 | Choosing the company is a function in `outages.py`. `gateway.py` only asks it |
| 54, 56–59 | Shared pieces in `src/shared/`. Totals are worked out while drawing, not kept in state |
| 102 | One small server and one page. No framework it doesn't need |

### Every stop

1. All tests pass on the joined branch: `./test.sh`.
2. Each task was reviewed against the [code rules](code-rules.md) and fixed right after it was built, also with `/code-review medium` by a subagent that didn't write it (every task from round 3 on). `/simplify` has run once on the joined PR. All tests ran again after that.
3. I get the review note, `notes/review/pr-N.md`. It isn't committed. It also says what was simplified, and what a reviewer may still ask about.
4. The walkthrough, then my "By hand" checks, then the quiz (short questions, covering every feature the round built).
5. The PRs stay drafts until I mark them ready.

## 6. Round 0: fixes on PR 2

**Order:** merge `main` into PR 2 → test database → clean-ups C1 to C7 → fixes F1 to F7. C8 is already done. One commit each. One agent, so no clashes. Orchestrator, Opus, high.

**First, merge `main` into PR 2**, now that the notes are on `main`. 6 files were changed both there and on PR 2: `.gitignore`, `AGENTS.md`, and 4 notes that also moved (decisions log, ideas changelog, task notes, tasks). They're merged by hand, line by line. `notes/review/` is added to `.gitignore`. The comment at the top of `backend/app/models.py` gets the schema's new path, `notes/design/07-schema.md`: that's code, so it goes on PR 2.

**Then, a test database per agent.**

- `TEST_DATABASE_URL` is read from the environment. Without it, `llm_gateway_test` as now. If the database doesn't exist, it's made.
- The address is written in 3 test files today (`conftest.py`, `test_batch2_endpoint.py`, `test_health_and_settings.py`). It will be in one.
- The tests empty every table the code knows about, instead of a list that each round has to change.
- Check: two full test runs at the same time, on two databases, both pass.

| Fix | What | Files | Tests to write |
|---|---|---|---|
| F1 | `gpt-6-luna` instead of `gpt-4.1-nano`, also as backup | `settings.yaml` and the tests that name the model | The models that load, and their backups |
| F2 | Accept a list of text parts | `chat_format.py` | Accepted and joined. A part that isn't text: 400 |
| F3 | Refuse streaming | `chat_format.py` | `stream: true`: 400, saved as refused, nothing sent. `stream: false` works |
| F4 | App names: letters and digits only | New `app_names.py`; `models.py`, `seed.py`, `0005` | "Survey chat", "survey-chat", "SURVEY CHAT!" are one name. "!!!" and "invalid" are refused. The database refuses it too |
| F5 | Fill Companies once the database is back | `companies.py`, `main.py` | Start with the database down, bring it up: filled without a restart |
| F6 | The error text and **Try again** | `App.tsx`, `App.test.tsx` | The text shows. **Try again** loads the page |
| F7 | A company that isn't connected: 501, saved as refused | `gateway.py`, `errors.py` | Code, words, a refused row, no part |

F1 to F6 are the six in file 01, section 10. F7 is the one in file 02.

**I check:** the "By hand" tables of files 01 and 02 again, the 7 fixes, and that `./test.sh` still passes after the clean-ups. Then I mark PR 2 ready.
**I can explain:** section 12 of files 01 and 02.

### The 8 clean-ups (my OK, 22 Dec)

Found by reading PR 2's code against the [code rules](code-rules.md). None is a bug, and none may change what the gateway does. They come before the fixes, so the new checks (C6, C7) also cover the fixes.

| # | What a reviewer would see | Small fix |
|---|---|---|
| C1 | A build file is in git: `frontend/tsconfig.tsbuildinfo` | Take it out, add it to `.gitignore` |
| C2 | `main.py` lets other web addresses call the gateway (CORS). Nothing uses it: the dashboard goes through Vite | Remove it |
| C3 | Test settings are written out again in 2 test files, though `tests/helpers.py` has them | Use the helper. Done together with the test database |
| C4 | `scripts/test_northwind.py` is named like a test but isn't one, and a real request now does the same | Delete it, and take line 6 out of the "By hand" table in file 01 |
| C5 | 12 comments in `backend/app` point to a question number, like "(Q86)" | Write the reason instead |
| C6 | `./test.sh` never checks the frontend's types, so a type mistake goes unseen | Add `tsc --noEmit` to it |
| C7 | Nothing checks unused code, long functions or style by itself | Add Ruff, a checker for Python, to the development tools and `./test.sh`: its standard rules, plus the one for functions that are too long. It only reports, it doesn't reformat files |
| C8 | `AGENTS.md` says one commit per batch, but the batches are gone. PRs of 1,000 lines are hard to review | One commit per task. **Done 22 Dec** in `AGENTS.md` and in the agents' instructions |

## 7. Round 1: budgets and Survey chat (the trial)

Design: [03 Budgets](../design/system/03-budgets-tasks-16-24.md), [10 Survey chat](../design/system/10-survey-chat-task-102.md)

```mermaid
flowchart LR
    A[16, 17<br/>subagent] --> B[18 → 19 → 20<br/>with me]
    A --> C[102<br/>subagent]
    B --> D[21<br/>subagent]
    C --> D
    D --> E[22 → 23 → 24<br/>subagent]
```

- 18 needs the tables from 16 and the reply limit from 17. 19 needs 18, 20 needs 19.
- 102 only needs the gateway and a key, so it can run next to 18–20.
- 21 and 22–24 change the budget code from 18 and 19, so they wait for them, and for me to be done with 20.

| Task | Who | Model · effort | Files | Tables | Tests to write |
|---|---|---|---|---|---|
| **16** Budget tables | Subagent A | Sonnet · medium | `models.py`, `scripts/seed.py` (a Northwind budget and its first month) | `0006` | `test_budget_tables.py`: a second budget, or a second month on the same date, is refused. The seed makes both rows |
| **17** Short replies | Subagent A (runs on medium, with 16) | Sonnet · low | `settings.py`, `settings.yaml`, `chat_format.py`, `providers/base.py`, `providers/northwind.py`, `gateway.py` | None | `test_reply_length.py`: stops at 500, runs longer when asked, capped at 4,000, `finish_reason` says it was cut |
| **18** Check and reserve | Orchestrator, with me | Opus · xhigh | New `budgets.py`; `gateway.py`, `request_log.py`, `errors.py`, `models.py` | `0007` | `test_budget_reserve.py`: two at once, money for one: exactly one passes. 20 at once: never overspent. Reserved equals the waiting requests. "no budget for …". Other apps and companies aren't affected |
| **19** Settle | Orchestrator, with me | Opus · high | `budgets.py`, `gateway.py`, `parts.py` | None | `test_budget_settle.py`: spent goes up by exactly the cost, reserved back to 0. A forced error in the middle saves neither half. The log added up equals spent. A failed request releases everything |
| **20** Crash recovery | Orchestrator, with me | Opus · high | New `crash_recovery.py`; `main.py` | None | `test_crash_recovery.py`: failed, "gateway crashed", money released, part's tokens empty. Twice changes nothing. Database down at start: it runs when the database is back, and leaves requests from this run alone |
| **102** Survey chat | Subagent B | Sonnet · medium | New folder `demo/survey_chat/` (server, page, `.env.example`, its own `pyproject.toml`, tests); `test.sh` | None | The list in file 10, section 11, on a stand-in gateway |
| **21** Demo prices | Subagent C | Sonnet · high | `parts.py`, `budgets.py`, `models.py` | `0008` | `test_demo_prices.py`: demo list: both costs, demo charged, and the demo price used to reserve. Real list: demo cost empty. No address changes the list |
| **22** Monthly top-up | Subagent D | Opus · high | New `top_ups.py`; `budgets.py`, `clock.py`, `settings.py`, `main.py` | None | `test_top_ups.py`: $20 + $50 = $70. 15 Dec to 15 Jan. The 31st. Two missed months. A request waiting across the date: the old month pays, the rest moves on, no money lost or spent twice |
| **23** Unused: it stops | Subagent D | Opus · high | `top_ups.py` | None | Same file: no new month after 3 unused months. What's left can still be spent |
| **24** Starts again | Subagent D | Opus · high | `top_ups.py`, `budgets.py` | None | Same file: added that day, the request passes, next month on that date. Not enough even then: refused, nothing added. A request from the same day's old month settles in the old month |

**Side by side:** the orchestrator (18–20) and subagent B (102).

| Owner | Files |
|---|---|
| Orchestrator | Everything in `backend/` |
| Subagent B | `demo/survey_chat/` and `test.sh`, nothing else |

**Branches:** 16–20 go to `pr-3a-budget-core`. 21–24 go to `pr-3b-demo-prices-and-top-ups`, which starts from PR 3a once 20 is done. 102 starts from PR 3a after 17 and goes to `pr-10-survey-chat`. At the end PR 3a is merged into PR 3b if it changed, PR 3b is merged into PR 10, and all tests run there.

**I check:** the "By hand" table of file 03 (18, 19 and 20 matter most). For Survey chat: make the app with the seed script, then the lines of file 10 that don't need the dashboard or a real key. **102 isn't ticked yet:** its "Done when" needs the dashboard (round 5).

**I can explain:** why check and reserve are one step, each letter of ACID with an example, why the old month pays, why a request remembers its budget month, why Survey chat has its own server.

**After this round I decide:** go on with subagents, or back to one agent.

## 8. Round 2: real companies, sign-up and login

Design: [04 Real companies](../design/system/04-real-companies-tasks-25-27.md), [05 Sign-up, login and roles](../design/system/05-sign-up-login-and-roles-tasks-28-34.md)

```mermaid
flowchart LR
    S[Set-up commit] --> A[28<br/>subagent]
    A --> B[29 → 30 → 31<br/>with me]
    S --> C[25 → 26 → 27<br/>subagents]
    S --> D[32 → 33<br/>subagents]
    S --> E[34<br/>subagent]
    B --> J[Join and check together]
    C --> J
    D --> J
    E --> J
```

- 29 needs the people from 28. 25–27 don't need 28 and touch other files, so they start at the same time.
- Signing up also logs the person in. The logins table only comes in 29, so **29 adds that last step to sign-up**.
- 32 is built against the login addresses the set-up commit fixes, with stand-ins, so it doesn't wait for 28–31. 33 needs 32's login state. 34 only needs the colours and its test page, which the set-up commit makes.
- 32 and 33 are only ticked after joining, checked against the real login.
- **Set-up commit:** the libraries for hashing (Argon2) and for calling the companies, on `pr-4-real-companies`. `pr-5-login-and-roles` starts from there, so both have them. Also the exact login addresses and field names, written as types in `src/api.ts` from file 05, section 6 (which leaves the addresses open): 28–31 and 32–33 both follow them. And what the screens need: their libraries, `src/theme.css` with v5's colours and font, and an empty test page for 34, connected in `App.tsx`.

| Task | Who | Model · effort | Files | Tables | Tests to write |
|---|---|---|---|---|---|
| **28** Sign-up | Subagent A | Opus · medium | New `people.py`, `passwords.py`, `dashboard_login.py`; `models.py`, `main.py` | `0009` | `test_sign_up.py`: first is admin, second waits. Taken name or email, also at the same moment, also for "first". Capitals don't count. 8 characters. No readable password |
| **25** OpenAI | Subagent B | Sonnet · high | New `providers/openai.py`; `providers/__init__.py` (also says which key is missing) | None | `test_openai.py`, on a stand-in: pieces become one reply, reported tokens on the part, an error is "provider failed", thinking off, `temperature` ignored, a missing key |
| **26** Anthropic | Subagent B | Sonnet · high | New `providers/anthropic.py`; `providers/__init__.py`, `gateway.py` and `errors.py` (501 goes away) | None | `test_anthropic.py`: system messages in their own field, same reply shape, the limit is always sent |
| **27** Keys never leak | Subagent C | Opus · high | New `key_cleaning.py`; `providers/base.py`, `parts.py` | None | `test_no_key_leaks.py`: companies that repeat the key in an error. The replies, the request log and the server log contain neither key |
| **29** Login | Key-task agent, I follow | Opus · high | New `logins.py`; `dashboard_login.py`, `models.py` | `0010` | `test_login.py`: right, wrong, unknown (same words), waiting, removed. Two devices. Sign-up logs in |
| **30** Log out, logins that end | Key-task agent, I follow | Opus · medium | `logins.py`, `dashboard_login.py` | None | Same file: a logged-out login is refused. Over a day: refused. An hour: works, and "last used" moves |
| **31** Role check | Key-task agent, I follow | Opus · high | New `role_check.py`; `dashboard_login.py`, `dashboard_companies.py` (the mode address) | None | `test_role_check.py`: goes through **every** dashboard address by itself: no login, waiting, and viewer on admin addresses are refused |
| **32** Login screens | Subagent D | Sonnet · medium | `src/api.ts`, new `src/pages/Login.tsx`, `SignUp.tsx`, `Waiting.tsx`; `App.tsx`, `vite.config.ts`, `package.json` | None | Each message and link. Approved while waiting: the dashboard opens without reloading |
| **33** Dashboard frame | Subagent E | Sonnet · high | New `src/Shell.tsx`; `src/theme.css`, one file per page in `src/pages/`; `App.tsx`. The task 4 page goes away | None | 7 pages for an admin, 6 for a viewer. The Audit address as a viewer. "You've been logged out". Landing on the preview, with its label |
| **34** Pop-ups, confirm box | Subagent F | Sonnet · medium | New `src/shared/PopUp.tsx`, `ConfirmBox.tsx`, and a test page | None | Three messages fade and don't pile up. The box acts only on Confirm |

33 needs more effort than 32 and 34, so each of the three gets its own subagent. 33 follows 32, and 34 runs next to them.

**Side by side:** subagent A (28) then the key-task agent (29–31), next to subagents B then C (25–27), D then E (32–33) and F (34).

| Owner | Files |
|---|---|
| Subagent A, then the key-task agent | `main.py`, `models.py`, `people.py`, `passwords.py`, `logins.py`, `role_check.py`, `dashboard_*.py` |
| Subagents B, C | `providers/`, `key_cleaning.py`, `gateway.py`, `errors.py`, `parts.py` |
| Subagents D, E | `frontend/`, except F's files |
| Subagent F | `src/shared/` and the test page |

**Branches:** 25–27 go to `pr-4-real-companies`, 28–34 to `pr-5-login-and-roles`. PR 4 is merged into PR 5 when both are joined, and all tests run there.

**I check:** the "By hand" table of file 05, with two browsers. There's no Approve button yet, so I approve the second person in the database: `update people set status = 'approved' where username = '…';`. File 04's table only when the keys are in (section 12).

**I can explain:** hash or encrypt, why the backend checks roles, why logins are rows, why replies are received in pieces, one adapter per company.

## 9. Round 3: audit and people

Design: [06 Audit and people](../design/system/06-audit-and-people-tasks-35-43.md)

```mermaid
flowchart LR
    A[35<br/>with me] --> S[Set-up commit]
    S --> B[36, 37 → 38 → 39, 41 → 40<br/>lane 1]
    S --> C[43<br/>lane 2]
    B --> D[42<br/>lane 1]
    C --> D
```

- Every change uses the helper from 35, so nothing starts before it.
- 39 and 41 share a model, so one agent builds both. 40 comes after 39, because removing someone uses the "always one admin" check from 39.
- 42 comes last: its buttons need all the actions, and "Recent changes" uses the list from 43.
- **Set-up commit:** empty `dashboard_people.py` and `dashboard_audit.py`, connected in `main.py`, and the address of the Person page in `App.tsx`.

| Task | Who | Model · effort | Files | Tables | Tests to write |
|---|---|---|---|---|---|
| **35** Change and record together | Key-task agent, I follow | Opus · high | New `audit.py`; `models.py` | `0011` | `test_audit.py`: the audit save fails: no change. The change fails: no record. Changing or deleting a record in the database is refused |
| **36** Approve | Lane 1, agent A | Sonnet · medium | `people.py`, `dashboard_people.py` | None | `test_people_actions.py`: a viewer after approval, in the audit. A viewer calling it is refused. Two admins at once: the second is told |
| **37** Reject | Lane 1, agent A | Sonnet · medium | `people.py`, `dashboard_people.py`, `dashboard_login.py` (the "blocked" message) | None | Can't log in. Same name, or a new name with that email: blocked. Rejected while waiting: logged out |
| **38** Unblock | Lane 1, agent B | Haiku · medium | `people.py`, `dashboard_people.py` | None | Can sign up again. The earlier rejection is still in the audit |
| **39** Roles, last admin | Lane 1, agent C | Opus · medium | `people.py`, `dashboard_people.py` | None | Both ways. The only admin is refused. Two admins demote each other at once: one is left |
| **41** New password | Lane 1, agent C | Opus · medium | `people.py`, `logins.py`, `dashboard_people.py` | None | New works, old fails, all logins end. No password in the audit |
| **40** Remove, bring back | Lane 1, agent D | Sonnet · high | `people.py`, `logins.py`, `dashboard_people.py` | None | All logins end at once. Name and email stay taken. Back as a viewer. The only admin can't be removed |
| **43** Audit page | Lane 2, agent E | Sonnet · medium | `dashboard_audit.py`, `src/pages/Audit.tsx` | None | Each filter narrows the list. 50, then "Load more". A viewer is refused |
| **42** People and Person pages | Lane 1, agent F | Sonnet · medium | `dashboard_people.py`, `src/pages/People.tsx`, `Person.tsx` | None | The right buttons per status. The box before final actions. No buttons and no "Recent changes" for a viewer |

**Side by side:** lane 1 owns `people.py`, `logins.py`, `dashboard_people.py`, `dashboard_login.py`. Lane 2 owns `dashboard_audit.py` and `Audit.tsx`. 43 is only ticked after lane 1 is done, because its "Done when" needs the changes from 36–41 in the list.

**Branch:** `pr-6-audit-and-people`.

**I check:** the "By hand" table of file 06, with two browsers. Also: approve someone who's on the Waiting screen, this time with the button (task 32's last line).

**I can explain:** what "both or neither" protects against, why even admins can't edit the audit, why people are marked removed and not deleted, how two admins can't demote each other at once.

## 10. Round 4: apps, keys, outage switch, request pages

Design: [07 Apps, developers and keys](../design/system/07-apps-developers-and-keys-backend-tasks-44-52.md), [09 Outage switch and request pages](../design/system/09-outage-switch-and-request-pages-tasks-60-66.md)

```mermaid
flowchart LR
    A[44<br/>subagent] --> S[Set-up commit]
    S --> B[46 → 47 → 48<br/>with me]
    S --> C[60, 61 → 62 → 63<br/>lane 1]
    S --> D[65, 66<br/>lane 2]
    C --> E[64<br/>lane 2]
    D --> E
    B --> F[45 → 49 → 50 → 51 → 52<br/>after lanes 1 and 2]
    E --> F
```

- 46–48 need an app without a key, which 44 makes.
- 62 needs the switch from 61. 63 needs 62. 64 needs 60 and 61.
- 50 needs creating and cancelling a key (46, 48). 51 needs cancelling (48).
- **Set-up commit:** empty `dashboard_keys.py`, `dashboard_budgets.py` and `dashboard_requests.py`, connected in `main.py`. The address of a request's page in `App.tsx`. The two new errors in `errors.py` ("app deleted", "both companies are down"). The three key refusals move from `gateway.py` into `key_check.py`, with no change in behaviour, so that 51 and 62 don't both change `gateway.py`.

| Task | Who | Model · effort | Files | Tables | Tests to write |
|---|---|---|---|---|---|
| **44** Add an app | Subagent A | Opus · medium | New `apps.py`, `developers.py`, `dashboard_apps.py`; `app_names.py`, `models.py`, `main.py` | `0012` | `test_add_app.py`: no developer, a missing amount, "!!!", taken, deleted, old and "invalid" names. All parts saved. A forced error saves nothing. A viewer is refused |
| **46** Create a key | Key-task agent, I follow | Opus · high | New `keys.py`; `dashboard_keys.py` | None | `test_keys.py`: the new key works. A second is refused, also at the same moment. Only the id in the audit. A viewer is refused |
| **47** See a key | Key-task agent, I follow | Opus · medium | `keys.py`, `dashboard_keys.py` | None | Same file: two looks, two records. The record is saved before the key is sent. A viewer gets only the start |
| **48** Cancel a key | Key-task agent, I follow | Opus · medium | `keys.py`, `dashboard_keys.py` | None | Same file: the old key is refused, a new one works, old requests still show theirs. Cancelled keys are listed with who and when |
| **60** Mode in the audit | Lane 1, agent B | Sonnet · medium | `dashboard_companies.py` | None | `test_outage_switch.py`: old and new mode in the audit. A viewer is refused (locked since 31) |
| **61** Outage switch | Lane 1, agent B | Sonnet · medium | New `outages.py`; `dashboard_companies.py` | None | Same file: down and up saved with who. Northwind refused. The audit fails: the switch doesn't change |
| **62** To the other company | Lane 1, agent C | Opus · high | `outages.py`, `gateway.py` | None | `test_marked_down.py`, on stand-ins: Anthropic answers and only its budget is charged. Not enough: refused, nothing sent. Up again: OpenAI. Both down: 503 |
| **63** "Found down" | Lane 1, agent D | Sonnet · high | `outages.py` | None | Same file: 5 requests, 2 records. A new outage: 2 more. 50 at once: 2. A restart: none extra |
| **65** Requests page | Lane 2, agent E | Sonnet · medium | `dashboard_requests.py`, `src/pages/Requests.tsx` | None | `test_requests_list.py` and a page test: 10 mixed requests, 10 rows matching the database. Unknown key. Deleted app. The "backup" mark |
| **66** Request page | Lane 2, agent E | Sonnet · medium | `dashboard_requests.py`, `src/pages/RequestPage.tsx` | None | Costs add up. One part plus "OpenAI was marked down". A made-up two-part request shows both. Refused, failed and running requests |
| **64** Companies page | Lane 2, agent F | Sonnet · medium | `src/pages/Companies.tsx`, `dashboard_companies.py` (the list) | None | The box before Mark down, none before Mark up. No buttons for a viewer |
| **45** Rename | Agent G | Haiku · medium | `apps.py`, `dashboard_apps.py` | None | `test_app_changes.py`: old requests show the new name, keep their IDs. The old name stays taken for others. The app itself can go back |
| **49** Add a developer, change an email | Agent H | Sonnet · medium | `developers.py`, `dashboard_apps.py` | None | `test_developers.py`: one developer on two apps. A new name replaces the old, in the audit. A changed email shows everywhere. A taken one is refused |
| **50** Remove a developer | Agent I | Sonnet · high | `developers.py`, `keys.py`, `dashboard_apps.py` | None | Same file: old key refused, new key made. No working key: none made. The only developer. Gone from the list, still in the audit |
| **51** Delete an app | Agent J | Opus · medium | `apps.py`, `key_check.py`, `top_ups.py`, `dashboard_apps.py` | None | `test_app_changes.py`: "app deleted", not "key cancelled". No key, no top-up, no developers. The name stays taken. A running request still finishes |
| **52** Set budgets | Agent K | Opus · high | `budgets.py`, `dashboard_budgets.py` | None | `test_set_budgets.py`: separate amounts, old and new in the audit. $35 left stays $35, then $55. This month still shows $50 added |

**Side by side:** the key-task agent and two lanes.

| Owner | Files |
|---|---|
| Key-task agent | `keys.py`, `dashboard_keys.py`, `main.py`, `models.py`, `App.tsx` |
| Lane 1 | `outages.py`, `gateway.py`, `dashboard_companies.py` (until 61 is joined) |
| Lane 2 | `dashboard_requests.py`, its pages, and `dashboard_companies.py` only after 61 is joined |

45 and 49–52 share `apps.py` and `dashboard_apps.py`, so they run one after the other.

**Branches:** 44–52 go to `pr-7-apps-backend`. 60–66 go to `pr-9-outage-and-requests`, which starts from PR 7 after the set-up commit. At the end PR 7 is merged into PR 9, and all tests run there.

**I check:** the "By hand" tables of files 07 and 09. The app actions have no buttons until round 5, so I call them with curl and my login cookie: the review note has the commands. 62 with real companies waits for the keys.

**I can explain:** why removing a developer changes the key, why every look is recorded, why an old name stays taken, why only 2 "found down" records, why the answering company's budget pays.

## 11. Round 5: Apps screens, then the whole demo

Design: [08 Apps screens](../design/system/08-apps-screens-tasks-53-59.md)

```mermaid
flowchart LR
    S[Set-up commit] --> A[53 → 54 → 55<br/>lane 1]
    S --> B[56 → 57 → 58 → 59<br/>lane 2]
    A --> C[Join, then Survey chat<br/>with the dashboard]
    B --> C
```

- 54 opens the app's page after saving, which is 56. 54 is ticked after both lanes are joined.
- **Set-up commit:** empty `dashboard_app_list.py` and `dashboard_app_page.py`, connected in `main.py`, and the address of an app's page in `App.tsx`.

| Task | Who | Model · effort | Files | Tables | Tests to write |
|---|---|---|---|---|---|
| **53** Apps list | Lane 1, agent A | Sonnet · medium | `dashboard_app_list.py`, `src/pages/Apps.tsx` | None | All apps, deleted marked. Typing filters. Same list for a viewer. "unused 3 months" only if unused at every company |
| **54** New app form | Lane 1, agent B | Sonnet · high | New `src/pages/NewAppForm.tsx`; `Apps.tsx` | None | Two developers and all budgets are sent. Each refusal shows, and what was typed stays. Save pressed twice: one app |
| **55** Key search | Lane 1, agent C | Opus · medium | `dashboard_app_list.py`, `keys.py`, `Apps.tsx` | None | Nothing about keys while typing. Enter finds the app, one record per match, no full key. Too short: refused. **A viewer is refused** (my rule, 20 Dec) |
| **56** Details and Key | Lane 2, agent D | Sonnet · medium | `dashboard_app_page.py`, `src/pages/AppPage.tsx`, new `src/pages/app/Details.tsx`, `KeySection.tsx` | None | Create, show, copy, cancel, rename, delete. The box first. For a viewer the full key isn't in what the page received |
| **57** Developers | Lane 2, agent D | Sonnet · medium | New `src/pages/app/Developers.tsx` | None | Add, change an email, remove. A taken email shows a message. The box says a new key will be made |
| **58** Budgets | Lane 2, agent D | Sonnet · medium | `dashboard_app_page.py`, new `src/pages/app/Budgets.tsx` | None | Numbers match the database, also with money held in the old month. Reserved goes up and back to 0. "Demo prices" |
| **59** Deleted app | Lane 2, agent E | Haiku · medium | New `src/pages/app/DeletedApp.tsx`; `AppPage.tsx` | None | No buttons, no way back |

**Side by side:** lane 1 owns `Apps.tsx`, `NewAppForm.tsx`, `dashboard_app_list.py`, `keys.py`. Lane 2 owns `AppPage.tsx`, `src/pages/app/`, `dashboard_app_page.py`.

**Branch:** `pr-8-apps-screens`.

**I check:**

1. The "By hand" table of file 08, as admin and as viewer, next to v5.
2. **Survey chat's last check:** add the app and its key in the dashboard, answer a question, and see the request under Survey chat. Only now is 102 ticked. Then the rest of file 10's table.
3. `./test.sh`, then the "By hand" tables of files 01 to 10 once.
4. The demo steps from section 2, from start to end.

**I can explain:** why the full key isn't in the page until Show, why key search runs only on Enter, why hiding a button isn't protection.

## 12. What waits for the real keys and credits

| Waits | Until the keys are there | With the keys |
|---|---|---|
| 25, 26 | Built and tested on stand-ins | One request to each. Tokens match the company's usage page |
| 27 | Tested with pretend keys | A search for both real keys: nothing found |
| 62 | Tested on stand-ins | OpenAI marked down, Anthropic answers |
| The last 2 lines of Survey chat's table | Runs on `northwind-1` | `MODEL=gpt-6-luna`, once normal and once with OpenAI down |

- **Nothing else waits.** Rounds 3, 4 and 5 don't need a real company.
- These tasks aren't done, and Phase 1 isn't complete, until I've tested them with the real keys.
- If the keys aren't in at the end of round 2, I give a separate OK to go on. PR 4 stays a draft.
- When they arrive, I test all four rows in one sitting. A fix goes on the branch it belongs to and is merged up.
- Best before the end of round 2, so a surprise from a real company shows up before the practice run.
- `./test.sh` never calls a real company, so it never costs anything.

## 13. Small choices by the AI

Not picked by me. Any of them can change.

- The company adapters call OpenAI and Anthropic directly over HTTP (`httpx`), not with their own libraries. Those try again by themselves by default, and Phase 1 has no retry.
- `react-router` for the dashboard's page addresses.
- `max_tokens` that isn't a whole number above 0 is a bad request.
- Crash recovery only touches requests that this run of the gateway didn't start.
- The database refuses changing or deleting single audit rows. Emptying the whole table isn't blocked, because the tests need it.
- `/simplify` once per PR, and `/code-review medium` only on PRs 3a, 3b, 5 and 7, to save usage. From round 2, `/code-review` runs per task instead of once at the end (23 Dec). From round 3, on every task in every PR (23 Dec, my pick).
- New test files are named after what they test, not after a batch, because the batches are gone.
- Survey chat has its own `pyproject.toml`: it's a separate product.
- The new file names in the tables above.

## 14. Risks

| Risk | What I do about it |
|---|---|
| **Time.** 52 tasks in 5 rounds before Thursday. The slow part is my testing and understanding, not the building | Must-haves are clear, the cut list is ready, and I'm asked at the start of a round. Moving the demo is my call |
| The dashboard only becomes useful in round 5. If it slips, there's no way to add an app on screen | Rounds 1 to 4 can still be shown with the seed script, curl, and the Requests and Companies pages |
| The keys come late, and a real company behaves differently from the stand-in | Test all four rows as soon as they're in. Otherwise Northwind |
| Northwind on "never starts" or "stops halfway" holds the app's money until a restart. The timeout is Phase 2 | Don't use those two in the demo. A restart releases the money |
| ui-sdk is still a beta (`0.1.0-beta.26`) | Fix the exact version. If a part doesn't work, a plain one that looks like v5 |
| Stacked PRs: a fix on a low branch travels through up to 9 others | Merge up after each round, and run all tests on the top branch |
| Merging `main` (with the notes) into PR 2: 6 files changed on both sides | Done first in round 0, by hand, and I look at the result |
| `0005` fails if two app names in my database are now the same | Checked 22 Dec: there's only "App 1" |

## 15. Flagged, not built

- Slowing down someone who guesses passwords (from file 05). It's in none of my notes.
- OpenAI's newer name for the reply limit, `max_completion_tokens`. An app that sends it gets the short limit, because extra settings are ignored.
