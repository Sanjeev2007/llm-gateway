# Implementation plan: what my Phase 2 test found (tasks 173–181)

> Written 27 Dec 2026 by AI. **I said go on 27 Dec:** Survey chat first, so that I can test it while the rest is built.
> It says **in what order, by whom and in which files**. How each part works is in the [design file](../design/system/15-what-my-phase-2-test-found-tasks-173-181.md). The "Build" and "Done when" lines are in [tasks](tasks.md), stage Z.
> The rules of [implementation-plan-phase-2](implementation-plan-phase-2.md) stay: subagents work in their own folder, never touch `llm_gateway_phase1`, never call a real provider, never send a real email. **Nothing is merged into `main` before I say so.**

## 1. The order

```mermaid
flowchart LR
    C[173 + 174 Survey chat] --> J1{{Joined, servers restarted}} --> T[I test the chat]
    J1 --> L1[Request page: 175 176 177]
    J1 --> L2[Lists: 179 then 178]
    J1 --> L3[Sound: 180]
    L1 --> J2{{Joined}}
    L2 --> J2
    L3 --> J2
    J2 --> K[181 Last check] --> T2[I test the rest]
```

- My test servers run from the folder `phase-2`. So the rest is built in other folders and only comes in when it's done: nothing changes under me while I test.

## 2. Lanes

| Lane | Tasks | Model · effort | Files only this lane changes |
|---|---|---|---|
| Survey chat | 173, 174 | Opus · medium | `demo/survey_chat/`, `services/streaming.py`, `services/gateway.py`, `schemas/chat_format.py`, `main.py` |
| Request page | 175, 176, 177 | Opus · high | `pages/RequestPage.*`, `routers/requests.py`, `services/keys.py` |
| Lists | 179, then 178 | Opus · high | `theme.css`, `shared/tables.css`, `shared/StatusPill.tsx`, `shared/requestLooks.tsx`, `shared/roles.ts`, `pages/AppsPage.*`, `pages/PeoplePage.*`, `pages/PersonPage.*`, `pages/AuditPage.*`, `services/app_list.py`, `routers/app_list.py` |
| Sound | 180 | Sonnet · medium | `shared/NotificationCenter.*` |

- `api.ts` is shared, each lane in its own part.

## 3. Where the code easily goes wrong

| Task | Watch out for |
|---|---|
| 173 | The key never gets to the browser. A slow gateway doesn't hold up the chat. A made-up key counts for the flood protection here too |
| 174 | A provider that's marked down is skipped before the first try: also the backup. A second try at the same provider isn't |
| 175 | The colours are only for the dark theme, and only on this page |
| 177 | The key of the request, not the app's working one. The look and the key in one transaction |
| 178 | Sort first, then cut to 50, in one query, never one per app. Money of budgets that are due is topped up before it's sorted. Equal values need a fixed order, or "Load more" skips apps. Under 1 second with 1,000 apps and 100,000 requests |
| 179 | `td > .pill.ok` in `tables.css` makes green tags plain in every list: Providers uses it too |
| 180 | No sound for the first answer. A browser that refuses must not leave an error |

## 4. Checks

| When | What | Who |
|---|---|---|
| After each task | Its tests and the ones around it | The lane |
| After each lane | A review by someone who didn't build it | A reviewer or the orchestrator |
| After joining | `./test.sh`, and the dashboard by hand in both themes and both roles | Orchestrator (181) |
