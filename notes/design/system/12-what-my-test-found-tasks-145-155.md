# What my test found (tasks 145–155)

> **Before Phase 2.** Written 25 Dec 2026 by AI from the nine points of my test, my picks, the two mockups I said OK to, and the code on `phase-1-review`.
> If this file and the [decisions log](../../log/02-decisions-log.md) disagree, the log wins.
> **Status:** built 25 Dec on `phase-1-review`, waiting for my test. In which order and which files: [implementation-plan-test-findings](../../work/implementation-plan-test-findings.md).
> The "Build" and "Done when" lines are in [tasks](../../work/tasks.md) and aren't repeated here.

## 1. Goal

I tested Phase 1 by hand and found nine things. After these tasks:

- a search is still there when I come back, until I clear it
- people and apps can be searched by field, like `role:admin`
- the People page stays readable with 1,000 people
- the Live map shows at a glance who sends how much, and where it goes
- the Usage page has its graphs, and each app has a Usage page of its own
- an alert amount is set with a slider

## 2. Scope

| In | Not in, and where it is |
|---|---|
| The four searches stay (145) | How far "Load more" had gone, and where the page was scrolled to |
| Search by field on People and Apps (146, 148) | By field on Requests: app and status are 81 and 82 |
| Lists that collapse, only lists with a match (147) | |
| Flow bands (149, 150) | A map that moves by itself (92), "Needs attention" (94) |
| Alert slider (151) | The warnings themselves (88–90) |
| Graphs on the Usage page and per app (152–154) | CSV, a line or bar per app, the change from the period before, the budgets of all apps with the day the money runs out (83–87) |

No table changes, so nothing is done to the real database.

## 3. User stories

#### US-25: Come back to my search (145)

- **Given** I searched on Requests, Apps, People or Audit, **when** I open something and come back, **then** my search and its results are still there.
- **Given** I searched, **when** I log out, **then** the search is forgotten.

#### US-26: Search by field (146, 148)

- **Given** I'm an admin on the People page, **when** I type `role:admin raj`, **then** I see only admins with "raj" in their username or email.
- **Given** I'm on the Apps page, **when** I type `status:unused`, **then** I see every app that wasn't used for 3 months, and no other.
- **Given** I type only a word, **when** the search runs, **then** it works as before.

#### US-27: One app's usage (154)

- **Given** I click an app, on any page, **when** it opens, **then** I see its cost, tokens, requests, errors and reply times for the timeframe I pick.
- **Given** an app's Usage and the Usage page show the same timeframe, **when** I compare them, **then** the numbers are the same.

Changed: **US-17** (Usage page: the graphs come now, with one line for all apps) and **US-21** (Live map: bands instead of cards, and a click on an app opens its page).

## 4. How it works

### A search that stays (145)

- What's kept: the text and, on the Audit page, "Who" and "Kind of change". On People also which lists are collapsed. On Apps also the apps a key was found in.
- It's kept in the memory of the dashboard, next to the pages and above them: it lives as long as someone is logged in. Logging out, an ended login and a reload all throw it away by themselves, so there's no list of things to clear.
- **Never in an address or in the browser's storage.** On the Apps page the text may be a part of a key.
- Coming back asks the gateway again, so the results are fresh. It shows the first 50.
- **The key search isn't asked again.** Each match is saved as a look in the audit, and coming back to a page isn't a look. What it found is kept instead, until the text changes.
- After I change an app (its name, key, budgets or developers, or I delete it), what the key search found is dropped, or its row would show the app as it was. The text stays in the box, and Enter asks again.
- **A timeframe is kept too** (my pick after a second look): each page has its own, until I change it or log out. It's also in the page's address, so a reload keeps it for the page I'm on, and the other pages start again. The Live map opens on 3 days, Usage and an app's page on 1 month.

### Search by field (146, 148)

One reader for both pages, in `core/search.py`. It splits what's typed into fields and the rest:

| Typed | Means |
|---|---|
| `raj` | As today: any place that's searched |
| `role:admin` | Only the role |
| `role:admin status:approved` | Both have to fit |
| `role:admin raj iyer` | The role fits, and "raj iyer" as one text is found, as today |
| `name:"raj iyer"` | Quotes for a value with a space |
| `role: admin` | The same as `role:admin` |
| `role:` | Not finished yet, so it's left out |
| `team:red` | No such field: searched as plain text, as today |

| Page | Field | Fits when |
|---|---|---|
| People | `name:`, `email:` | The text is anywhere in it |
| | `role:`, `status:` | The word on the page starts with it: Admin, Viewer; Waiting, Approved, Removed, Blocked |
| Apps | `name:` | The text is anywhere in the app's name, or in the name of a developer who is on it now |
| | `developer:`, `people:` | It's anywhere in the name or email of a developer who is on the app now |
| | `email:` | It's anywhere in the email of a developer who is on the app now |
| | `status:` | The word starts with it: active, unused, deleted |
| | `key:` | Admins only, on Enter: part of a gateway key, as the key search without a field |

- Capitals don't count, in the field's name either. `%` and `_` are plain characters.
- `role:` finds nobody who is waiting or blocked, because no page shows a role for them (the rule since 136).
- **"Unused"** isn't saved anywhere. It's worked out from the last use, or from the day the app was added. The search has to use the same rule as the word on the page, over all apps, or the two disagree.
- The Live map's "Add an app" box uses the same address, so it can do this too, but not `key:`.
- **A row says why it's there:** an app found by a developer has "Developer: …" beside its name. With `name:` and plain words only if the app's own name doesn't have the text, or a search for "a" would name a developer on every row.
- **The box shows which words it knows.** When the colon is typed, `name:` becomes `Name: ` with a small box around it. The space is added only when typing, not when pasting. `team:` isn't a field, so it stays as it is. The rule is the gateway's (`core/search.py`), written once more for the browser in `shared/searchFields.ts`, with the same test cases. Requests and Audit have no fields, so nothing changes there.

### People (147)

- While something is searched, a list without a match isn't shown. If all three are empty, "No one matches" shows once.
- A list's heading is a button that collapses it. The number of people in it stays visible.
- A collapsed list stays collapsed during a search: its number says how many match.

### Flow bands (149, 150)

The layout is the mockup's: [live-map-flow-bands](../../ui/live-map-flow-bands.html). The look came later the same day: [live-map-chrome-bands](../../ui/live-map-chrome-bands.html), and the list of apps from [2c-sized-by-traffic](../../ui/type-options/2c-sized-by-traffic.html).

- **Left:** the 20 busiest apps, and before them the one I added. Then one row for "86 other busy apps", drawn as one thin line per app. Then "Unknown key".
- **Middle:** the gateway, with its number of requests. Pointing at it also says how many are running now.
- **Right:** a band per provider for what it answered, one for what failed there, and one for what the gateway refused.
- **Thickness** is the number of requests, on one scale for the whole map. A band is never thinner than 2 pixels, so a small app is still there. One request is never drawn thicker than 2 pixels either, so three requests don't look like thousands.
- **Colours:** five that repeat, so neighbours always differ. Green is "answered". Red is only for failed, refused, and unknown keys, which are always refused.
- An app or provider without requests has its name and a 0, and no band.
- Pointing at a band, or moving to it with the Tab key, says its numbers under the map and dims the others.
- **Other busy apps:** a click opens the Apps page with only those apps, in the map's timeframe. Keys can't be searched in that list, because a key's app may not be one of them.
- **The light** flows along all bands and through the box, 7 pixels a second, in 10 small moves a second. The drawing never changes: long strips with a pattern lie over it, each cut to its bands, and only slide. That costs far less than painting the bands again: in the real Safari 7 to 12% of one processor core more than the still Usage page (two rounds of 11 seconds, macOS's own drawing counted, the graphics chip not). It stands still on a hidden page and with animations turned off. Pointing at a band doesn't stop it: a veil lies over the others.
- **An app's name** stands beside its number and band. Its size goes from 13 to 17 pixels by the square root of its requests, beside the busiest single app. It's never bigger than its row has room for, so a thin band has at most 15.

### The alert slider (151)

- The slider goes from 0% to 100% of the monthly amount in the box, in steps of 1%. The left end means no alert.
- **The dollar amount is what counts** (18 Dec). Moving the slider writes dollars in the box. Typing in the box moves the slider. A new monthly amount moves the slider and leaves the dollars alone.
- An alert above the monthly amount is allowed, as today, because money left can include last month's. The slider is then at its right end, and the text says the real percentage.
- Without a monthly amount, or with $0, the slider can't be moved.
- A viewer sees the amounts only, as today.

### Usage numbers (152)

- One function adds up the request log for a timeframe, for all apps or for one. Both pages use it, so they can't disagree.
- **A graph needs steps.** Per day for most timeframes. A last hour has 12 steps of 5 minutes, and up to 3 days go per hour, or there would be one or two points. More than 120 days go per month.
- Steps start on the gateway's clock (midnight here), and the first and last can be cut off by the timeframe. A step without requests is there with zeros, and without a reply time.
- **Cost and tokens** come from every try at a provider. **Reply times** come from answered requests only, as on the Live map.
- **By model:** the tries that reached a model. A try that failed before any model answered has none, so it's only in the totals and under "why".
- **Why refused or failed:** the saved reason, the ten most frequent, then the rest as one row.
- The small trend line in a tile leaves out the last step while the timeframe still runs, because that step isn't over yet and would always seem to drop.
- A graph over more than one day has the date on its axis, also when it goes per hour.
- An app in "By app" opens its page on the same timeframe.

### Usage and Settings (154)

- `/apps/1` opens on Usage. `/apps/1?tab=settings` is Settings. Changing the tab doesn't add a step to Back.
- What's typed on Settings and not saved is lost when leaving the tab, as when leaving the page today.
- "Budget this month" shows per provider the money left, spent, reserved, and where the alert is. It's what the app's address already gives.

## 5. Data

Nothing new is saved. Everything is worked out from `requests`, `request_attempts`, `apps` and `budget_months`.

## 6. API

All of it under `/api`, for everyone approved, unless it says otherwise.

| Address | Changes | Task |
|---|---|---|
| `GET /people`, `GET /people/more` (admins) | `search` understands fields | 146 |
| `POST /apps/search` | `search` understands fields | 148 |
| `GET /live-map` | See below | 149 |
| `GET /usage` | `timeframe`, `from`, `to`. Without one: 1 month | 152 |
| `GET /apps/{id}/usage` | New. The same, for one app. An app that doesn't exist: 404 | 152 |

**`GET /live-map`**, what changes:

```
apps:        [{ id, name, requests, refused, failed }]     the 20 busiest, before them the added one
other_apps:  [{ id, requests, refused, failed }]           every other app that sent something, busiest first
gateway:     { running, requests, refused, unknown_key }
providers:   [{ …as today, answered, failed }]             tries; a running one is in neither
```

`apps_not_shown`, an app's `developers` and a provider's `requests` go, because the map no longer shows them.

**`GET /usage` and `GET /apps/{id}/usage`:**

```
price_list:  "real" | "demo"
step:        "5-minutes" | "hour" | "day" | "month"
total:       numbers
series:      [{ starts_at, …numbers }]                     every step of the timeframe, oldest first
models:      [{ provider, model, requests, tokens_in, tokens_out, real_cost, demo_cost, median_ms }]   highest cost first
reasons:     [{ status: "refused" | "failed", reason, requests }]   the 10 most frequent; the rest as one with reason null and status null
apps:        only on /usage: [{ app, …numbers, last_request }]      highest cost first, unknown keys last

numbers:     requests, done, refused, failed, tokens_in, tokens_out, real_cost, demo_cost, median_ms, p95_ms
```

- `median_ms` and `p95_ms` are null without an answered request.
- `apps` holds every app with a request in the timeframe. The page shows 12 and "Load more", as in the mockup, without asking again.

## 7. UI

**The look (156–159).** All of it is my pick of 25 Dec, from prototypes.

| Part | How it works | Where |
|---|---|---|
| 3D look, version C | Edges, shadows and faces are variables, one set for each theme | `theme.css`, `shared/tiles.css`, `shared/tables.css` |
| Metal | The bands' tones, once for the map, the lines, the columns and the bars | `shared/metal/` |
| Animations | Lines and bars draw themselves once when they appear | the graphs' own CSS |
| Font | Mona Sans, wide. Digits are as wide as they are, so decimal points can be a few pixels apart in a column | `theme.css` |
| Circling light | One listener for the whole dashboard. The ring is cut out of a layer over the box, with one sliding strip on each side | `shared/LoopLight.tsx`, `shared/loopRing.ts` |

The two mockups are what I said OK to: [live-map-flow-bands](../../ui/live-map-flow-bands.html) and [app-page-usage](../../ui/app-page-usage.html), at 1440×900, dark and light.

**Colours of the mockups**, checked for colour blindness and contrast against both backgrounds. The graphs now use the richer tones of the metal look (`shared/metal/metal.css`), with the same meaning:

| For | Dark | Light |
|---|---|---|
| Bands 1–5 | `#5b8ffc` `#c9902f` `#1fa3b6` `#9a6ce8` `#e65a96` | `#3a72e8` `#b07614` `#0a94a8` `#8a4fc4` `#d1508f` |
| Main line, median | `#5b8ffc` | `#3a72e8` |
| p95 | `#c9902f` | `#b07614` |
| Refused columns | `#a97ae0` | `#8a4fc4` |
| Failed columns | `#e5484d` | `#c62a2f` |

| State | What shows |
|---|---|
| No requests in the timeframe | Usage: "No usage in this timeframe", with the timeframe picker still there. On an app's page, "Budget this month" stays too |
| No apps at all | As today |
| Another timeframe is loading | The old numbers until the new ones are there |
| The gateway can't be reached | As on every page, with "Try again" |

- The heading of a graph says its step: "Cost per day", "Cost per hour".
- A percentage is cut, not rounded, on the Live map and on Usage: 99.99% shows as 99.9%, so one failure in thousands doesn't show as 100%.

## 8. Failures and edge cases

| What happens | Result |
|---|---|
| I come back and my search now finds nothing | "No … match", with the text still in the box |
| The role of the person changed meanwhile | The page asks the gateway again, which decides, as today |
| `name:"raj` without the second quote | The quote is taken as the start of the value |
| `status:nonsense` | Nothing matches |
| Two tries for one request, on two models | Each model counts it. The total counts the request once |
| A custom timeframe of 20 years | Per month, so 240 steps |
| The clocks change | That day has 23 or 25 hours, and is still one step |
| 1,000 busy apps | 980 thin lines. Too thin to tell apart, so the row's number and a click on it matter |

**Known limits**

- On a window under about 1100 pixels long app names on the map are cut with "…". At 700 the map scrolls sideways.
- `add-usage` works best within about a week after `add`. Later it can put requests on the wrong month.
- After an undo, a field's word can stay in small letters until something is typed. It still works.

- Requests of deleted apps are in the gateway's number on the Live map but have no band, because deleted apps aren't on the map (19 Dec). None in `llm_gateway_phase1` today.
- When a backup or a retry comes (Phase 2), one request can be two tries, so the right side can hold more than the gateway. It's drawn to the gateway's height.
- A request that's still running is in the gateway's number, but in no band on the right, so the right side is then a little lower.
- What a key search found is out of date if another admin changes the app meanwhile, or I do in another tab. It stays until I press Enter or change the text.
- When another person logs in from another tab, this tab can show the last person's Apps search until the gateway answers.
- `role:` without a value finds everyone, but already counts as a search on People, so empty lists are hidden.
- The numbers of one step in a graph only show when pointing with the mouse. Screen readers get the totals.
- Reply times of steps can't be added up to the total's: a median isn't a sum.

## 9. Decisions that apply

My picks are in the [decisions log](../../log/02-decisions-log.md), all from 25 Dec.

| Before | Now | Task |
|---|---|---|
| Cards and green lines on the Live map (v6, 140) | Flow bands with five colours | 150 |
| "Running now", the developers and "+… more" on the map | Running is said when pointing at the gateway. The other two are gone, as in the mockup | 150 |
| The small Usage page (23 Dec): 7 days, no graphs | Timeframe and graphs | 153 |
| Usage opens on the last 7 days | On 1 month, as in the mockup | 152 |
| An app's page is one page | Two tabs, Usage first | 154 |
| Usage rounds percentages, the Live map cuts them | Both cut, as in the mockup. That was open since 143 | 153 |

**Small choices by the AI.** Not picked by me. Any of them can change.

- The space after a field's word, and that a pasted text doesn't get one.
- One loop around a text box takes about 13 seconds: at the bands' pace it would be almost 2 minutes.
- The single glint along a band that's pointed at is gone, because it looked like a second light over the flow.

1. The steps of a graph: 5 minutes, hour, day or month, by the length of the timeframe.
2. Coming back shows the first 50 again, not all that "Load more" had added.
3. A key search isn't run again on coming back; what it found stays.
4. The words after the fields are one text, as today, and the order doesn't matter.
5. A collapsed list stays collapsed while searching, with the number of matches.
6. A new app opens on Settings, because its key is made there.
7. "By app" shows 12 first, as in the mockup, then 50 more each time.
8. Ten reasons at most, then "other reasons".
9. Costs on Usage have four decimals under $10 and two from $10, as in the mockup.
10. "Failed" and "Refused" on the Live map only have a row when there are some.
11. A stopped or $0 budget whose month is over shows $0.00 spent on the Usage tab.
12. In "By app", the last request is a date and time, not "2 min ago", as in the mockup.

## 10. Tasks

| Tasks | Read here |
|---|---|
| 145 | Section 4: A search that stays |
| 146, 148 | Section 4: Search by field. Section 6 |
| 147 | Section 4: People |
| 149, 150 | Section 4: Flow bands. Sections 6 and 7 |
| 151 | Section 4: The alert slider |
| 152 | Section 4: Usage numbers. Section 6 |
| 153, 154 | Section 4: Usage numbers, Usage and Settings. Section 7 |

## 11. Testing

### Automated

| Tasks | Tests |
|---|---|
| 145 | Search, leave, come back: the text and the call to the gateway. Empty it, come back. Log out and in. A key search isn't asked twice, and its text is in no address |
| 146 | Each field, two fields, a field and a word, quotes, an unknown field, an empty value, capitals, `%` and `_`. The same for "Load more" |
| 147 | Only lists with a match. One "No one matches". Collapse, leave, come back |
| 148 | `status:unused` against the word in the rows, also on the first and last day of the 3 months and at the end of a month |
| 149 | The numbers against numbers added up by hand, with a deleted app, an unknown key, a running request and an added app |
| 150 | A link per app, "other busy apps" to `/apps`, the numbers on pointing, no requests at all |
| 151 | Slider to box, box to slider, a new monthly amount, no monthly amount, an alert above it, the left end saves no alert |
| 152 | Every number against numbers added up by hand. Each step size. Two tries for one request. A deleted app. The two addresses agree |
| 153, 154 | The picks, another timeframe, no requests. The tab in the address, a viewer, a new app |

### By hand

| Task | Do | See |
|---|---|---|
| 145 | Search "3" on Requests, open one, go back by the menu | "3" and its results |
| 146 | `role:admin` on People | Only the "People" list, with admins |
| 147 | Collapse "People", open Requests, come back | Still collapsed |
| 148 | `status:unused`, then `developer:` with a name | The right apps |
| 150 | Pick 1 month, point at a band, click it | Its numbers, then the app's page |
| 151 | Move a slider, type in the box | Each follows the other |
| 153 | Switch Cost, Tokens, Requests, and the timeframe | The line, the tiles and the tables change |
| 154 | Click an app on the Live map, then Settings, then reload | Usage first, and Settings stays after the reload |
| 145 | Pick another timeframe on Usage, go away and come back, then log out and in | It's kept, then 1 month again. The Live map has 3 days |
| 148 | Type `name:` on Apps, on People and in the Live map's search | `Name: ` in a small box |
| 150 | Point at a band and wait | The others are darker, and the light goes on |
| 159 | Click into a search box. Rest the pointer on a row for 1.5 seconds. Log out and do the same on the log-in page | A thin light circles, without a gray outline |
| All | Dark and light | It looks like the prototypes |

## 12. What I have to do

**Decisions:** none before the building. Section 9 has eight small choices to look at.

**Checks:** the "By hand" table, as admin and as viewer.

**Be ready to explain in review:**

- Why the search isn't in the address: it may be a part of a key, and addresses are kept by browsers and logs.
- Why "unused" is worked out and not saved: it changes by itself as days go by, and a saved copy would be wrong the next morning.
- Why the alert is saved in dollars and not as a percentage: that was the pick of 18 Dec, and a changed budget then doesn't move the alert by itself.
- Why the Usage page and the app's page use one function: two would drift apart.
- Why the bands repeat five colours: twenty that everyone can tell apart don't exist.
