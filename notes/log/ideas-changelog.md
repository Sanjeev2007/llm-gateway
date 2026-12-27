# Ideas changelog

> Which way the project is heading, and when that changed. Newest first.
> Only changes of direction go here: scope, approach, tools, plans. Single design decisions stay in [[notes/log/02-decisions-log|02-decisions-log]].
> A separate changelog for the code starts when we begin building.

Each entry: what changed, from what to what, and why (if known).

## 27 Dec 2026
- **All of Phase 2 is built in one go,** instead of round by round with a stop after each. I said it at night, to test everything together afterwards. Only the changes to the real database (171, 170) still wait for me.

## 26 Dec 2026
- **Phase 2 starts, with the scope as it was.** The product brief had ideas for a bigger product (teams, a Developer role, pausing an app). They come later. Before, it was open whether some of them go into Phase 2.
- **Phase 2 is now 43 tasks to build.** Four of the 42 were already built with the feedback, five are new (168–172): the other alerts, by model, the real database, the dummies, and a last check. Rounds 10–13 stay. The first one starts only when I say so.
- **One notification center instead of a warning bar and a list on the map.**

## 24 Dec 2026
- **No tasks followed while the feedback is built.** In Phase 1 I followed 10 key tasks as they were built. Now I go through the finished code instead, flow by flow, before Phase 2 starts.
- **The Phase 1 feedback is now 31 tasks (114–144), and the rest is built in lanes.** All open tasks are grouped by what subagents can build at the same time: rounds 6 to 9 for the feedback, 10 to 13 for Phase 2. Before, Phase 2 ran in stage order. Not started.
- **Phase 2 scope locked, with a smaller demo.** One demo app (Survey chat) and a flood script, instead of three apps and a second company's copy. If time permits, more features inspired by LiteLLM.
- **Phase 2 grows by six tasks (108–113).** Streaming and forgot password come back after being cut. New: limits against floods and break-in attempts, an email when someone waits for approval, and changing the model in the dashboard and in the app. Not started.
- **UI: prototype v6 is now the final design, replacing v5.** Same look, with less empty space and less noise. The real app still looks like v5; changing it is on the Phase 1 feedback list, not started.

## 23 Dec 2026
- **Small real versions of the Live map and Usage pages move to Phase 1.** Before, both were Phase 2 only: the map was a preview with made-up numbers, and Usage was blank. They're basic for anyone who opens the site.
- **One final walkthrough instead of one per round.** All rounds are finished first, then I go through everything once, before it goes to `main`.
- **One review of all of Phase 1, on `main`.** My mentor couldn't follow the stacked PRs, some open and some drafts. They're closed without merging. Tasks 44–66 are built in one go on the branch `phase-1`, and `main` gets everything at once after my QA test.
- **My hand testing moves to one QA pass on the real screens (round 5).** Before, I tested each PR by hand as soon as it was ready. The walkthrough and quiz stay in each round.
- **The orchestrator only manages, and the number of subagents depends on the work.** Before (22 Dec), it built the 10 key tasks itself, with at most two subagents next to it. Now subagents build everything.
- **Speed first until the demo.** The next round can be built while I test the last one, and code is reviewed after each task instead of at the end. Before, everything stopped after each round.

## 22 Dec 2026
- **UI: prototype v5 is now the final design, replacing v4.** Same pages, new look (Inter, new tables and buttons), and it also draws the screens v4 never had: Login, Sign-up, Waiting and the viewer's view. v1 to v4 come off GitHub.
- **Code quality is watched while building, not only at the end.** Agents follow written code rules, and each PR is checked for unnecessary or slow code before I test it. Before (18 Dec), there was only a review pass at the end. That pass and the mentor's review stay.
- **Orchestrator and subagents, in rounds.** I follow the 10 most important tasks as they're built, agents do the rest, and everything stops after each round until I can explain it. Not started yet.
- **Survey chat moves into Phase 1.** The 24 Dec demo needs at least one real app calling the gateway. The other two apps stay in Phase 2.
- **Design files now go by task group.** One file per group of about 10 tasks, each complete on its own, for all 107 tasks. They replace the files split by topic in `notes/design/system/`.
- **The AI now writes all the code.** My mentor approved it. I test by hand and explain the code in review, in stacked pull requests. This replaces hybrid mode and the apprentice process. Goal: Phase 1 (tasks 1 to 66), demo on Thu 24 Dec. No Phase 2 work until then.

## 21 Dec 2026
- **Hybrid mode is not final.** I'll ask my mentor on 22 Dec how I should use AI, and the stage-by-stage timeline is finalized after that. Changed from 20 Dec, when hybrid mode was accepted. Batches 1 to 3 were already started under it.
- **Building started before the mentor meeting.** Batches 1 to 3 are underway, as the mentor allowed on 20 Dec.
- **Two coding agents, one workflow.** I switch between Claude Code and Antigravity (Gemini Neon / Carbon). Shared rules in `AGENTS.md`, the same apprentice skill and model table, and the notes stay the memory. Before, it was Claude Code only.

## 20 Dec 2026
- **Building in hybrid mode.** 12 learning batches get my full loop (locked keys and key check, check-and-reserve, login and roles, failover, rate limits). The other 59 batches are built and tested by the AI, and I do the check layer: explain question, test list on risky ones, a 10-minute hunt on backend bugs, a daily quiz. Changed from my full loop on every task, which didn't fit the days left. Target: the product without the live map by 27 Dec, 28 Dec as buffer, mentor session on 29 Dec. Rules: `notes/work/working-with-ai-blueprint.md`.
- **Task list drafted: 107 tasks in 14 stages** (`notes/work/tasks.md`), from my notes only. It says what to build and how I'll check it. The implementation plan (how) comes after I finalise the list. Where v4 was drawn differently from a pick of mine, my pick won (cancel key in two steps, New app form with everything).
- **The fake provider now has pretend money.** It gets a pretend price and a budget per app, so budgets are built and tested on it before any real credit is spent. It was free before.
- **UI confirmed: prototype v4 is the final design.** Implementation was waiting on this, so building can now be planned. The earlier prototypes (v1 to v3) stay as history.
- **Dashboard design now comes from research, not guesses.** Five research agents covered what a gateway dashboard should show and how top dashboards look. The prototype moved from a polish pass (v3) to a rebuild of the overview, usage, requests and request pages (v4). See `notes/ui/12-dashboard-research.md`.
- **Demo: 3 small real apps instead of 1 app plus scripts.** Veridian Insights, a made-up pharma research company, with a survey chat, a response summariser and a market report writer, each a one-page app. Changed from one real app (survey chat) with scripts pretending to be the other two. Costs extra build time outside the gateway.
- **Stack chosen:** FastAPI, PostgreSQL (local), SQLAlchemy with Alembic, React + Vite.
- **UI must be confirmed before implementation starts.** Building waits until the UI is confirmed.
- **Development may start before the mentor's formal OK.** The mentor replied: meet on Tuesday 22 Dec, and start development before then if I have time. Changed from 18 Dec, when coding waited for the mentor's approval. My plan before Tuesday: close the open questions, write an implementation plan, define the tasks. Running them is optional.

## 19 Dec 2026
- **UI flows drawn per role, on a whiteboard.** Plain boxes and arrows on one Claude whiteboard page, a block per role stacked top to bottom: New person, Admin, Viewer. Each role gets its own flow, because their flows are different. (First tried as 3 board pages, then changed to stacked blocks.) Every screen comes from my stories and my layout picks.
- **Pages grew from 5 to 7.** People and Audit split into two pages, and a new Companies page holds the outage switch and the fake provider's mode.

## 18 Dec 2026
- **Schema: my answers are the design, AI writes them up.** I answer questions on how the gateway behaves; AI turns only my answers into tables and attributes in [[notes/design/07-schema|07-schema]], and lists what my answers left open.
- **Schema: back to me designing it.** The AI draft and its whiteboard were scrapped. An AI draft takes away the rule that I do the design myself.
- **Schema: AI drafts, I review.** Instead of designing the tables from scratch, AI writes a rough first version and I cut, add and change it.
- **DBMS topics list set: 8 topics, all in the project.** DBMS types, keys, functional dependencies, anomalies, ER to tables, normalization (1NF up to 3NF, BCNF maybe not), indexing, transactions and ACID. They are used to prevent problems (e.g. avoid anomalies), not to cause them for show.
- **Implementation waits for the mentor's OK.** The whole low-level design goes to the mentor first. Coding starts only after they approve it.
- **Code review added at the end.** One review pass by me first, then the mentor reviews the code and asks me to remove anything unnecessary or slow.
- **User stories drafted by AI, waiting for my review.** The final version comes only after I review it.
- **Low-level design added before coding.** Next comes user stories with acceptance criteria, exact table columns and keys (using the DBMS topics from the internship fundamentals), and simple box-drawing UI flows.
- **Updates to the mentor should follow one format.** Which format is still open.
- **One to-do list for the project.** Open items moved from the notes README into [[notes/work/todo|todo]].
- **One gateway key per app, not several.** Changed from the 17 Dec plan to keep it simpler, since a leaked key is cancelled first anyway.
- **HLD questions done, moving to after-HLD steps.** Next: check the tables, ask AI about the HLD, choose the stack.

## 17 Dec 2026
- **HLD drawing moved to a Claude whiteboard.** It started on an Obsidian canvas, then Excalidraw. Now I give instructions and Claude draws.
- **Scope grew from 18 to 20 features.** Added a cap on simultaneous requests and budget alerts, because budget alerts matter.
- **Scope cut from 20 to 18 features + a demo app.** Streaming and forgot password went for now, to leave some slack.
- **General product, one copy per company.** Not one shared website for many companies, which would take longer.
- **Scope became one set of 20 features in 2 phases.** It was 15 + 9 in two rounds before. All of the mentor's suggestions are in.
- **One version, not two.** The two-version rule was dropped. I do my own HLD first, then ask AI and decide what to take.
- **Picked 24 features from a menu of 38**, then split them into rounds of 15 and 9.
- **Project chosen: an LLM gateway.** Over Front Door and Fast Numbers (Search Desk parked).
