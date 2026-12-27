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

### `design/`: what to build
- [[notes/design/system/README|system/]]: the design files, one per group of tasks, each complete on its own. Phase 1 (tasks 1–66 and 102) is written: files 01 to 10, and the Phase 1 feedback (tasks 114–144): file 11. The index also lists what's still undecided (22 Dec). File 12 is what my test found, tasks 145–155, and file 13 the ideas from my review, tasks 160–167 (25 Dec). File 14 is all of Phase 2, and file 15 what my Phase 2 test found, tasks 173–182 (both built 27 Dec)
- [[notes/design/01-scope|01-scope]]: what's in, later and out
- [[notes/design/03-requirements|03-requirements]]: what each feature must do and how to test it (AI draft, I check it)
- [[notes/design/04-user-stories|04-user-stories]]: user stories with "Given / When / Then" acceptance criteria for each feature (reviewed 18 Dec)
- [[notes/design/07-schema|07-schema]]: the tables, written by AI only from my answers to its questions, with what's still open
- [[notes/design/07-schema-diagram.svg|07-schema-diagram]]: the schema as a picture, the same as the [schema whiteboard](https://claude.ai/artifact/DBaGzwJjfqcMcrFTqDsrKs), with the exact names from the database (27 Dec, all 13 tables)
- [[notes/design/07-schema-table-format|07-schema-table-format]]: one format for every table, with the old and new names (24 Dec). Built 25 Dec, with Phase 2's changes since 27 Dec
- [[notes/design/hld/hld.canvas|hld.canvas]]: an early, unfinished HLD try. The finished HLD is on the [HLD whiteboard](https://claude.ai/artifact/CA5rjGTLysfuG5FhaEUzaZ)
- `07-…` and `08-…questions-and-answers.pdf`: my answers on the schema and UI flows

### `ui/`: how it looks
The `.html` mockups and prototypes below are only on my computer since 27 Dec, not on GitHub. The last commit that has them is `21abe16`.

- [[notes/ui/ui-prototype-v5.html|ui-prototype-v5]]: the design Phase 1 was built from (final from 22 to 24 Dec), with every screen and both roles. Replaced by v6. The older ones (v1 to v4) are only on my computer, in `notes/ui/old/`
- [[notes/ui/ui-prototype-v6.html|ui-prototype-v6]]: **the final UI design** (locked 24 Dec): v5's look with less empty space and less noise. The real app has this look since 25 Dec, with metal bands and graphs on top
- [[notes/ui/live-map-flow-bands.html|live-map-flow-bands]]: mockup of the Live map as flow bands, 20 apps, with colours, dark and light (25 Dec)
- [[notes/ui/type-options/2c-sized-by-traffic.html|type-options]]: the font samples (25 Dec). **Chosen: 2c**, Mona Sans, wide, with the apps' names sized by traffic
- [[notes/ui/live-map-chrome-bands.html|live-map-chrome-bands]]: **the chosen look of the Live map** (25 Dec): bands like polished chrome, the "Waist" gateway box and light that flows along. The switch at the top must be on Flowing
- [[notes/ui/app-page-usage.html|app-page-usage]]: mockup of an app's page with its usage, the alert slider and the fuller Usage page (25 Dec)
- [[notes/ui/12-dashboard-research|12-dashboard-research]]: what went into v4, which v5 is built on
- `ui-references/`: screenshots I liked

### `work/`: what's being done
- [[notes/work/todo|todo]]: everything still to do, kept up to date
- [[notes/work/tasks|tasks]]: the task list, in stages
- [[notes/work/phase-1-feedback|phase-1-feedback]]: what to add, fix and change after the Phase 1 review, with my picks and what's still open. Not started (24 Dec)
- [[notes/work/phase-1-feedback-research|phase-1-feedback-research]]: research on finding keys and on the empty space in the UI, with measurements, my picks and sources (24 Dec)
- [[notes/work/building-workflow|building-workflow]]: how the rest of Phase 1 is built: orchestrator, subagents, rounds, models and how I stay in the loop (22 Dec)
- [[notes/work/implementation-plan|implementation-plan]]: the plan for the rest of Phase 1: each round's tasks, files, table changes, tests and branches, the demo steps for 24 Dec, and what gets cut first (22 Dec)
- [[notes/work/implementation-plan-phase-1-feedback|implementation-plan-phase-1-feedback]]: the plan for the Phase 1 feedback, tasks 114–144: rounds 6 to 9, who changes which files, how the real database is changed in place, and what I do at the end (24 Dec)
- [[notes/work/implementation-plan-review-ideas|implementation-plan-review-ideas]]: the plan for the ideas from my review, tasks 160–167: four lanes, who changes which files, the checks (25 Dec)
- [[notes/work/implementation-plan-test-findings|implementation-plan-test-findings]]: the plan for what my test found, tasks 145–155: four lanes, who changes which files, the checks, and what I do after (25 Dec)
- [[notes/work/implementation-plan-phase-2|implementation-plan-phase-2]]: the plan for Phase 2, tasks 67–113 and 168–172: rounds 10 to 13, who changes which files, the order of the table changes, what's cut first, and what I do. Built on `phase-2` (27 Dec)
- [[notes/work/implementation-plan-phase-2-test-findings|implementation-plan-phase-2-test-findings]]: the plan for what my Phase 2 test found, tasks 173–181: Survey chat first, then three lanes (27 Dec)
- [[notes/work/demo-checklist|demo-checklist]]: what to start just before the demo, what I do in it, and how to stop it (24 Dec)
- [[notes/work/code-rules|code-rules]]: how the code has to be written: simple, readable, fast enough. With a check before each commit, and the sources (22 Dec)
- [[notes/work/11-test-cases|11-test-cases]]: test cases
- [[notes/work/working-with-ai-blueprint|working-with-ai-blueprint]]: how I work with the AI on this build: hybrid mode, the learning loop, the AI-mode loop, and my testing and debugging rules. Hybrid mode was replaced on 22 Dec, see building-workflow

### `log/`: what happened
- [[notes/log/02-decisions-log|02-decisions-log]]: decisions and why, for the mentor report
- [[notes/log/ideas-changelog|ideas-changelog]]: which way the project is heading, and when that changed
- [[notes/log/05-prompt-log|05-prompt-log]]: the prompts that mattered, what AI got wrong, what I did
- [[notes/log/06-bug-notes|06-bug-notes]]: one entry per bug
- [[notes/log/13-task-notes|13-task-notes]]: notes on each built task
- [[notes/log/14-what-i-did-from-24-dec|14-what-i-did-from-24-dec]]: my own work since 24 Dec, noon: what I decided, reviewed, tested and asked for

### Outside these folders
- [[notes/prompts-raw|prompts-raw]]: every prompt I type in Claude Code in this folder, saved automatically (Antigravity adds its own, tagged [gemini])
- `AGENTS.md` (repo root): the shared rules Claude Code and Antigravity both follow. `CLAUDE.md` only points to it. The apprentice skill reaches Antigravity through `.agents/skills/apprentice`, a link to `~/.claude/skills/apprentice`

## To-do
All open items are in [[notes/work/todo|todo]].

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
