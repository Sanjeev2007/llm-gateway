# Implementation plan: the Phase 1 feedback (tasks 114–144)

> Written 24 Dec 2026 by AI from my picks, the design file and the code on `main`. **Each round is built only when I say so.** Rounds 6 and 7 are done (25 Dec), also the real database (124). Round 8 is being built. All on `phase-1-review`.
> It says **in what order, by whom and in which files**. How each part works is in the [design file](../design/system/11-phase-1-feedback-tasks-114-144.md). The "Build" and "Done when" lines are in [tasks](tasks.md). How rounds run is in [building-workflow](building-workflow.md).
> The plan for Phase 1 itself (rounds 0–5) is [implementation-plan](implementation-plan.md). Phase 2 gets its own plan later: its open questions come first.
> If this plan and the [decisions log](../log/02-decisions-log.md) disagree, the log wins.

## 1. The rounds in one picture

```mermaid
flowchart LR
    R6["Round 6<br/>Folders and names<br/>114–116"] --> R7["Round 7<br/>Tables and look<br/>117–123, 125–129, 132"]
    R7 --> S{{"I say go"}}
    S --> D["124<br/>The real database,<br/>in place"]
    D --> R8["Round 8<br/>Search and pages<br/>130, 131, 133–141"]
    R8 --> R9["Round 9<br/>Clean-up, last check<br/>142–144"]
    R9 --> M["My turn: go through<br/>the code, test by hand"]
    M --> P["One PR to main"]
```

- The numbers go on from Phase 1's rounds 0–5, so **round 6 is the first round here**. The database comes right after it.
- Folders and names go first (my pick, 24 Dec): the database work changes nearly all of those files, and would otherwise change them twice.
- **One stop:** before the real database is changed. Everything else runs through.
- **I follow no task closely** (my pick, 24 Dec), so there are no notes in between. I go through everything at the end (section 9).

## 2. Branch and pull request

My picks, 24 Dec:

| What | Rule |
|---|---|
| Branch | `phase-1-review`, a new one from `main`. Its own folder: `~/projects/llm-gateway-worktrees/phase-1-review` |
| Subagents | Each has its own folder and branch, made from `phase-1-review`. The orchestrator joins them there |
| Commits | One per task, with its number. Fixes too |
| Pull request | **One**, from `phase-1-review` to `main`, after my test. Merged only when I say so |
| Phase 2 | The same way: one new branch, one PR |

Rule 7 in [AGENTS.md](../../AGENTS.md) still names the old branch `phase-1`, and rule 6 only covers tasks 44–66. Both get these lines when I say start, before the first subagent reads them.

## 3. Rules for every round

The rules in [building-workflow](building-workflow.md) stay: a test database and folder per agent, a separate review of each task, `/simplify` after joining, and `./test.sh` after each task. Added here:

- **Agents never get the real `.env`.** They work with a throwaway secret, so they can't open my real keys. They test each migration on a made-up database in the old format. **The orchestrator** runs it on the throwaway copy of `llm_gateway_phase1`, in the joining folder, and checks the "on the copy" lines.
- **Nothing touches `llm_gateway_phase1` before 124**, not even to try something.
- **Answers to the pages keep their field names in round 7.** Only the tables and the code behind them change. So the database lane and the look lane never need the same file. The one exception is one text, in 117.
- **Models** are on each task in `tasks.md`. All database tasks and 135 are Opus, everything else is Sonnet.
- **Models of the agents that check** (my pick, 24 Dec): a `/code-review medium` runs on the model of the task it reviews. `/simplify` after joining runs on Sonnet · high. Always set them, or they run on the orchestrator's Opus.

### Order of the table changes

One after another, never two at the same time.

| # | Task | What changes |
|---|---|---|
| None | 117 | Only code: nobody is deleted any more |
| `0013` | 118 | `ai_providers`, `apps`, `developers`, `app_developers`, and the rule that sets `modified_at` |
| `0014` | 119 | `dashboard_users`, `logins` |
| `0015` | 120 | `gateway_keys` with `key_fingerprint` |
| `0016` | 121 | `budgets`, `budget_months` |
| `0017` | 122 | `requests`, `request_attempts` |
| `0018` | 123 | `audit_records` |

No other task changes a table. If one seems to need it, the agent stops and asks.

### Where the code easily goes wrong

The orchestrator copies a task's line into the subagent's instructions.

| Task | Watch out for |
|---|---|
| 114 | `settings.py` finds the project folder by counting folders upwards, so moving it breaks `.env` and `settings.yaml` quietly. Alembic must still see every table. Three tests replace a function by its path (`app.keys.…`, `app.logins.…`, `app.gateway.…`) |
| 115 | `company_name` stays. It's a rename, so no test changes what it checks |
| 117 | A rejected person can still have a login from the Waiting page: it still has to end on unblock. Adding a known email must find the developer who is on no app |
| 118 | It sets the pattern for 119–123. The rule for "Survey chat" and "survey-chat", the check on allowed names and the limits' checks have to come along |
| 118 | Every test run first undoes all migrations. The new ones can't be undone, so the test set-up empties the test database instead. It must keep refusing a database without "test" in its name |
| 118–123 | The counter for new IDs. Forgotten, the first new row clashes with an old one |
| 119 | The login check changes and reads the row in one statement. That stays, or a deleted login could come back |
| 120 | Every place that makes a key also makes its fingerprint: `keys.py`, `seed.py`, and later the dummy script. No key in an error or a log |
| 121 | Money. The locks and their order stay as they are |
| 122 | Apps still get the text ID, and a request's page keeps its address. Only the links between tables become numbers |
| 123 | The rule that refuses changes to the audit is back before the transaction ends. Old developer emails are followed through later changes |
| 129 | "Wait until typing stops" becomes one shared hook. Round 8's searches use the same one with a shorter pause |
| 131, 134, 136, 138 | One shared function makes `%` and `_` plain characters. Lists never load all prompts and replies |
| 134 | The sentence exists once, in the audit's templates. The search is made from those, not typed again |
| 135 | One check on all People addresses, not a line in each |
| 137 | It's the only address that doesn't go through the shared role check. It needs its own, and a test for it |
| 138 | What's typed for a key search never goes into an address |
| 141 | The spending sum is the Apps page's own, not a second one |
| 142, 143 | Only the exact same code. Pieces that just look alike may stay apart. The list "Don't simplify these" counts |

## 4. Round 6: folders and names

| Task | Who | Files | Tests |
|---|---|---|---|
| **114** Folders | Agent A | Everything in `backend/app/`, and the imports in `tests/`, `scripts/` and `alembic/env.py` | The ones that exist, only imports changed |
| **115** "Providers", backend | Agent A | `backend/app/`, `settings.yaml`, tests | The same, only names changed |
| **116** "Providers", pages | Agent B, next to A | `frontend/src/` | The same, only names changed |

- 116 is built against the names in the design file's section 6. 115 and 116 are joined together, because the dashboard doesn't work with only one of them.

**Where today's files go** (the `dashboard_` in front is dropped):

| Folder | Files |
|---|---|
| `core/` | `settings`, `db`, `clock`, `errors`, `dashboard_errors`, `key_lock`, `key_cleaning`, `passwords`, `login_cookie`, `text`, `request_ids` |
| `models/` | `models.py`, split into one file per group of tables: providers, apps, people, keys, budgets, requests, audit. `from app.models import App` still works |
| `schemas/` | `chat_format`, and the 14 request bodies from the `dashboard_…` files, one file per subject |
| `services/` | `app_budgets`, `app_list`, `app_lookup`, `app_names`, `apps`, `audit`, `budgets`, `companies` (then `ai_providers`), `crash_recovery`, `developers`, `gateway`, `key_check`, `keys`, `logins`, `outages`, `parts`, `people`, `request_log`, `request_queries`, `role_check`, `top_ups`, and the folder `providers/` with the code that calls each one |
| `routers/` | The 12 other `dashboard_…` files |

`main.py` stays in `backend/app/`.

## 5. Round 7: tables and look

```mermaid
flowchart LR
    A[117] --> B[118 → 119 → 120 → 121 → 122 → 123]
    A --> G[127]
    C[125] --> D[126]
    C --> G
    C --> E[128]
    D --> F[129]
    G --> F
    E --> F
    T[132]
    B --> S{{I say go}}
    F --> S
    T --> S
    S --> R[124]
```

**Database lane** (one agent, Opus · high; a new one after 120 if it has read a lot)

| Task | Main files, besides the tests that name the tables | New tests |
|---|---|---|
| **117** | `services/people.py`, `services/developers.py`, and the unblock text in `pages/PersonPage.tsx` | In `test_people_actions.py` and `test_remove_developer.py` |
| **118** | `0013`, `models/`, `services/` for apps, developers and providers, `tests/conftest.py` | New `test_migrations.py`: a filled database in the old format, then each step. Every later task adds its part |
| **119** | `0014`, `models/people.py`, `services/logins.py`, `services/people.py`, `services/role_check.py` | Old passwords and open logins still work |
| **120** | `0015`, `models/keys.py`, `core/key_lock.py`, `services/key_check.py`, `services/keys.py`, `scripts/seed.py` | A request decrypts no key |
| **121** | `0016`, `models/budgets.py`, `services/budgets.py`, `app_budgets.py`, `top_ups.py` | Same amounts before and after |
| **122** | `0017`, `models/requests.py`, `services/request_log.py`, `parts.py`, `request_queries.py`, `crash_recovery.py`, and the routers for requests, Usage and Live map | Same counts and total cost |
| **123** | `0018`, `models/audit.py`, `services/audit.py`, `routers/audit.py`, and every service that adds a record | All 23 sentences as before. A change is refused |

In the code, each table's class gets the table's name in the singular: `AiProvider`, `GatewayKey`, `RequestAttempt`, `DashboardUser`.

**Look lane** (frontend only)

| Task | Who | Files |
|---|---|---|
| **125** Frame and lists | Agent C | `Shell.tsx`, `Shell.css`, `theme.css`, `shared/`, and the Requests, Apps and People pages |
| **126** App page | Agent D | `pages/AppPage.*`, `pages/app/` |
| **127** Request and person page | Agent E, after 117 | `pages/RequestPage.*`, `pages/PersonPage.*` |
| **128** The other pages | Agent F | The Audit, Providers, Usage, New app and login pages |
| **129** What's invalid | Agent G | A new `shared/useTypingPause.ts` and a shared check, then each form |

126–128 run side by side, so none of them changes `shared/` or `theme.css`. What they need there, they report, and one agent makes it.

**Timeframe** (Agent H, next to both): **132** makes `core/timeframe.py`, `shared/TimeframePicker.tsx` and their tests. No page uses it until round 8.

## 6. The stop, then 124: the real database, in place

**The same database is changed. No new one next to it.** For each table: make the new one inside it, move the rows over, drop the old one. My apps, people, requests and the apps' keys stay.

| # | Step | Who |
|---|---|---|
| 1 | Rehearse on a throwaway copy: all six migrations, then compare row counts, total cost and every budget. Check that each key still works and people can log in | Orchestrator |
| 2 | Tell me the result, and let me look at the copy's tables in TablePlus | Orchestrator, me |
| 3 | **"Go"** | Me |
| 4 | Stop the gateway. If I started it, I stop it | Orchestrator or me |
| 5 | Back up `llm_gateway_phase1` to a file with `pg_dump`, and check that it can be read | Orchestrator |
| 6 | Run `0013` to `0018` on it | Orchestrator |
| 7 | Compare with the backup again, log in, send one request on Northwind AI | Orchestrator |
| 8 | If anything is off: stop, tell me, and put the backup back only when I agree | Me |

- **It needs the secret in my `.env`**, because the fingerprints are made from the real keys. So it runs in the joining folder, on my computer, never in an agent's folder.
- **After this, the code on `main` no longer works with this database**, until the PR is merged. The demo runs from the `phase-1-review` folder until then.
- My demo files name old tables and old code, and aren't in git, so no agent sees them: `notes/review/demo_data.py`, `gateway_with_stand_ins.py`, and the settings file made from `settings.yaml`. They're updated here, and so is the [demo checklist](demo-checklist.md) (its folder, and the query on `companies`).
- **Until then, in the demo database:** don't unblock anyone, and don't take a developer off their only app. Today's code deletes the row, and the change would stop at the audit entry that names it.

## 7. Round 8: search and pages

**First commit** (Agent A, Sonnet · medium), before the lanes start. It holds everything they share:

- the new addresses and field names of design section 6, in `frontend/src/api.ts` and `test-gateway.tsx`
- a search box that waits half a second, on 129's hook, and one "Load more" for lists, taken from the Requests and Audit pages
- the backend function for "contains this text", where `%` and `_` are plain characters

After it, `api.ts` belongs to nobody. A lane that needs a change there asks the orchestrator.

| Lane | Tasks | Files only this lane changes | New tests |
|---|---|---|---|
| Dummy data | **130**, joined first | New `scripts/dummy_data.py`, `.env.example` | `test_dummy_data.py`: add, then remove, all counts as before. A dummy with an audit entry stays, as "removed" |
| Requests | **131** | `routers/requests.py`, `services/request_queries.py`, `pages/RequestsPage.*` | In `test_requests_page.py` |
| Audit | **133 → 134** | `routers/audit.py`, `services/audit.py`, `pages/AuditPage.*` | In `test_audit_page.py`: the search's sentence equals the page's, for all 23 |
| People | **135 → 136 → 137** | `routers/people.py`, `services/people.py`, `services/logins.py`, `services/role_check.py`, `main.py`, `Shell.tsx`, `pages/PeoplePage.*` | In `test_people_pages.py` and `test_role_check.py`: a viewer is refused at every address. Asking for the number doesn't move "last used" |
| Apps | **138** | `routers/app_list.py`, `services/app_list.py`, `pages/AppsPage.*` | In `test_app_list.py` |
| Live map | **139**, then **140 → 141** after 138 | `routers/live_map.py`, a new `services/live_map.py`, `pages/LiveMapPage.*` | In `test_live_map.py`: each tile against numbers added up by hand |

- Up to six agents at once, but the orchestrator starts only as many as it can check properly.
- 135 is Opus, because it decides who may see what. 136 and 137 get a new Sonnet agent.
- Agents check with dummy data in their **own** database. It's added to the real one in round 9.

## 8. Round 9: clean-up and last check

| Task | Who | What |
|---|---|---|
| **142** Backend | Agent A | Joins code that's there twice. A list of what was joined and what stayed, with the reason |
| **143** Frontend | Agent B, next to A | The same for pages and styles |
| **144** Every page | Agent C, after both | The orchestrator first makes a new backup and adds the dummies to the real demo database (my pick: "in the current database"). Then every page, as admin and as viewer, with the times written down |

The dummies stay until I say so, so that I can test with them. They have to be gone before Phase 2's emails (90, 110) are tried: those go to every admin, also dummy ones.

## 9. My turn, at the end

I said (24 Dec) that I want to spend real time on this, instead of following tasks while they're built.

- [ ] **Go through the code**, one flow at a time, from the page to the database, down to the file and the function. The review note `notes/review/phase-1-review.md` leads me through it. Not committed
- [ ] **Learn the basic PostgreSQL queries** and use them for the database part of each flow, in TablePlus
- [ ] **Test by hand**, as admin and as viewer: the "By hand" table in the design file's section 11
- [ ] Say what's wrong. Fixes go on `phase-1-review`, with the task's number
- [ ] Then the PR, and I say when it's merged

Flows to go through, one of each kind:

| Flow | Why this one |
|---|---|
| An app sends a request, and its key is found | The fingerprint (120) |
| An admin approves someone who was unblocked | Nobody is deleted (117), and the question I couldn't answer in the review |
| A search on the Requests page | From typing to the query and back (131) |
| An admin changes a budget, and it shows in the audit | One transaction, IDs only (121, 123) |
| The Live map with another timeframe | One choice, many numbers (132, 139–141) |

**Phase 2 starts only after this.**

## 10. Risks

| Risk | What I do about it |
|---|---|
| A migration loses or mixes up rows | One transaction each, counts and sums compared, a rehearsal, a backup |
| The secret in `.env` is another one than the keys were locked with | The migration stops before changing anything |
| 44 test files, and most name the old tables | Only names may change in them. The reviewer checks that no test got weaker |
| Moving all files makes the PR hard to read | 114 is one commit with only moves, so git shows them as renamed |
| `main` changes meanwhile, by note commits | `main` is merged into `phase-1-review` after each round. No rebase |
| Many agents in round 8 | Each file has one owner. The shared pieces are made first |

## 11. Small choices by the AI

Not picked by me. Any of them can change.

- The branch's name. I said "Phase 1 review, something like that".
- The tables' code is split into one file per group.
- The new class names follow the table names.
- The file names in the tables above.
- 144 adds the dummies to the real demo database, not 130, so that rounds 8 and 9 don't work on my data.

## 12. Flagged, not built

- `settings.yaml` points at `llm_gateway`, which is still on an early version of the tables. The demo uses its own settings file, so nothing breaks. Pointing it at `llm_gateway_phase1` would be one line.
- About 35 old agent folders and over 100 old test databases are still on this computer. They can go once I say so.
