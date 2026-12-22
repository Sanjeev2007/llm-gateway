# Rules for every coding agent (Claude Code, Antigravity / Gemini)

1. **How we work (changed 22 Dec 2026, approved by my mentor).** The AI writes all the code. I test it by hand and explain it in code review. The apprentice process is no longer used. Ignore the learning / ai tags in `notes/tasks.md`.
2. **Read `notes/` before anything else:** `01-scope`, `03-requirements`, `04-user-stories`, `07-schema`, `hld/`, `tasks.md`, `13-task-notes`, `06-bug-notes`, `11-test-cases`, `02-decisions-log`. The notes are the memory, not the chat.
3. **My design wins.** Follow my design files and the decisions log. The latest decision wins. Nothing outside the scope: list ideas under "Flagged, not built".
4. **Tests.** Write tests for every task. Run `./test.sh` after each batch and fix failures. Never weaken a test to make it pass.
5. **Commits.** One commit per batch. Never commit `.env` or print keys.
6. **Stop only** if you need a decision, a real API key or credits. If you can, continue with work that doesn't depend on it.
7. **Pull requests.** Stacked: each branch starts from the previous one. Keep each PR a balanced size, not too long to review and not so short that there are too many.
   - You may push these branches and open PRs. Never merge, never push to `main`, no rebasing, no force pushing.
   - Open them as drafts. I mark each one ready after testing it. Don't wait for me: start the next branch.
   - Description: what it does, main choices and why, how to test it, known gaps.
   - Review comments: fix them on that PR's branch, then merge it up through the later branches and re-run the tests. For PR 1, put the fix on the lowest open branch and link it in the comment.
   - After each PR, give me: how to run it, the "Done when" lines to try by hand, and `notes/review/pr-N.md` (1–2 pages, not committed): how each feature works, the main code choices, why this and not the alternative, what happens when it fails. If a reason isn't recorded, say so. Don't invent one.
8. **Prompt log.** The Claude Code hook that fills `notes/prompts-raw.md` doesn't run in Antigravity. When you are not Claude Code, append each of my prompts word for word to `notes/prompts-raw.md`, in the same format as the existing entries, tagged `[gemini]`:

   ```
   ### 21 Dec 2026, 14:05 [gemini]

   <my prompt, word for word>
   ```
