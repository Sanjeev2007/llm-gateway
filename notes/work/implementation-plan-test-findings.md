# Implementation plan: what my test found (tasks 145–155)

> Written 25 Dec 2026 by AI. **Built on 25 Dec, on my go, and merged into `main` with PR 35 (25 Dec)** ("create tasks, create design files, create implementation plan and then start working on it").
> It says **in what order, by whom and in which files**. How each part works is in the [design file](../design/system/12-what-my-test-found-tasks-145-155.md). The "Build" and "Done when" lines are in [tasks](tasks.md). How rounds run is in [building-workflow](building-workflow.md).
> The rules of [implementation-plan-phase-1-feedback](implementation-plan-phase-1-feedback.md), sections 2 and 3, stay: one branch, one commit per task, a separate review of each task, a throwaway secret and test database per agent.
> If this plan and the [decisions log](../log/02-decisions-log.md) disagree, the log wins.

## 1. The round in one picture

```mermaid
flowchart LR
    S1[145 Searches stay] --> S2[146 People by field] --> S3[147 Lists collapse] --> S4[148 Apps by field]
    M1[149 Map numbers] --> M2[150 Flow bands]
    A1[151 Alert slider]
    U1[152 Usage numbers] --> U2[153 Usage page] --> U3[154 App page]
    A1 --> U3
    S4 --> J{{Joined}}
    M2 --> J
    U3 --> J
    J --> C[simplify, 155 last check] --> P[Pushed together] --> T[My test] --> PR[One PR to main]
```

- It's **round 9b**: after the feedback's rounds 6–9, before Phase 2's 10–13.
- **No table changes.** Nobody writes to `llm_gateway_phase1`. The orchestrator only opens the dashboard on it.
- **Nothing is pushed until all of it is built and tested**, then code and notes together (my pick, 25 Dec).

## 2. Lanes

Four at the same time. Each has its own folder, branch and test database, made from `phase-1-review`.

| Lane | Tasks | Model · effort | Files only this lane changes |
|---|---|---|---|
| Searches | 145 → 146 → 147 → 148 | Sonnet · high | `shared/SearchBox.*`, a new shared file for what's kept, `Shell.tsx`, the Requests, Apps, People and Audit pages. `core/search.py`, `services/people.py`, `services/app_list.py`, their routers |
| Live map | 149 → 150 | Sonnet · high | `routers/live_map.py`, `services/live_map.py`, `pages/LiveMapPage.*`, the Live map's part of `api.ts`, `test-gateway.tsx` |
| Alert slider | 151 | Sonnet · medium | `pages/app/Budgets.tsx`, `pages/NewAppForm.*`, a new shared slider |
| Usage | 152, then 153 → 154 by a new agent | Opus · medium, then Sonnet · high | `routers/usage.py`, a new `services/usage.py`, `pages/UsagePage.*`, `pages/AppPage.*`, a new `pages/usage/`, `pages/LiveMapTiles.tsx`, Usage's part of `api.ts` |

- `api.ts` is shared by two lanes, each in its own part of the file.
- `LiveMapTiles.tsx` belongs to the Usage lane, because its small line and its percentage move to `shared/`. The Live map lane leaves the tiles alone.
- 154 starts after 151 is joined: both touch the New app form, 154 only where it opens the new app.

## 3. Where the code easily goes wrong

The orchestrator copies a task's line into the subagent's instructions.

| Task | Watch out for |
|---|---|
| 145 | What's typed on Apps may be a part of a key: in no address, no storage, no log. The next person who logs in sees nothing of it. A kept key search isn't asked again, or coming back writes a look in the audit |
| 145 | `SearchBox` searches never twice for the same text. After coming back, its idea of "already searched" has to be the kept text, or emptying the box does nothing |
| 146 | "Load more" sends the same search. A plain word must find exactly what it finds today |
| 146, 148 | One reader of fields, not two. The text goes into the database query as a value, never into its words |
| 147 | "Only you so far" still shows on an empty dashboard, and not during a search |
| 148 | "Unused" by the same rule as the word on the page, also for month ends (30 Nov + 3 months) and an app that was never used. It must stay fast with 1,000 apps: no query per app |
| 149 | A fixed number of queries. A request with an unknown key has no app |
| 150 | The list of apps is links, so the keyboard and screen readers get them. With no requests at all, nothing is divided by 0. Names can be long |
| 151 | Money: the dollar amount is what's saved. No rounding through the percentage when only the box was typed in |
| 152 | A request with two tries counts once. Reply times aren't added up. The steps are made on the gateway's clock, not the database's |
| 153 | Read the graph rules in the mockup's code: a step without a value breaks the line and isn't a 0 |
| 154 | Everything on Settings works as before, with its tests only moved. A viewer changes nothing |

## 4. Checks

| When | What | Who |
|---|---|---|
| After each task | `./test.sh` in the lane's folder | The lane |
| After each task | `/code-review medium`, on the task's model, by someone who didn't build it. The findings go back to the lane | A reviewer |
| Before joining | I read the diff against the task's "Done when" lines | Orchestrator |
| After joining all | `/simplify` on Sonnet · high, then all tests | A subagent |
| 155 | Every changed page with the real data: dark and light, admin and viewer, times measured | Orchestrator, with a subagent for fixes |
| Then | `phase-1-review` and the notes are pushed together | Orchestrator |

- If a task's tests fail twice, it's done again one step up, and I'm told.

## 5. My turn after that

1. The "By hand" table in the design file, section 11.
2. The small choices of the AI in its section 9.
3. Then the one PR from `phase-1-review` to `main`. Merged only when I say so.

## 6. Flagged, not built

- App and status picks on the Requests page (81, 82), CSV and a line per app on Usage (84, 85), and the budgets of all apps with the day the money runs out (87) stay in Phase 2.
- Keeping how far "Load more" had gone, and the place on the page.
