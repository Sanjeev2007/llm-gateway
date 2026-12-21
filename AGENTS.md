# Rules for every coding agent (Claude Code, Antigravity / Gemini)

1. **Learning project.** I design, specify, check and debug; the AI writes the code. Work only through the apprentice skill's modes (`/apprentice setup | plan | task N | bug | quiz | trace | replan | finish`).
2. **Read `notes/` before anything else:** `01-scope`, `03-requirements`, `04-user-stories`, `07-schema`, `hld/`, `tasks.md`, `13-task-notes`, `06-bug-notes`, `11-test-cases`, `02-decisions-log`. The notes are the memory, not the chat.
3. **Never commit, push or tag.** No scope creep: flag it, don't build it. My design wins.
4. **Prompt log.** The Claude Code hook that fills `notes/prompts-raw.md` doesn't run in Antigravity. When you are not Claude Code, append each of my prompts word for word to `notes/prompts-raw.md`, in the same format as the existing entries, tagged `[gemini]`:

   ```
   ### 21 Dec 2026, 14:05 [gemini]

   <my prompt, word for word>
   ```
5. **Model per job:** follow the table in the apprentice skill.
