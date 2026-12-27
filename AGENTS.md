# Rules for every coding agent (Claude Code, Codex, Antigravity / agy)

These rules apply the same way to all of them.

**Goal:** Phase 1 complete (tasks 1–66, then 102, in `notes/work/tasks.md`), demo on Thu 24 Dec 2026. Build the way `notes/work/building-workflow.md` says (orchestrator and subagents, agreed 22 Dec). I said to start tasks 44–66 on 23 Dec. No Phase 2 work before 26 Dec, except task 102 (Survey chat), which moved to Phase 1 on 22 Dec, and small real versions of the Live map (task 91) and the Usage page (tasks 83 and 85), which moved on 23 Dec, and what the mockups of 25 Dec show (tasks 145–155: more of 83–87 and the Live map's flow bands). **Now: Phase 2** (tasks 67–113 and 168–172, 26 Dec). It's designed and planned. **A round starts only when I say so, like "start round 10".** Nothing from `notes/design/00-product-brief.md` is in it. **Built and merged into `main` on 27 Dec (PR 36)**, except 170 and 171, which change the real database and wait for my word. Before starting, check which tasks are already done: look at `git log` on `main`.

1. **How we work.** The AI writes all the code (approved by my mentor). I explain it in code review, and test by hand once the real screens are there (round 5). This replaces the apprentice process: don't use the apprentice skill, even if it's listed. Ignore the learning / ai tags in `notes/work/tasks.md`.
2. **Read `notes/` before anything else** (index: `notes/README.md`): `design/` (`01-scope`, `03-requirements`, `04-user-stories`, `07-schema`, `hld/`), `work/` (`tasks.md`, `11-test-cases`), `log/` (`13-task-notes`, `06-bug-notes`, `02-decisions-log`). The notes are the memory, not the chat.
3. **My design wins.** Follow my design files and decisions log. The latest decision wins. Nothing outside the scope: list ideas under "Flagged, not built".
4. **Tests.** Write tests for every task. Run `./test.sh` after each task and fix failures. Never weaken a test to make it pass.
5. **Commits.** One commit per task, with the task number in the message, so that Phase 1 can be reviewed task by task. Never commit `.env` or print keys.
6. **When to stop.** Tasks 44–66 are built in one go, without stopping between rounds (my OK, 23 Dec). Stop when they're built and tested, so that I can do my QA test. Stop earlier only if you need a decision, a real API key or credits, and meanwhile continue with work that doesn't depend on it.
   - **Tasks 114–144 (the Phase 1 feedback, rounds 6–9):** I said on 24 Dec to build all of it without stopping, also task 124, which changes the real database `llm_gateway_phase1` in place. Only the orchestrator does 124, after 117–123 are joined, a rehearsal on a copy and a backup. No subagent ever touches `llm_gateway_phase1`. What the notes don't settle is decided from my earlier picks and written down. The plan is `notes/work/implementation-plan-phase-1-feedback.md`.
   - **Tasks 145–155 (what my test found, round 9b):** I said on 25 Dec to build all of it. No table changes. The plan is `notes/work/implementation-plan-test-findings.md`. Nothing is pushed until all of it is built and tested, then code and notes together.
   - **Tasks 156–167 (look and movement, and ideas from my review, rounds 9c and 9d):** I said on 25 Dec to build all of it. No table changes. The plan is `notes/work/implementation-plan-review-ideas.md`. Nothing is pushed or merged before I've reviewed all of it and say so. I did on 25 Dec: tasks 114–167 are on `main` (PR 35).
   - **Tasks 67–113 and 168–172 (Phase 2, rounds 10–13):** the plan is `notes/work/implementation-plan-phase-2.md`. Only the orchestrator does 170 and 171, which change the real database, and only when I say so. No subagent ever touches `llm_gateway_phase1`, calls a real provider or sends a real email.
7. **Branches and pull requests.** My mentor reviews all of Phase 1 at once, on `main` (23 Dec). So there are no pull requests in between: PRs 1–6 and 10 are closed, not merged, and their branches stay.
   - Everything is joined on one branch, `phase-1`, which starts from `pr-6-audit-and-people`. You may push it. The orchestrator may merge its subagents' branches into it. Never push code to `main`, no rebasing or force pushing.
   - **For tasks 114–167 the branch is `phase-1-review`**, made from `main` (24 Dec), with its own folder `~/projects/llm-gateway-worktrees/phase-1-review`. Wherever this rule says `phase-1`, read `phase-1-review`: subagents' branches are joined there, fixes go there, and there's one PR from it to `main` after my test.
   - **For Phase 2 the branch is `phase-2`**, made from `main` when I say start, with its own folder `~/projects/llm-gateway-worktrees/phase-2`. The same rules, and one PR to `main` after my test.
   - After my QA test, open **one** PR from `phase-1` to `main` that lists all tasks. Merge it only when I say so. Then give me the commit hash on `main` for my mentor.
   - Its description: what it does, main choices and why, how to test it, known gaps.
   - Bugs I find are fixed on `phase-1`, with the task number in the commit.
   - For each part, give me: how to run it, the "Done when" lines to try by hand, and a review note in `notes/review/` (1–2 pages, not committed): how each feature works, the main code choices, why this and not the alternative, what happens when it fails. If a reason isn't recorded, say so. Don't invent one.
8. **Prompt log.** The Claude Code hook that fills `notes/prompts-raw.md` doesn't run in Codex or Antigravity. When you are not Claude Code, append each of my prompts word for word to `notes/prompts-raw.md`, in the same format as the existing entries, tagged with who you are, `[codex]` or `[gemini]` (Antigravity):

   ```
   ### 21 Dec 2026, 14:05 [gemini]

   <my prompt, word for word>
   ```
9. **Organised files (notes and code).** Every new file must be easy to find:
   - Put it in the folder that matches its purpose. Notes: `notes/design`, `notes/ui`, `notes/work`, `notes/log`. Nothing loose at the top of a folder that has a fitting subfolder.
   - Name it for what's inside, in the style of its neighbours (no `new`, `final`, `v2`, `misc`, `utils2`). Python: `snake_case`. Notes: `lower-case-with-hyphens`, numbered when reading order matters.
   - A new note or folder gets a line in `notes/README.md`. Update links when a file moves.
10. **Code quality.** Read `notes/work/code-rules.md` before writing code, and go through its "Check before you commit" list before each commit. In short: the least code that fully does the task, reuse what's there, easy to read, no query inside a loop.
