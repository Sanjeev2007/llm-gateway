# Ideas from my review (tasks 160–167)

> Written 25 Dec 2026 by AI, from what I asked for while reviewing ("for the now items do all of it"). The tasks are in [tasks](../../work/tasks.md), stage X. The order is in the [implementation plan](../../work/implementation-plan-review-ideas.md).
> If this file and the [decisions log](../../log/02-decisions-log.md) disagree, the log wins.

## 1. Goal

- See a whole provider, or a whole app, without adding it up myself: on Requests, Usage and the Live map.
- The Live map also shows money: who has the biggest budget, and who spends the most.
- Get faster from one page to the next: from a request to its app, and on People straight to the right list.

## 2. Scope

| In | Not in |
|---|---|
| A request's app opens that app's page (160) | |
| Tiles at the top of People (161) | |
| Usage: a provider pick, tokens in and out, no "Answered" column (162, 163) | A CSV, a line per app (84, 85) |
| Requests: groups by app and by provider, search by app or developer (164) | Picks for app and status (81, 82) |
| Live map: what a band's thickness means, and a provider pick (165, 166) | Requests that move live (92) |
| | **Anything by model.** Each provider has one model today, so it would show the same as by provider. It comes with 82, 111 and 112 |

No table changes. Everything is added up from what's saved.

## 3. User stories

#### US-28: One provider's traffic (163, 164, 166)

- **Given** I pick Anthropic on Usage, **when** the numbers come, **then** they're only of what was sent to Anthropic, also in every graph and table.
- **Given** I pick Anthropic on the Live map, **when** the map is drawn, **then** it shows only the apps that called Anthropic, and only Anthropic on the right. In Budget it's the apps with a budget there, whether they called it or not.
- **Given** I group the requests by provider, **when** I open "OpenAI", **then** I see OpenAI's requests, newest first.

#### US-29: Where the money is (165)

- **Given** I open the Live map, **when** I look at the bands, **then** the thickest one is the app with the biggest monthly budget.
- **Given** I switch to "Spent" or "Requests", **when** the map is drawn again, **then** the thickness follows that, and I can see which one is on.

#### US-30: Who needs me (161)

- **Given** 3 people wait for approval, **when** I open People, **then** I see "3" at the top, and a click brings me to them.

## 4. How it works

### From a request to its app (160)

- The app's name in a request's details is a link to that app's page, on its Usage tab. It looks like a link: an arrow beside it, and a line under it when pointed at.
- A deleted app's page exists, so its name is a link too. "Unknown key" has no app, so it isn't one.

### People: tiles (161)

- Three tiles above the search: **Waiting for approval**, **People** and **Blocked**, each with how many there are.
- They always count everyone, whatever is searched, so they come from the gateway beside the lists.
- A click opens that list if it's collapsed, moves the page to it, and puts the keyboard's focus on its heading.
- While something is searched, a list without a match is hidden. A click on its tile then empties the search first, because the tile promises the whole list.
- "Waiting for approval" has the orange tone while someone waits. With 0 it's as quiet as the others.
- The page moves smoothly, or at once for people who turned animations off.

### One provider (163, 166)

- **What belongs to a provider:** a request with a try there. Cost and tokens are only those of the tries there. A try that failed counts too.
- **Refused before any provider was called** (an unknown key, no budget): belongs to none, so it isn't in the numbers while a provider is picked. The page says so in one line.
- The pick is a list with "All providers" first, right of the timeframe. It's kept like the timeframe: per page, also in the address, until I change it or log out.
- On Usage it's on the Usage page and on an app's Usage tab. "Budget this month" there keeps showing all providers. A click on an app in "By app" takes the pick along, as it does the timeframe.
- On the Live map everything follows it: the tiles, the 20 apps, "other busy apps" and the page it opens. "Spent this month" is then that provider's spending and budgets.

### Tokens in and out (162)

- The Tokens tile says the total, and under it **In** and **Out** as two readable numbers, not one gray line.
- "By app" and "By model" have a column for each instead of one "Tokens".
- "Answered" is gone from Usage: the column in "By app" and the tile. How many were refused and failed stands at their graph. The Live map keeps its tile.

### Requests in groups (164)

- A pick beside the search: **All**, **By app**, **By provider**. All is today's list.
- Grouped, the page lists the groups with how many requests each has, the most first. All are closed. Opening one loads its 50 newest, with "Load more".
- **By app:** each app, and one group "Unknown key". Deleted apps are there too. 50 groups at first, then "Load more", which asks for all groups up to there again. So an app that sent more in the meantime isn't missed.
- **By provider:** the provider a request was tried at last, as in the list. One group "No provider" for those that were refused before.
- A search counts inside the groups: groups without a match aren't shown.
- The pick, and which groups are open, are kept like a search. A new search or another pick closes the groups: each open one reads the messages for itself, and many at once would slow down the apps' own requests.
- **Search by field:** `App:` and `Developer:` (their name or email) work beside the words, by the rule of the other searches, with the same small boxes. A request belongs to the developers who are on its app **now**.
- An ID still finds exactly that one request.

### What a band's thickness means (165)

| Pick | Left: an app | Middle | Right | Follows the timeframe |
|---|---|---|---|---|
| **Budget** (opens first) | Its monthly budgets together | All of them, "a month" | Each provider's share | No |
| **Spent** | What its requests cost | All of it | What each provider cost | Yes |
| **Requests** | How many it sent | All of them | Answered, failed, refused | Yes |

- The pick stands in the card's head, right beside the search. Both stay in the same place whatever is picked. All three are visible, and the one that's on has another colour. It's kept like the timeframe.
- **The 20 apps are the 20 biggest by the pick**, so another pick can bring other apps. The same for "other apps" and the page it opens. An added app stays.
- Failed, refused and unknown keys have no band in Budget and Spent: they have no budget and cost nothing. A failed try that did cost something is in its provider's band.
- An app with a budget of $0, or none, has no band in Budget.
- **Budget** is the monthly amount I set. Money carried over isn't in it. The total is the one in the tile "Spent this month".
- **Spent** uses demo or real prices, as the rest of the page.
- The card's heading says what it shows: "Monthly budgets", "Spent, last 3 days", "Traffic, last 3 days". The words on the right say what thicker means.
- Pointing at a band says its amount, and in Requests what it says today.
- A click on an app takes the timeframe and the provider along to its page, as "By app" on Usage does.
- With a provider picked, only apps with some of what's measured there are drawn, and an added one.
- A try counts by when its request arrived, as on Usage. Before, the map went by the try's own time.

## 5. Data

Nothing new is saved. Budgets are `budgets.monthly_amount`, spending is the costs of `request_attempts`, a provider is `request_attempts.ai_provider_id`.

## 6. API

All behind the login, as today. New parts only.

| Address | New |
|---|---|
| `GET /api/people` | `everyone`: `{"waiting": 3, "people": 12, "blocked": 1}`, whatever is searched |
| `GET /api/usage`, `GET /api/apps/{id}/usage` | `?provider=openai` |
| `GET /api/requests/groups?by=app` or `by=provider` | `{"groups": [{"app": {"id", "name", "deleted"} or null, "requests"}], "more"}` or `{"groups": [{"provider": "openai" or null, "requests"}], "more": false}`, both with `price_list`. Takes `search`, and for apps `show`, how many groups to show |
| `GET /api/requests` | `?app=12` or `app=none`, `?provider=openai` or `provider=none`, beside `search` and `before` |
| `GET /api/live-map` | `?measure=budget`, `spent` or `requests`, and `?provider=openai`. Each app, the gateway and each provider then has an `amount` as money for the first two |
| `GET /api/apps?others=true…` | The same `measure` and `provider`, so the list is the map's. In the page's own address the map says `?bands=`, the Apps page `?measure=` |

- A name that's no provider, or no measure, is refused as a bad request.
- `measure` left out means budget, on both addresses.

## 7. UI

- The look is the one of every page (156–159): tiles, lists and picks that are already there. No new kinds of parts.
- The Live map's pick is the segmented control of the Usage page (Cost, Tokens, Requests).
- In a window under about 1,325 px, the heading gets its own row and nothing is cut.
- Money has thousands separators on every page: $64,349.15.
- People's tiles: the waiting number is orange while someone waits. "People" counts the removed ones too, as its list does. No tiles while I'm the only person.
- A request's search takes `app:` and `developer:` as fields now, so these words can't be searched for in messages.

## 8. Failures and edge cases

| What happens | Result |
|---|---|
| A provider without a request in the timeframe | Usage: "No usage in this timeframe". Live map: its box with 0, no bands. In Budget the bands of its budgets stay |
| No app has a budget | "No budgets yet", with the pick still there |
| Nothing was spent | "Nothing spent in this timeframe" |
| `?provider=` or `?bands=` in the address isn't known | As if it weren't there |
| A group's requests can't be loaded | The message and "Try again" inside that group |
| An app is renamed or deleted while the groups are open | The next load shows it. No error |
| The gateway can't be reached | As on every page |

**Known limits**

- With the 1,000 dummies, the 20 biggest budgets are about 5% of all budgets, so "other apps" fills most of the Budget view. It goes when the dummies go.
- Once a request can have tries at two providers (67–73), it counts under both on Usage and the Live map, and under the last one in the groups. Its tokens and cost are only those of the picked provider. Whether it's answered, its reply time and its reason are the whole request's: to be decided with 67–73 if that should stay so.
- With a provider picked, Usage leaves out the requests refused before any provider was called. A line on the page says so.
- A link to a page with a provider pick says `provider=all` or a provider's name. Without it, the page opens on its own last pick.
- Budget, Spent and the tile "Spent this month" can differ: the tile is always this month, Spent follows the timeframe.
- Requests of deleted apps are in the middle's number and have no band, as today.

## 9. Decisions that apply

| Before | Now | Task |
|---|---|---|
| A band's thickness is always requests | Budget first, with a switch | 165 |
| "Answered" on Usage, as a tile and in "By app" | Gone | 162 |
| Usage and the Live map are always about all providers | A pick | 163, 166 |
| The search on Requests only knows IDs and words | Also `App:` and `Developer:` | 164 |

**Small choices by the AI.** Not picked by me. Any of them can change.

1. The third thing a band can mean is money spent. I named two of three, and the AI proposed this one.
2. The groups are closed at first, the biggest on top.
3. A tile on People empties a search that hides its list.
4. The tiles on the Live map follow the provider pick too.
5. "In" and "Out" get a column each in the tables.

## 10. Tasks

| Task | Read here |
|---|---|
| 160 | From a request to its app |
| 161 | People: tiles |
| 162 | Tokens in and out |
| 163 | One provider |
| 164 | Requests in groups |
| 165 | What a band's thickness means |
| 166 | One provider |

## 11. Testing

### Automated

| Task | Tests |
|---|---|
| 160 | A link for an app and a deleted one, none for an unknown key |
| 161 | The numbers with and without a search. A click on a collapsed list, and on one a search hides |
| 162 | The columns, and In plus Out is the total |
| 163 | Every number against numbers added up by hand for one provider. All providers together equal no pick, apart from the refused ones. An unknown name |
| 164 | The groups add up to all requests, with an unknown key, a deleted app, a refused request and a search. "Load more" in a group and of the groups. `App:`, `Developer:`, both together |
| 165 | Each pick's 20, others and totals by hand. The budget total equals the tile. No budgets, nothing spent |
| 166 | As 163, on the map. "Other apps" opens exactly the apps it stands for, for each pick |

### By hand

| Task | Do | See |
|---|---|---|
| 160 | Open a request, click its app | The app's Usage |
| 161 | Collapse "Blocked", click its tile | The page moves there, and it's open |
| 162 | Open an app's Usage | In and Out are easy to read. No "Answered" in "By app" |
| 163 | Usage: pick Anthropic, then an app in "By app" | Only Anthropic, also on the app's page |
| 164 | Requests: By app, open one. Then `Developer:` and a name | That app's requests. Then only that developer's apps |
| 165 | Live map: Budget, Spent, Requests | The bands change, and the one that's on has another colour |
| 166 | Live map: pick a provider, click "other apps" | One provider on the right. The Apps page lists those apps |
