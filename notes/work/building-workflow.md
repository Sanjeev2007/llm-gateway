# How the rest of Phase 1 gets built: orchestrator and subagents

> Agreed 22 Dec 2026, loop changed later that day (I explain after the build, not before). Covers tasks 16 to 66 and 102. Round 0 is done. **Round 1 is not started: it starts only when I say so.**
> Changed 23 Dec: the orchestrator only manages, subagents build everything, and there's no fixed number of subagents.
> **Changed later on 23 Dec: my mentor reviews all of Phase 1 at once, on `main`.** Where this file says otherwise, this counts:
> - No pull requests in between. Everything is joined on the branch `phase-1`. After my QA test there's one PR to `main`, merged only when I say so. Where this file says "PR", read "part" (the same tasks as before).
> - Rounds 4 and 5 (tasks 44–66) run without a stop in between, and don't wait for a quiz.
> - No walkthrough after each round any more: one final walkthrough of all rounds once everything is built. It comes before the PR to `main`, and it isn't skipped. The quizzes stay, before my mentor's review.
> - Reviews don't change: every task gets a separate `/code-review medium`, and each part one `/simplify`.
>
> **The rounds after round 5 are in `tasks.md`, under "Rounds" (24 Dec):** 6–9 for the Phase 1 feedback, then 10–13 for Phase 2. Phase 2 can't start before 6–9 are done (they are, 25 Dec). Its plan is `implementation-plan-phase-2.md` (26 Dec). The rules here count for them too.
>
> It replaces the batches and modes in `tasks.md` and the hybrid loop in `working-with-ai-blueprint.md`.
> It works in Claude Code or Antigravity (never both at once). Codex builds one task at a time, and never while a round is running.

## The idea

One main session (the **orchestrator**) runs each round. It only manages: it gives instructions, checks and joins. **Subagents** build everything, including the tasks I must know well. I go through each round and explain it while the next one is being built. I test by hand at the end, on the real screens. I'm never more than one round behind.

## Who does what

| Who | Does | Model |
|---|---|---|
| **Me** | Say when to start, follow the key tasks, explain it back, test by hand in round 5, mark PRs ready | |
| **Orchestrator** | Only manages: decides how many subagents to run, gives them instructions, checks and joins their work, runs all tests, opens the PRs, explains it to me. Writes no code | Opus 5.6 (Claude Code) or Gemini 4 Neon (Antigravity), high effort (set when starting the session) |
| **Builder subagent** | Builds one group of tasks in its own folder, with tests | The task's own model and effort from `tasks.md` (or its Gemini match below) |
| **Review subagent** | Runs `/code-review medium` on a task it didn't write, or `/simplify` after joining (24 Dec) | Review: the model of the task it reviews. If one review covers tasks with different models, the stronger one. `/simplify`: Sonnet, high effort |
| **Reader subagent** | Looks things up, searches, summarises | Haiku (Claude Code) or Gemini 4 Hydrogen, low (Antigravity) |

### Tasks I follow closely (10)

Built by their own subagent (the **key-task agent**), one at a time. After each one it reports back, and the orchestrator checks it and gives me a short note on what was built and why. Then it sends the agent the next one.

| Tasks | What |
|---|---|
| 18, 19, 20 | Check and reserve, settle, crash recovery |
| 29, 30, 31 | Login, log out, role check |
| 35 | A change and its audit record together |
| 46, 47, 48 | Create, see and cancel a key |

## Rounds

| Round | Key tasks I follow | Other tasks | PRs |
|---|---|---|---|
| 0 | The 7 planned fixes and 8 clean-ups on PR 2, and tests that can use a separate database per agent | None | PR 2 |
| 1 (the trial) | 18–20 | One: 16–17 first, then Survey chat (102) while I follow 18–20, then 21–24 | 3a (16–20), 3b (21–24), 10 |
| 2 | 29–31, after 28 | 28, 25–27, 32–33 and 34, all side by side | 4, 5 |
| 3 | 35 | 36–43, after 35 | 6 |
| 4 | 46–48 | 44 first. Then 60–66 while I follow 46–48. Then 45 and 49–52 | 7, 9 |
| 5 | None | 53–59. Then my last check of Survey chat with the real dashboard | 8 |

- **No fixed number of subagents** (23 Dec, was at most two). The orchestrator decides from the work: every task that's ready can have its own agent, as long as it doesn't wait on another task, touches separate files and doesn't clash on a table change. It never runs more than it can check properly.
- **Speed comes first** (23 Dec): start every task as soon as it can start. Screens don't wait for their backend: the set-up commit first fixes the exact addresses and field names from the design file's API section, both sides build against those, and they're checked together after joining.
- Rounds 0 and 1 ran under the older rules, where the orchestrator built the key tasks itself.
- Survey chat is built in round 1 against a stand-in and the running gateway. Its "Done when" line needs the dashboard, so it's only ticked in round 5.
- Tasks 25–27 are built on stand-ins. They're done only after I test them with the real keys.

## The loop for each round

1. **Before.** The orchestrator asks only about decisions my notes don't cover. I don't have to explain or predict anything.
2. **During.** After each key task I get a short note. Subagents work without asking me anything: a question goes to the orchestrator, which asks me only if my notes don't answer it.
3. **Reviewing and joining.** The orchestrator reviews each task as soon as it's built, and a subagent fixes what it finds. Then it joins the task and runs `./test.sh` on everything together.
4. **Walkthrough. Never skipped.** It takes me through one real request, step by step, showing which code runs. The review note is `notes/review/pr-N.md`.
5. **My test. In round 5, not in each round** (23 Dec). Once the real screens are there, I do a QA pass: click through the app like a user, and check that everything shows up correctly and each step leads to the right screen. The "By hand" tables of the design files are the checklist. The results go in the PRs. Until then the orchestrator runs the tables itself and says what it saw. It asks me to test something earlier only when it's unsure, or when it needs a person, and says why. Only the tests with the real keys (25–27, 62) don't wait: I do them as soon as the keys are in.
6. **Quiz.** Questions a reviewer might ask, to make sure I understood what was built. No fixed number: it depends on how many features the round built. Every feature is covered, so that I can explain anything I get asked. Short questions, and no two about the same thing. They cover why it's built this way, what happens when it fails, and what I'd see in a given case. Wrong or half answers are explained and asked once more in another way.
7. **Start.** The next round starts only when I say to start it, like "start round 1". I may say it before I've finished this one's walkthrough and quiz (23 Dec). But never more than one round ahead: round 4 doesn't start before I can explain round 2. A bug I find is fixed on its own PR's branch and merged up into the newer ones.

## Instructions for the orchestrator

**You manage, you don't build.** All code, tests, set-up commits and fixes go to a subagent, however small. You plan, give instructions, check, merge, run the tests, open PRs and talk to me.

1. Read `AGENTS.md`, this file and the round's design files. Check `git log` and the open PRs for what's done.
2. **Only start a round when I say to start it, like "start round 1".** A "yes", "ok" or "agreed" to anything else, such as a change to a file, is not a start. Not even if your own question mentioned starting. If it isn't clear, don't start. This also covers preparing it: no subagents, folders, branches or databases for a round before I start it.
3. Start a subagent with the **model and effort written on its task** in `tasks.md` (in Antigravity, use the mapped Gemini model and effort from the table below). Always set both, or it runs on the orchestrator's more expensive model.
4. Put neighbouring tasks with the same model in one subagent, so the notes are read once. Use a new one when the model changes.
5. Give each subagent its own folder (a git worktree) inside `~/projects/llm-gateway-worktrees/`, never loose in `~/projects/`, and its own test database, like `llm_gateway_test_102`. Two agents never change the same file. Only one agent at a time adds a table change (Alembic), because each one follows the one before.
6. **Review each task as soon as its subagent finishes it**, not at the end of the PR (23 Dec). Nothing is joined, and no task that needs it starts, before it passes:
   - Read the diff yourself against the design file, run the tests, and look for: anything outside the task, a weakened test, a key in the code or logs, a choice my notes don't cover.
   - Read it once more against the [code rules](code-rules.md): anything unnecessary, written twice, hard to read or slow.
   - On every task, a new subagent that didn't write the code also runs `/code-review medium` on that task's diff (23 Dec, was only in PRs 5 and 7). Neighbouring tasks can share one review.
   - You decide which findings count. Send them to the subagent that built the task, because it knows the code. If it's gone, start a new one. Then check the fix and run the tests again. A fix is its own commit with the task's number.
7. If a task's tests fail twice, redo it one step up: effort first, then model. Tell me when that happens.
8. **One small check per PR, after joining** and before my walkthrough, for what only shows once the pieces are together: two agents writing the same helper, or parts that don't fit. A subagent runs `/simplify` on the joined changes, you decide what to keep, a subagent makes the fixes. Keep only fixes that fit the design files and the "Don't simplify these" list, run all tests again, and tell me what changed, including what the reviews in step 6 found.
9. Join work with a normal merge into the round's PR branch. If a merge conflict needs code changed, a subagent does it. No rebase, no force push, nothing to `main`. PRs are drafts, stacked in the order they're built.
10. **Only you edit the shared notes during a round** (decisions log, changelog, task notes, workflow). Subagents report their choices and you write them down once, so that branches don't clash.
11. Tell me in one or two lines when a subagent finishes, not every step.

## What each subagent is told

A subagent sees none of our chat, so its instructions carry everything:

> Build task(s) **N** of the LLM Gateway. Work only in **[folder]**, on branch **[name]**, with test database **[name]**.
> Read `AGENTS.md`, then `notes/work/code-rules.md`, then **[design file]**, only the parts for these tasks. Use Graphify for lookups before opening whole files.
> Watch out for: **[the lines for these tasks from "Where the code easily goes wrong" in the implementation plan]**.
> Build what the "Build" line says and nothing more, with the least code that fully does it. Reuse what's there before writing something new. Write tests for each "Done when" line. Run `./test.sh` and fix failures. Never weaken a test.
> Don't touch: **[files other agents are changing]**, or anything in `notes/`. Don't push, don't open a PR, don't print keys.
> If the notes don't settle something, stop and ask. Don't guess.
> Before you commit, read your own diff and go through "Check before you commit" in the code rules. Commit when the tests pass: one commit per task, with its number in the message. Report back: what you built, the files changed, the main choices and why, the test result, and anything you're unsure about.

## Models: use the cheapest that's safe

The models were chosen on 20 Dec and are on each task in `tasks.md`. They stay as they are.

| Claude Code | Antigravity (Gemini) | Tasks left in Phase 1 | Used for |
|---|---|---|---|
| Haiku | Gemini 4 Hydrogen | 3: 38, 45, 59 | Near copies of something already built. Also all lookups (low effort) |
| Sonnet | Gemini 4 Carbon | 27 | Screens, forms, lists, the real companies, Survey chat |
| Opus | Gemini 4 Neon | 22, and 10 of them are the ones I follow | Where a quiet bug costs money, leaks a key or lets the wrong person in |

- Keep the same effort level (`low`, `medium`, `high`, `xhigh`) from `tasks.md`. In Antigravity, `Gemini 4 Carbon` supports `low`/`medium`/`high`, and `Gemini 4 Neon` and `Gemini 4 Hydrogen` support `low`/`medium`/`high`/`xhigh`.
- Never lower an Opus / Gemini 4 Neon task to save usage. Start a Sonnet / Gemini 4 Carbon or Haiku / Gemini 4 Hydrogen task at its own level and only go up after two failed tries (effort first, then model).
- No Fable.
- If usage runs low, use fewer agents at once, not weaker ones.

## Before round 1

- [ ] I test PR 2 and it gets its fixes and clean-ups (round 0)
- [ ] The notes are on `main` (done 22 Dec, no PR) and merged into PR 2 (round 0): agents in their own folders can't see uncommitted files
- [x] The implementation plan is written: [implementation-plan](implementation-plan.md) (22 Dec)
- [ ] Ask my mentor about the stage rule: `tasks.md` says the next stage starts only when the current one is fully done and tested. Rounds 1, 2 and 4 build parts of two stages side by side. If the mentor says no, those parts are built one after the other

## What this doesn't solve

- My testing and understanding take the same time as before. Agents only make the building faster.
- It uses the usage limits faster than one agent.
- All of Phase 1 may not be ready by 24 Dec. The implementation plan says what must work that day and what's cut first.
