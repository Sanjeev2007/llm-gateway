# Dashboard research (20 Dec 2026)

Why: "no more guesswork". Five AI research agents looked into what a good dashboard shows and how good dashboards look. This file sums up what they found and what went into `notes/ui/old/ui-prototype-v4.html`. Everything in v4 is a **trial for the prototype, not final**.

## What the agents looked at

1. Other LLM gateways: LiteLLM, Portkey, Helicone, OpenRouter, Vercel AI Gateway, Cloudflare AI Gateway
2. Information design: Stephen Few, situation awareness (Endsley), Grafana and Datadog dashboard guides
3. Which chart fits which data: Few, Tufte, Datawrapper, Carbon and other design-system chart guides
4. Visual craft: Refactoring UI, Material and Carbon dark themes, Vercel's design guidelines
5. Real values from top product dashboards: Vercel Geist, Linear, Stripe, Supabase, Cloudflare Kumo, Radix, Tremor

## What a gateway dashboard should show

- **Main numbers:** requests, the share that got an answer (vs refused or failed), reply time (median and p95), spend against budget. Each with the change from the previous period.
- **A list of what needs attention:** company down, budget low, app at its limit. It stays quiet when all is well, and has at most 2 levels, both in one colour family.
- **Headroom:** budget and rate limits shown as bars against the limit, with the date money runs out at the current rate. *No gateway we looked at shows a month-end forecast, so this could set ours apart.*
- **Per-app table:** requests, tokens, cost, answered %, median reply time, last request.
- **Request log row:** time, ID, app, status (with the reason), tokens in → out, cost, how long it took. A badge when the backup was used.
- **Request page:** each step as a bar on a time line (a waterfall), plus input/output tokens and cost.
- An "updated X ago" stamp, and a drill-down path: overview → app → log → one request.

## Which chart for which data

| Data | Chart |
|---|---|
| Something over time | Line. No second y-axis |
| Errors over time | Stacked columns, 2 parts (refused, failed) |
| Comparing apps | Sorted horizontal bars, or a table if there are many numbers |
| Reply time | Two lines: median and p95 |
| Budget, rate limit | Bullet graph: spent solid, held lighter, alert line, forecast outline |
| One request's steps | Waterfall: one row per step, bar start and length = time |
| Share of a whole | Not a pie. A bar or a list |

Rules: grey by default with one highlight, labels right on the lines (not a legend box), no rotated labels, 3 to 5 gridlines, bars start at zero, numbers like 4.66M with exact values on hover.

## How good dashboards look (real values)

- **Surfaces:** near-neutral, only a few lightness steps apart. Vercel's dark backgrounds are 0% and 4%; Linear goes from #08090a to #191a1b. Edges are 1px lines at 8 to 15% white.
- **Text:** 3 to 4 levels of grey. Labels are quiet, values are loud.
- **Type:** 13 to 14px. Numbers in tabular figures so columns line up (Vercel's rule).
- **Charts (Stripe, Tremor):** the headline number sits above the chart. Fixed heights (Stripe: 180px small, 320px featured). Horizontal gridlines only, no axis lines, a fill that fades to clear, a crosshair and tooltip on hover. The previous period is drawn dashed.
- **Tables (Vercel):** "—" for a missing value, IDs cut in the middle so both ends show, relative times ("2 min ago") with the exact time on hover.
- **Status:** colour plus a shape or word, never colour alone.
- **Motion:** under 300ms, ease-out.

## What changed from v3 to v4

- **Live map** opens with a one-line status, 4 KPI tiles (change + sparkline), the map, a "needs attention" list and limit headroom.
- **Usage:** 4 KPI tiles; a main line chart with last week dashed and a hover tooltip; small charts for errors (stacked) and reply time (median/p95); budgets as bullet graphs with the date money runs out; a per-app table with a CSV button.
- **Requests:** added Tokens (in → out) and Took. Relative times, IDs cut in the middle, a "backup" badge.
- **Request page:** steps as a waterfall, with skipped steps greyed out; a tokens-and-cost table with input and output.
- Tabular numbers in every table, sticky table headers, row hover.

## Where research disagrees with earlier picks (still your call)

- **Pure black page:** Material and Carbon advise dark grey (#121212 / #161616). Vercel itself uses pure black. Kept black, as you picked.
- **Sparklines in stat cards:** unslop says no; Few, Grafana and Stripe say yes. v4 has them, so you can judge.
- **Amber and red for warnings:** Few says use one colour family. v4 keeps amber and red, toned down, since budget alerts need to stand out.
- **The pie chart:** dropped in v3; the research agrees.

## Data v4 leaves out on purpose

- Cache hit rate: no caching in our scope.
- Time to first token: no streaming in our scope (cut on 20 Dec).
