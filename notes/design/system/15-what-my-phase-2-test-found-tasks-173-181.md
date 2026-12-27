# What my Phase 2 test found (tasks 173–181)

> Written 27 Dec 2026 by AI, from what I asked for while testing Phase 2. The tasks are in [tasks](../../work/tasks.md), stage Z. The order is in the [implementation plan](../../work/implementation-plan-phase-2-test-findings.md).
> If this file and the [decisions log](../../log/02-decisions-log.md) disagree, the log wins.

## 1. Goal

- Survey chat shows what the gateway does for it: which model the default is, and when the backup stepped in.
- The dashboard is easier to read: the request page in the dark theme, and colours for every status, role and kind of change.
- Less looking for things: sort the apps, see a request's key, get from a request to its provider's Usage, and hear a new alert.

## 2. Scope

| In | Not in |
|---|---|
| The default model's name in Survey chat (173) | A list of all the gateway's models for apps |
| "Answered by the backup, …" in Survey chat (174) | Saying who answered under every question |
| The request page in the dark theme (175) | New colours for the light theme, or for other pages |
| "Answered by" links to Usage (176) | |
| Show key on a request's page (177) | |
| Sorting on the Apps page (178) | Sorting on other pages |
| Colours in the lists (179) | |
| A sound for a new alert (180) | A switch for the sound, other sounds per kind of alert |

No table changes.

## 3. User stories

#### US-36: What the gateway did for my app (173, 174)

- **Given** the app's default is `gpt-6-luna`, **when** I open Survey chat's model list, **then** the first line says "Gateway's default · gpt-6-luna".
- **Given** Northwind is out of money, **when** I send an answer with `northwind-1` picked, in the middle of a chat too, **then** the next question comes and says "Answered by the backup, OpenAI" under it.

#### US-37: Who spends the most (178)

- **Given** 200 apps, **when** I click "Spent this month", **then** the biggest spender of all 200 is first. Another click puts the smallest first.

## 4. How it works

### Survey chat: the default model (173)

- New address on the gateway: `GET /v1/default-model`, with the app's key as for a chat. It answers `{"model": "gpt-6-luna"}`.
- It goes through the same key check as a chat, with the same refusals and the same protection from floods. It isn't a request to an AI: nothing is saved in the request log, and no limit counts it.
- The chat's server asks it for the page when the page opens and each time the model list is opened, so a change in the dashboard shows without a reload. The key stays on the chat's server.
- The name shows beside "Gateway's default", quieter, in the list and on the button. The search box finds it by the model's name too.
- If the gateway doesn't answer, or refuses, only "Gateway's default" shows. The chat doesn't wait for it.

### Survey chat: the backup (174)

- Only the gateway knows for sure that it was the backup: the default can change between two questions, and a provider that's marked down is skipped before the first try. So the gateway says it: the reply has the header `X-Answered-By-Backup: true` when another model answered than the one asked for (or than the app's default). It's there for streamed and whole replies.
- That works for a stream because the header only goes out with the first word, and after the first word there's no switch any more (70).
- Which provider it was, the chat takes from the model's name in the reply, as its icons do.
- The line is small and grey under the question, and it stays there for the rest of the chat. It isn't part of the question, so it's never sent back to the AI.
- Switching the model by hand in the middle of a chat already works (112).

### The request page in the dark theme (175)

- Today: a thin 13px code font on pure black boxes in a nearly black card, with small grey headings.
- The boxes get a dark grey that stands out from the card, and a clearer edge. The text is a little bigger and heavier, with more space between the lines. The headings (System, User, Assistant) and the fact names are lighter and easier to find.
- The light theme keeps its colours. Size and spacing are the same in both, so that nothing jumps when the theme changes.

### "Answered by" (176)

- The provider is a link to `/usage?provider=…`, with the arrow and the line of the app's link beside it. It shows all of that provider, not only the model.
- No link when nobody answered.

### Show key on a request (177)

- A "Show key" button in the "Key" fact, for admins only. It shows the key the request was **sent with**, also if that key was cancelled since. "cancelled" stands beside it already.
- New address: `POST /api/requests/{request ID}/key/show`, admins only. The look is saved first, as on the app's page: if it can't be saved, the key isn't shown. The audit says which key it was, by its date.
- A second click hides it. Leaving the page forgets it.
- No button for an unknown key: there's nothing to show.

### Sorting the apps (178)

- A click on a column's name sorts by it: Developers, Requests (7 d), Spent this month, Last used. Highest or newest first, another click turns it round. A click on "App" goes back to the names, A to Z, another click Z to A.
- An arrow shows which column and which way, also for screen readers (`aria-sort`). It works with the keyboard.
- The gateway sorts over all apps that match, then sends 50. "Load more" goes on behind the last one shown. Apps with the same value go by name.
- Deleted apps stay at the end in every order, as today. "Never used" counts as the oldest.
- It's kept like the search: coming back to the page finds it, a login doesn't.
- "Status" isn't sorted: `Status:unused` in the search finds those.

### Colours (179)

| Where | Green | Orange | Red | Others |
|---|---|---|---|---|
| Requests | Done | Refused | Failed | Running: blue. Backup: grey |
| Apps | Active | Unused 3 months | Deleted | |
| People, status | Approved | Waiting | Blocked | Removed: grey |
| People, role | | | | Admin: violet. Viewer: blue |
| Audit | Budget | Key looked at | Outage switch | Person: blue. App: violet. Developer: teal. Key: pink. Fake provider: grey |

- The same tag everywhere: a quiet background with the text in the colour, as "Refused" has today.
- Four new colours in the theme: blue, violet, teal, pink, each for dark and light. The text is easy to read on its background (at least 4.5 to 1).

### The sound (180)

- Two short, soft notes, made by the browser itself: no sound file.
- It plays when something pops up, once however many pop up together. So never for alerts that were already there after a login or a reload.
- A browser plays no sound on a page that nobody has clicked or typed on yet. Then the pop-up comes without it, and nothing else goes wrong.
- The dashboard only asks for alerts while its tab is on screen (89). In another tab there's no sound until I come back to it.

## 5. Data

No new tables or columns. 177 uses the action `key_looked_at` that's there.

## 6. API

| Address | Who | What |
|---|---|---|
| `GET /v1/default-model` | An app, with its key | `{"model": …}`, or the same refusals as a chat |
| `POST /v1/chat/completions` | | New: the header `X-Answered-By-Backup: true`, only when it was |
| `GET /default-model` on Survey chat | Its page | `{"model": …}`, or null when it isn't known |
| `POST /api/requests/{id}/key/show` | Admins | `{"key": …}` |
| `GET /api/apps`, `POST /api/apps/search` | Everyone approved | New: `sort` (name, developers, requests, spent, last_used) and `order` (asc, desc) |

## 7. Failures and edge cases

| Case | What happens |
|---|---|
| The gateway is off when Survey chat opens | "Gateway's default" without a model. The next time the list opens it's asked again |
| The default's provider is marked down | The chat shows the default's name all the same. The question then says that the backup answered |
| The reply breaks off after the backup started | The error shows as today, and no line |
| The key of a request can't be unlocked | The same message as on the app's page, and no look is saved |
| Two admins look at the same key | Two looks |
| An app's spending changes between two "Load more" | It can show in its old place until the list is loaded again. No app shows twice |
| The browser doesn't allow the sound | Only the pop-up |

## 8. Decisions that apply

- 27 Dec, me: all nine points, in the decisions log.
- **Small choices by the AI (27 Dec).** I can change each:
  1. The gateway says "it was the backup" in a header, instead of the chat guessing it from the model.
  2. A request's "Show key" also shows a key that was cancelled since.
  3. The colours in the table above.
  4. A click on a column's name sorts, instead of a separate pick list. The first click gives the highest first.
  5. Deleted apps stay at the end.
  6. No switch for the sound.

## 9. Testing

**Automated:** each address above with the right and the wrong person, a stream and a whole reply with and without the backup, all five sorts both ways over more than 50 apps with "Load more", equal values, the sound once for several alerts and none after a reload.

**By hand:**

| # | Do this | I should see |
|---|---|---|
| 1 | Open Survey chat's model list | "Gateway's default · gpt-6-luna" |
| 2 | Change Survey Chat's default model in the dashboard, open the list again | The new one, without a reload |
| 3 | Providers page: Northwind on "Out of money". In the middle of a chat, pick `northwind-1` and send an answer | The next question, with "Answered by the backup, OpenAI" |
| 4 | Northwind back on Normal, send another | No such line |
| 5 | Open a request with a long prompt in the dark theme | Easy to read |
| 6 | Click "Answered by" | Usage, with that provider picked |
| 7 | Show key on that page, then the Audit | The full key, then "Key looked at" |
| 8 | Apps: click "Spent this month" twice | The biggest spender first, then the smallest |
| 9 | Look at Requests, Apps, People and Audit, dark and light | The colours of the table above |
| 10 | Click anywhere on the dashboard, then make an alert | The pop-up with a sound |

## 10. Flagged, not built

- A switch to turn the sound off, or a sound while another tab is open.
- Sorting on the other pages.
