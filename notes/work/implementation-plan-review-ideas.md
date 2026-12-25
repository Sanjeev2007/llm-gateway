# Implementation plan: ideas from my review (tasks 160–167)

> Written 25 Dec 2026 by AI. **I said go on 25 Dec** ("do all of it, write tasks, design and implementation plan and then start"). **Built, reviewed and merged into `main` with PR 35 (25 Dec).**
> It says **in what order, by whom and in which files**. How each part works is in the [design file](../design/system/13-ideas-from-my-review-tasks-160-167.md). The "Build" and "Done when" lines are in [tasks](tasks.md).
> The rules of [implementation-plan-phase-1-feedback](implementation-plan-phase-1-feedback.md), sections 2 and 3, stay.

## 1. The round in one picture

```mermaid
flowchart LR
    U1[163 Usage by provider] --> U2[162 Tokens, no Answered]
    R1[160 Request to app] --> R2[164 Groups and fields]
    P1[161 People tiles]
    M1[165 Bands: budget, spent, requests] --> S[I see the budget view] --> M2[166 Map by provider]
    U1 -. the provider pick .-> M2
    U2 --> J{{Joined}}
    R2 --> J
    P1 --> J
    M2 --> J
    J --> C[167 Last check] --> T[My review] --> PR[One PR to main]
```

- It's **round 9d**, after 9b (145–155) and 9c (156–159). It starts from `r9c-for-review`, the version I'm reviewing.
- **No table changes**, and nobody writes to `llm_gateway_phase1`.
- **Nothing is pushed or merged before I say so.**

## 2. Lanes

| Lane | Tasks | Model · effort | Files only this lane changes |
|---|---|---|---|
| Usage | 163 → 162 | Sonnet · high | `services/usage.py`, `routers/usage.py`, `pages/UsagePage.*`, `pages/usage/`, `pages/AppPage.*`, a new `shared/ProviderPicker.tsx` |
| Requests | 160 → 164 | Sonnet · high | `routers/requests.py`, `services/request_queries.py`, `pages/RequestPage.*`, `pages/RequestsPage.*`, `shared/searchFields.ts` |
| People | 161 | Sonnet · medium | `services/people.py`, `pages/PeoplePage.*` |
| Live map | 165 → 166 | Opus · medium | `services/live_map.py`, `routers/live_map.py`, `routers/app_list.py`, `pages/LiveMap*`, `pages/live-map/`, `pages/AppsPage.*` |

- `api.ts` is shared, each lane in its own part.
- 163 comes before 162, so that the provider pick is ready for the Live map early.

## 3. Where the code easily goes wrong

| Task | Watch out for |
|---|---|
| 161 | The tiles count everyone, the lists what's searched. The state of a list is now also changed from outside it |
| 163 | Filter before adding up: a request with tries at two providers must not bring the other one's cost along |
| 163, 166 | "Refused" is nearly always 0 with a provider picked. That's right, and the page says why |
| 164 | 1,000 apps: the groups in one query, not one per app. A search text never gets into a log. An ID typed in the search still finds one request |
| 164 | "Load more" inside a group goes by the group, not by the whole list |
| 165 | Money is added up as `Decimal`, never as a float. Only drawing uses floats |
| 165 | The scale has "one request is at most 2 pixels thick". With dollars that rule means nothing and would make small totals invisible |
| 165 | "Other apps" on the map and the list it opens come from one rule, for every pick |
| 166 | The unknown keys and "Refused" go when a provider is picked, also from the middle's number |

## 4. Checks

| When | What | Who |
|---|---|---|
| After each task | The tests, split in parts that run at the same time | The lane |
| After each lane | `/code-review medium` by someone who didn't build it | A reviewer |
| After 165 | A picture of the Budget view with my real data, for me | Orchestrator |
| After joining | All tests, and the numbers of each page against each other on the real data, reading only | Orchestrator |

## 5. Flagged, not built

- Groups and picks by model, on all three pages: Phase 2, with 82, 111 and 112.
- Two lines, in and out, in the Usage graph "Tokens".
- What each provider's part of one app's budget is, when pointing at its band.
