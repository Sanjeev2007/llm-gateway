# Decisions log

For the mentor report. Each entry: what I decided, why, what I rejected, and where the idea came from (me or AI).
"Why" stays blank until I fill it in myself.

| Date | Decision | Why | Rejected | Idea from |
|---|---|---|---|---|
| 17 Dec | Build an LLM gateway | Widest backend practice, most design choices to defend, can be cut down if late | Front Door, Fast Numbers (Search Desk parked) | Me |
| 17 Dec | Picked 24 items from a menu of 38 | | The other 14 | Menu: AI, from the docs of 5 real gateways. Picks: me |
| 17 Dec | Keep app keys (5), drop the other access items | Others not really necessary | 6, 7, 8, 9 | AI pointed out that budgets need 5. Dropping the rest: me |
| 17 Dec | Round 1 = 15 items, the rest in round 2 | Enough for useful pages and a UI that's actually useful | Building all 24 at once | The 15/9 split: AI. Agreed by me |
| 17 Dec | AI companies: OpenAI and Anthropic. $5 minimum each, about ₹950 total, not paid yet | | | Me. Prices: AI research |
| 17 Dec | Scope redefined as one whole of 20 features in 2 phases. All of the mentor's suggestions are in for now | I feel we can do it | The earlier 15 + 9 rounds | Extras: mentor. Search in the requests list: me. Phase split: AI |
| 17 Dec | General product, one copy per company. Each company creates and connects its own apps | A shared website is the fuller product but takes more time | One shared website for many companies (like Supabase) | General: me. One copy per company: AI, agreed by me |
| 17 Dec | Scope cut to 18 features + a demo app. Admin approves new sign-ups | To create some slack | Streaming and forgot password, for now | AI, agreed by me |
| 17 Dec | Only the admin creates an app's gateway key and sends it to the developer. Two roles stay | Keeps roles, control and access intact | Viewers can see keys; a separate developer role | Options: AI. Pick: me |
| 17 Dec | Request log keeps the full prompt and reply, plus the useful info saved separately | To get meaningful info out of it | Only cost and status | Keep everything: me. Save the useful info separately: AI |
| 17 Dec | Only admins see the audit. Removed people lose access straight away | | Viewers see the audit too | AI, agreed by me |
| 17 Dec | There must always be at least one admin | Otherwise nobody can manage the gateway | Letting the last admin step down | AI, agreed by me |
| 17 Dec | Watch for the first words, not the whole reply: no words in 10 s, a 10 s stop, or 60 s in total means switch to the backup | A dead reply is spotted in about 10 s, so the user doesn't wait 90+ s | One 30 s timeout with retries | Idea: me (wait for a started signal, 5-10 s). Receiving in pieces and the exact rules: AI |
| 17 Dec | Demo on real keys with a labelled demo price list, showing both costs | Real spending is a few cents, which looks too small to show budgets working | Scaling the real costs by a % | Bigger numbers: me. Separate price list: AI |
| 17 Dec | A switch that treats a real company as down | OpenAI can't be made to fail on demand | | AI, agreed by me |
| 17 Dec | OpenAI is the default for now, but an app can ask for a company. Budget has the final say: if that company has none left, tell the app, and it can choose the other one | | | Me |
| 17 Dec | Each app has a separate budget for each company | No company has one subscription that covers both | One budget per app | Me |
| 17 Dec | Short replies by default, unless the app asks for a long one | | | Me |
| 17 Dec | Reserve money from the budget before sending. Whoever comes first gets it | | | Me, after an AI hint (how a hotel holds money on a card) |
| 17 Dec | When the reply is complete, charge the real cost and release the rest of the reserved money | | | Me |
| 17 Dec | A reply that stops halfway is charged at our own estimate, from the words received | Something must be charged. The estimate may be a bit under or over | Nothing; the full reserved amount, which would probably be too much | Options: AI. Pick: me |
| 17 Dec | Small hiccup: try the same company 1 more time, then the other. Too fast, silent or out of money: go to the other. Written wrong: stop and tell the app | | 2 retries; retrying after 10 s of silence | Options: AI. Picks: me |
| 17 Dec | Before switching company, reserve from the app's budget for that one. Not enough: the app gets an error | | Sending it anyway and going over budget | Options: AI. Pick: me |
| 17 Dec | The 10 s timer restarts each time new words arrive | | One timer for the whole reply | Options: AI. Pick: me |
| 17 Dec | If both companies fail, the app gets a clear error with the request ID | | A simple error; keep trying | Options: AI. Pick: me |
| 17 Dec | Only admins can use the outage switch, on the dashboard | | Settings file only | Options: AI. Pick: me |
| 17 Dec | An app can have several gateway keys (changed on 18 Dec, see below) | | One key per app | Options: AI. Pick: me |
| 17 Dec | A leaked or lost key is cancelled first, then an admin creates a new one | | Keeping the old key until the new one is in use | Options: AI. Pick: me |
| 17 Dec | Removing a person logs them out straight away | | Checking their access on every click | Options: AI. Pick: me |
| 17 Dec | A change and its audit record save together or not at all (ACID) | | Keeping the change if the audit fails | Options: AI. Pick: me |
| 17 Dec | Using the outage switch goes in the audit | | Not recording it | Options: AI. Pick: me |
| 17 Dec | If the gateway or database is down, the app shows "AI is unavailable, try again" | | Still sending requests when only the database is down | Options: AI. Pick: me |
| 17 Dec | Dashboard pages: Usage, Requests, Apps with keys and budgets, People and audit, Live map | | Leaving the live map out for now | Map: me. Other pages: AI options, picked by me |
| 17 Dec | Scope goes from 18 to 20 features: a cap on simultaneous requests, and budget alerts | Budget alerts are important | Leaving both for later | Me |
| 17 Dec | Over the cap, the next request is refused | | Making it wait | Options: AI. Pick: me |
| 17 Dec | An admin sets the budget alert level for each app. Alerts show on the dashboard and go to admins by email | | Fixed at 80% and 100%; dashboard only | Options: AI. Picks: me |
| 17 Dec | The per-minute check counts tokens as well as requests | | Requests only | Options: AI. Pick: me |
| 17 Dec | Sign-up also asks for an email, so budget alerts can be sent to admins | | Keeping the addresses in the settings file | Options: AI. Pick: me |
| 18 Dec | One working gateway key per app. The Keys table still keeps cancelled ones | Simpler, and a leaked key is cancelled first anyway | Several working keys | AI suggested, I agreed |
| 18 Dec | User stories as "As a [who], I want [what], so that [why]", with acceptance criteria as "Given, when, then" | The most widely used format. No format was required. Given/when/then turns straight into tests | A plain checklist of acceptance criteria | Research: AI. Rule "use the most common one": me |

## UI references I picked (not decisions yet)

| Screenshot | For | What I liked | What I'd change |
|---|---|---|---|
| `ui-references/01-supabase-new-project-form.webp` | Keys | | |
| `ui-references/02-artificial-analysis-bar-charts.webp` | Usage | | |
| `ui-references/03-artificial-analysis-cost-charts.webp` | Usage | | |
| `ui-references/04-litellm-gateway-diagram.webp` | Live map | | |

## AI suggestions on my HLD

| My design | What AI said | Took it? | Why |
|---|---|---|---|
| The dashboard (UI) talks to the database directly, to show the request list | Send it through the backend instead, so the backend can check admin or viewer before anything is shown or changed (requirement 10) | Yes | |
| Didn't know where the requests-per-minute check goes | After the key check and before the budget check: the key says which app to count, and a flood is stopped before any budget work | Yes | |
| Save the request before calling the company, so a crash still leaves a record | Save it with the status "started" and change it to "done" when the response is saved. One stuck on "started" means something went wrong | Yes | |
| The request gets its ID when it comes in. Didn't know the format | `req_` plus random letters and numbers, like `req_8f3k2a9x`: easy to recognise and copy, and not guessable from the one before | No. Mine: app, date, time, then a random part, like `app1_20261217_163045_8f3k` (random part: AI) | For searching, the ID should make sense |
| Two requests at once: they arrive slightly apart, so the first one reserves | Arriving apart isn't enough, both could check before either reserves. Make the check and the reserve one single step in the database (ACID), so the second waits for the first | Yes | |
| Didn't know where the price lists go or who can switch | Keep both in the settings file. Whoever runs the gateway picks one before it starts, with no switch on the dashboard, so totals never mix real and demo prices | Yes | |
| Not discussed yet: tiny costs like $0.0002 | Save the exact amount with all its decimals, and only round when showing it on screen | Yes | |
| Store the gateway key itself, with only admins able to read the database | Store a scrambled version (a hash). Limiting who reads it doesn't protect a stolen copy, and the gateway can still check keys | Yes | |
| Fake provider: asked AI to decide | A separate box beside OpenAI and Anthropic, called the same way, so tests use the real path | Yes, AI decided | |
| Nothing yet for money reserved by a request that crashes | When the gateway restarts, release the money held by requests still marked "started", and mark them "failed" so it isn't released twice | Yes to releasing. Marking them "failed" was added by AI | |
| Basic tables: asked AI to do them | 9 tables: people, logins, audit records, apps, keys, budgets, companies, requests, request steps. Worked out from my HLD decisions | Drawn by AI, I still need to check them | |
