# How the rest of Phase 1 gets built: orchestrator and subagents

> Agreed 22 Dec 2026, loop changed later that day (I explain after the build, not before). Covers tasks 16 to 66 and 102. Round 0 is done. **Round 1 is not started: it starts only when I say so.**
> It replaces the batches and modes in `tasks.md` and the hybrid loop in `working-with-ai-blueprint.md`.
> It works in Claude Code. Codex and Antigravity build one task at a time, and never while a round is running.

## The idea

One main session (the **orchestrator**) runs each round. It builds the tasks I must know well, with me following. **Subagents** build the rest next to it. After each round everything stops until I've tested it and can explain it. I'm never more than one round behind.

## Who does what

| Who | Does | Model |
|---|---|---|
| **Me** | Say when to start, follow the key tasks, test by hand, explain it back, mark PRs ready | |
| **Orchestrator** | Hands out tasks, builds the key tasks with me, checks and joins the agents' work, runs all tests, opens the PRs | Opus 5.6, high effort (probably; I set it when I start the session) |
| **Builder subagent** | Builds one group of tasks in its own folder, with tests | The task's own model and effort from `tasks.md` |
| **Reader subagent** | Looks things up, searches, summarises | Haiku |

### Tasks I follow closely (10)

Built by the orchestrator in the main session, one at a time. After each one it gives me a short note on what was built and why, then goes on.

| Tasks | What |
|---|---|
| 18, 19, 20 | Check and reserve, settle, crash recovery |
| 29, 30, 31 | Login, log out, role check |
| 35 | A change and its audit record together |
| 46, 47, 48 | Create, see and cancel a key |

Task 18 is marked xhigh in `tasks.md`. I turn the session up for it, then back to high.

## Rounds

| Round | Orchestrator, with me | Subagents | PRs |
|---|---|---|---|
| 0 | The 7 planned fixes and 8 clean-ups on PR 2, and tests that can use a separate database per agent | None | PR 2 |
| 1 (the trial) | 18–20 | One: 16–17 first, then Survey chat (102) while I follow 18–20, then 21–24 | 3a (16–20), 3b (21–24), 10 |
| 2 | 29–31 | 28 first. Then 25–27 while I follow 29–31. Then 32–34 | 4, 5 |
| 3 | 35 | 36–43, after 35 | 6 |
| 4 | 46–48 | 44 first. Then 60–66 while I follow 46–48. Then 45 and 49–52 | 7, 9 |
| 5 | Joins everything | 53–59. Then my last check of Survey chat with the real dashboard | 8 |

- Round 1 has one subagent at a time. From round 2, at most two at once.
- **After round 1 I decide:** go on like this, or go back to one agent.
- Survey chat is built in round 1 against a stand-in and the running gateway. Its "Done when" line needs the dashboard, so it's only ticked in round 5.
- Tasks 25–27 are built on stand-ins. They're done only after I test them with the real keys.

## The loop for each round

1. **Before.** The orchestrator asks only about decisions my notes don't cover. I don't have to explain or predict anything.
2. **During.** After each key task I get a short note. Subagents work without asking me anything: a question goes to the orchestrator, which asks me only if my notes don't answer it.
3. **Joining.** The orchestrator checks each result (below), joins it and runs `./test.sh` on everything together.
4. **Walkthrough. Never skipped.** It takes me through one real request, step by step, showing which code runs. The review note is `notes/review/pr-N.md`.
5. **My test.** The "By hand" table of the design file: what to run, what I should see, what I got. The results go in the PR.
6. **Quiz.** Questions a reviewer might ask, to make sure I understood what was built. No fixed number: it depends on how many features the round built. Every feature is covered, so that I can explain anything I get asked. Short questions, and no two about the same thing. They cover why it's built this way, what happens when it fails, and what I'd see in a given case. Wrong or half answers are explained and asked once more in another way.
7. **Start.** The next round starts only when I say to start it, like "start round 1". Before that I've tested this one and can explain it. If I can't explain something yet, we stay on it.

## Instructions for the orchestrator

1. Read `AGENTS.md`, this file and the round's design files. Check `git log` and the open PRs for what's done.
2. **Only start a round when I say to start it, like "start round 1".** A "yes", "ok" or "agreed" to anything else, such as a change to a file, is not a start. Not even if your own question mentioned starting. If it isn't clear, don't start. This also covers preparing it: no subagents, folders, branches or databases for a round before I start it.
3. Start a subagent with the **model and effort written on its task** in `tasks.md`. Always set both, or it runs on the orchestrator's more expensive model.
4. Put neighbouring tasks with the same model in one subagent, so the notes are read once. Use a new one when the model changes.
5. Give each subagent its own folder (a git worktree) and its own test database, like `llm_gateway_test_102`. Two agents never change the same file. Only one agent at a time adds a table change (Alembic), because each one follows the one before.
6. Check each result yourself. Read the diff against the design file, run the tests, and look for: anything outside the task, a weakened test, a key in the code or logs, a choice my notes don't cover. Then read it once more against the [code rules](code-rules.md): anything unnecessary, written twice, hard to read or slow goes back before it's joined. The same goes for your own code.
7. If a task's tests fail twice, redo it one step up: effort first, then model. Tell me when that happens.
8. Once per PR, after joining and before my walkthrough: run `/simplify` on the PR's changes. On the PRs with money, logins or keys (3a, 3b, 5 and 7), also `/code-review medium`. Keep only fixes that fit the design files and the "Don't simplify these" list, run all tests again, and tell me what changed.
9. Join work with a normal merge into the round's PR branch. No rebase, no force push, nothing to `main`. PRs are drafts, stacked in the order they're built.
10. Tell me in one or two lines when a subagent finishes, not every step.

## What each subagent is told

A subagent sees none of our chat, so its instructions carry everything:

> Build task(s) **N** of the LLM Gateway. Work only in **[folder]**, on branch **[name]**, with test database **[name]**.
> Read `AGENTS.md`, then `notes/work/code-rules.md`, then **[design file]**, only the parts for these tasks. Use Graphify for lookups before opening whole files.
> Watch out for: **[the lines for these tasks from "Where the code easily goes wrong" in the implementation plan]**.
> Build what the "Build" line says and nothing more, with the least code that fully does it. Reuse what's there before writing something new. Write tests for each "Done when" line. Run `./test.sh` and fix failures. Never weaken a test.
> Don't touch: **[files other agents are changing]**. Don't push, don't open a PR, don't print keys.
> If the notes don't settle something, stop and ask. Don't guess.
> Before you commit, read your own diff and go through "Check before you commit" in the code rules. Commit when the tests pass: one commit per task, with its number in the message. Report back: what you built, the files changed, the main choices and why, the test result, and anything you're unsure about.

## Models: use the cheapest that's safe

The models were chosen on 20 Dec and are on each task in `tasks.md`. They stay as they are.

| Model | Tasks left in Phase 1 | Used for |
|---|---|---|
| Haiku | 3: 38, 45, 59 | Near copies of something already built. Also all lookups |
| Sonnet | 27 | Screens, forms, lists, the real companies, Survey chat |
| Opus | 22, and 10 of them are the ones I follow | Where a quiet bug costs money, leaks a key or lets the wrong person in |

- Never lower a task that's on Opus to save usage. Start a Sonnet or Haiku task at its own level and only go up after two failed tries.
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
