# LLM Gateway: project notes

> **Working copy of the notes.** The vault has the original, from 17 Dec.
> **Code folder:** `~/projects/llm-gateway/`
> **Status (17 Dec 2026):** scope set at 18 features + a demo app, one copy per company. Next: the high-level design.
> **Deadline:** finished before 30 Dec.

**What it is:** one place that all apps call instead of calling OpenAI or Anthropic directly. It controls who gets in, limits spending, switches to a backup when a company fails, and shows what happened.

**What I want to learn:** backend engineering with AI writing the code. I do the design, say exactly what to build, check it, and debug it. Debugging matters most.

## Mentor's rules
- Python backend, any JS frontend, any database.
- **One version (the two-version rule no longer applies, 17 Dec).** I do my own HLD first, then ask AI about it, then decide what to take.
- Log each AI suggestion: what it said, took it or not, and why. This goes in the report.

## Files
- [[notes/01-scope|01-scope]]: what's in, later and out
- [[notes/02-decisions-log|02-decisions-log]]: decisions and why, for the mentor report
- [[notes/todo|todo]]: everything still to do, kept up to date
- [[notes/ideas-changelog|ideas-changelog]]: which way the project is heading, and when that changed
- [[notes/03-requirements|03-requirements]]: what each feature must do and how to test it (AI draft, I check it)
- [[notes/04-user-stories|04-user-stories]]: user stories with "Given / When / Then" acceptance criteria for each feature (reviewed 18 Dec)
- [[notes/07-schema|07-schema]]: the tables, written by AI only from my answers to its questions, with what's still open
- [[notes/hld/hld.canvas|hld.canvas]]: my HLD drawing (Obsidian Canvas)
- [[notes/05-prompt-log|05-prompt-log]]: the prompts that mattered, what AI got wrong, what I did
- [[notes/06-bug-notes|06-bug-notes]]: one entry per bug
- [[notes/working-with-ai-blueprint|working-with-ai-blueprint]]: how I work with the AI on this build: hybrid mode, the learning loop, the AI-mode loop, and my testing and debugging rules
- [[notes/prompts-raw|prompts-raw]]: every prompt I type in Claude Code in this folder, saved automatically (Antigravity adds its own, tagged [gemini])
- `AGENTS.md` (repo root): the shared rules Claude Code and Antigravity both follow. `CLAUDE.md` only points to it. The apprentice skill reaches Antigravity through `.agents/skills/apprentice`, a link to `~/.claude/skills/apprentice`
- `ui-references/`: screenshots I liked

## To-do
All open items are in [[notes/todo|todo]].

## Agreed (17 Dec)
- Runs locally, no hosting
- Hand in: the demo (main) and a report
- The demo follows real people's flows (the admin, the developer watching usage). A test page is for testing, not the main demo
- Goes on my GitHub and resume

## From day one
- Save prompts and decisions as I go. They're raw material for the report, not handed in as they are
- Commit after every working feature
- API keys only in `.env`, which is never pushed
- Bug notes: what broke, how I found it, what fixed it

## Links
- [Pitch page](https://claude.ai/artifact/A1BttY6X1j3Ra86Y8KQL4r)
- How I got here: [[internship-2026/05-project-choice]] and `internship-2026/project-search-process.pdf`
