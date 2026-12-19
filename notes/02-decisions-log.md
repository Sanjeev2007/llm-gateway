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
| 18 Dec | Keep "operator" (whoever installs and runs the gateway, using the settings file) as its own role in the user stories, separate from admin | | Merging it into admin | Role: AI. Comparison: AI. Pick: me |
| 18 Dec | The outage switch only lists the real companies (OpenAI and Anthropic), not the fake provider. It's a product feature, not only for the demo | The fake provider is only there for the demo | Letting the switch work on the fake provider too | Me |
| 18 Dec | A rejected person's username goes on a blocked list and can't sign up again until an admin removes it from the list | | Letting rejected people sign up again | Me. Blocked list in the audit and admin-only: AI |
| 18 Dec | The live map gets its own user story (US-21), as an extra on top of the 20 | A picture is easier to understand, and it'll look good | Leaving it out of the user stories | Me |
| 18 Dec | Budgets reset every month | | A fixed total topped up by hand; admin picks the period per app | Options: AI. Pick: me |
| 18 Dec | Admin sets each app's requests per minute, starting at 60 | | Fixed 60 for every app; starting at 20 | Options: AI. Pick: me |
| 18 Dec | Admin sets each app's cap on requests at once, starting at 5 | | Fixed 5 for every app; starting at 10 | Options: AI. Pick: me |
| 18 Dec | Once an app is past its alert level, admins are emailed once a day until the budget resets or is raised (replaced 19 Dec: one email per drop, see below) | | One email only; one at the level plus one at 100% | Options: AI. Pick: me |
| 18 Dec | The gateway's own checks add under 100 ms | | Under 50 ms; under 200 ms | Options: AI. Pick: me |
| 18 Dec | If the database is down, requests are blocked with a clear error | | Sending them anyway and logging later | Options: AI. Pick: me |
| 18 Dec | Admin sets each app's tokens per minute, starting at 60,000 | | Starting at 20,000; starting at 100,000 | Options: AI. Pick: me |
| 18 Dec | Searching the request list takes under 1 s with 100,000 requests | | Under 1 s with 10,000; under 0.5 s with 100,000 | Options: AI. Pick: me |
| 18 Dec | An admin can use the outage switch from the live map by clicking a company. Viewers can only look | | Map only shows, switch stays on its own page | Options: AI. Pick: me |
| 18 Dec | The blocked list blocks the email as well as the username | Otherwise a rejected person could sign up again under a new name with the same email | Blocking only the username | Question: AI. Pick: me |
| 18 Dec | No priority or size on the user stories | Everything is being built, so there's nothing to rank | Must / Should / Could; S / M sizes | Question: AI. Pick: me |
| 18 Dec | An admin can rename and delete apps | | Only cancelling an app's key | Question: AI. Pick: me |
| 18 Dec | The fake provider shows on the live map, labelled "fake", under a realistic-sounding name | The whole project is the product, not just the map | Leaving it off the map | Question: AI. Pick: me |
| 18 Dec | AI writes a rough first draft of the full schema (columns, keys, DBMS topics), and I review it and add or remove things | Starting from scratch takes a lot of time | Designing it myself from a blank page | Me |
| 18 Dec | Scrap the AI schema draft. I design the schema myself, from scratch (replaces the line above) | An AI draft takes away the rule that I do the design myself | Reviewing the AI draft | Me |
| 18 Dec | Keys stay scrambled (only a hash is stored). No key search. To find which key a developer uses: match its first characters, or look at which key their requests came with | A stolen copy of the database can't be used to spend budget | Storing the key readable so it can be searched by any part | Ways to find the key: AI. Pick: me |
| 18 Dec | Old requests show the app and the key that sent them (kept, as in US-04b and to-do fix 3) | | Showing only the app | Me |
| 18 Dec | When the admin adds an app to the gateway, they also record who its developer is (confirmed 19 Dec: at least one developer is needed) | To track who has the app's key | No record of developers (only the admin knows) | Me |
| 18 Dec | An app can have more than one developer. Developers can be added to and removed from an app | Developers leave, and teams share apps | One developer per app, fixed | Me |
| 18 Dec | When a developer leaves or is removed from an app, the app's key is cancelled and a new one is made straight away | The person who left still has the old key | Keeping the old key working | Me |
| 18 Dec | After that key change, the admin sends the new key to the app's remaining developers. The app doesn't work until they put it in | Same as the 17 Dec rule: only the admin hands out keys | The gateway sending the key itself | Me |
| 18 Dec | If the only developer is removed, the old key is still cancelled and a new one made. The app and its new key stay, unused, until the app is deleted (replaced 19 Dec: a new developer can be added later) | | | Me |
| 18 Dec | Gateway keys are stored locked (encrypted) with a secret kept in `.env`, not as a hash. The admin can see an app's key any time. Replaces "store only a hash" (17 Dec) and "keys stay scrambled" (earlier today) | Shown once caused problems: a developer added later had no way to get the key | Hash plus making a new key when needed; storing it readable | Options: AI. Pick: me |
| 18 Dec | Admins can search keys by any part of the key. Replaces "no key search" from earlier today | Possible again now that keys are locked, not hashed | No key search | Me |
| 18 Dec | Other admins can see when a key was last looked at, and by whom | | Nobody knowing | Me |
| 18 Dec | Every look at a key is kept in a simple list: who looked and when. The last look is read from this list, not stored separately | A suspected leak on a past day can be traced, and each fact is stored in one place | Only the last look; storing the last look as well as the list | Clash with "each fact in one place": AI. Pick: me |
| 18 Dec | Key search runs only when the admin presses Enter, nothing shows while typing. Each key shown in the results counts as a look and goes in the list | Search shows full keys, so it's the same as looking | Live results while typing; search not counting as a look | Me |
| 18 Dec | A request keeps the cost it had at the time. A later price change in the settings file doesn't change old requests | It cost what it cost when it was sent | Working the cost out again from today's prices | Me |
| 18 Dec | With the real price list in use, requests have no demo cost. Both costs only when the demo price list is in use | The demo cost is only there for the demo | Always working out both | Me |
| 18 Dec | A request shows its tokens in, tokens out and model, and the model's input and output prices at the time, so its cost can be checked by hand even after prices change | Test for feature 5: costs match a sum done by hand | | Me |
| 18 Dec | Only the real cost is checked by hand. Requirement 5's test changed from "both costs" | The demo cost is only for the showcase | Keeping demo prices on each request so it can be checked too | Clash with the test: AI. Pick: me |
| 18 Dec | Unspent budget carries over: each month the monthly amount is added on top of what's left (e.g. $20 left + $50 = $70). Replaces "budgets reset every month" | | Starting each month from the monthly amount only | Clash with the reset decision: AI. Pick: me |
| 18 Dec | Each month's spending stays visible after the month ends | It's the main thing an admin looks back at | Forgetting last month's spending | Me |
| 18 Dec | If an app's budget isn't used for 3 months, the admins get an alert, and the monthly top-up stops by itself, since the top-up is automatic too | Unused money shouldn't pile up for a year | Letting it carry over with no limit | Me |
| 18 Dec | An app with a stopped top-up can still spend what's left. When it reaches $0, the top-up starts again and the $50 is added straight away | It shouldn't lose money it already has | Refusing its requests while money is left | Me |
| 18 Dec | After a restart, the top-up follows the new date: restarted on 10 May, the next $50 comes on 10 June, not 1 June. So a budget's month doesn't always start on the 1st | | Going back to the 1st of the month | Me |
| 18 Dec | An app's budget page shows the money left and, separately, the money reserved by requests still waiting for a reply | | | Me |
| 18 Dec | A request is checked straight away against the money that isn't reserved. Not enough: refused at once. If the app tries again after earlier requests finish and their extra is released, it goes through if the money is there | Matches "whoever comes first gets it" (17 Dec) and the under-100 ms checks | Making the request wait for earlier ones to finish | Clash: AI. Pick: me |
| 18 Dec | Changing an app's monthly amount mid-month doesn't touch what's left now; the new amount is added from the next top-up (e.g. $35 left + new $20 = $55 in April) | | | Me |
| 18 Dec | Each past month keeps what was added that month, even after the monthly amount changes (March still shows $50) | | | Me |
| 18 Dec | A refused request shows it was refused and why. The reason is stored as plain words, like "out of money" | Simple to read | A code plus a list saying what each code means | Me |
| 18 Dec | "Invalid key" is just another refusal reason, not its own mark | One place for every reason | Marking it separately | Me |
| 18 Dec | A failed request also has a reason in plain words, like "provider failed". Which company failed and how is left to the trace (feature 16) | | | Me |
| 18 Dec | A request stores when it was sent and when the reply came back. Time taken is worked out as the difference, not stored | Each fact in one place | Storing time taken too | Me |
| 18 Dec | Using the outage switch goes in the audit after all (who and when), as decided 17 Dec. Also, when a request finds a company down, that goes in the audit. Only whether each company is down right now is kept on the company | The gateway needs the audit to tell one outage from the next | Leaving the switch out of the audit (said, then dropped the same day) | Clash: AI. Pick: me |
| 18 Dec | When a request finds a company down, its audit record has no "who" (empty). Empty "who" means a company was found down | No person did it | | Me |
| 18 Dec | During one outage, only the first 2 requests that find the company down go in the audit: the first shows it's down, the second confirms it. The rest don't. Each new outage (marked up, then down again) gets its own 2 | Not 500 records for one outage | One record per request | Me |
| 18 Dec | The fake provider's mode isn't kept: after a restart it goes back to its default mode | It's only for tests | | Me |
| 18 Dec | Who did something and when (approved a person, created or cancelled a key) is kept only in the audit and read from there, not also on the person or key | Each fact in one place | Keeping it on the person or key as well | Clash: AI. Pick: me |
| 18 Dec | The key itself says whether it's cancelled, so the gateway can check it on every request without searching the audit | Checks must take under 100 ms | Reading it from the audit | Me |
| 18 Dec | Removing someone from the blocked list deletes their old sign-up, so they can sign up again | | Keeping the old sign-up | Me |
| 18 Dec | No separate blocked list table: the blocked list is just the sign-ups with status "rejected". When they were blocked is read from the audit | Username and email aren't stored twice | A separate blocked list table (HLD fix 1) | Clash: AI. Pick: me |
| 18 Dec | A dashboard login ends after a day without use, counted from when they last used it | Not logged out in the middle of work | Staying logged in for days; a day from logging in | Me |
| 18 Dec | A removed person isn't deleted: their status becomes "removed" (a 4th status), so the audit still shows their username | Their past actions stay readable | Deleting the person | Me |
| 18 Dec | A removed person's username and email stay taken: signing up with either is refused | | Freeing them for new people | Me |
| 18 Dec | A removed person can be brought back: an admin sets them back to approved, always as a viewer. An admin can promote them again | Undo a removal made by mistake | | Me |
| 18 Dec | An audit record of a change shows the old and new value and which app and company ("App 1's OpenAI budget changed from $50 to $20") | Readable later without guessing | Only "budget changed" | Me |
| 18 Dec | An audit record about a person (approved, promoted) shows that person's username | | | Me |
| 18 Dec | Audit records can't be edited or deleted; trying is refused | Mistakes can't be hidden | | Me |
| 18 Dec | Key looks go only in the audit. The separate key looks list is dropped; the last look is read from the audit | Each look stored in one place, and the audit shows everything | A separate key looks list (decided earlier today) | Clash: AI. Pick: me |
| 18 Dec | A key-look audit record shows the app and when that key was made, not the key itself | The key stays encrypted and in one place, and isn't shown to whoever reads the audit | Putting the key itself in the audit | Clash: AI. Pick: me |
| 18 Dec | Audit records are kept forever, never deleted, even when old | | Clearing out old records | Me |
| 18 Dec | A request that switched to the backup shows which company it switched to and why | | | Me |
| 18 Dec | When a reply stops halfway and the backup takes over, the first company's budget pays for the half it wrote. The request's cost shows both parts added together | Money really spent is counted | | Me |
| 18 Dec | A request that used two companies keeps how much each one used. The total is worked out from the parts, not stored | Each part can be checked by hand and charged to its own budget | One combined number | Me |
| 18 Dec | Each company's part of a request keeps its model, tokens in, tokens out, prices at that time, and how much it used | Can be checked by hand | | Me |
| 18 Dec | Model, tokens, prices and cost are kept only in each company's part of a request, not on the request itself, even when only one company was used | Each fact in one place | Keeping them on the request too | Clash: AI. Pick: me |
| 18 Dec | The company a request switched to isn't stored on the request; it's read from its parts and shown | Each fact in one place | Keeping switched_to on the request | Clash: AI. Pick: me |
| 18 Dec | Each part of a request keeps when it started; the earlier part went first | Order of parts can be told later | | Me |
| 18 Dec | A failed try that gets retried is kept: that it failed, the error, and when it was retried | Admin can see what happened | | Me |
| 18 Dec | A part is one try: a retry at the same company is a part of its own. When it was retried is read from the next part's start time | | One part per company | Me |
| 18 Dec | A try that failed before writing anything shows model and prices empty, tokens zero, cost zero | | | Me |
| 18 Dec | No switch reason stored on the request. Normal switch: read the failed part's error. Outage switch: worked out from the audit (company marked down at that time) | Each reason in one place | Keeping switch_reason; keeping it only for outage switches | AI suggested (I asked). Pick: me |
| 18 Dec | An admin sets each app's request and token limits per minute; a change applies straight away | | | Me |
| 18 Dec | A request refused for going over a limit has the reason "too many requests" plus which limit was hit (requests or tokens per minute) | | | Me |
| 18 Dec | For the trace, each check on a request (key, limits, reserve, settle) keeps when it started and ended | A slow request can be explained | | Me |
| 18 Dec | Each check in the trace shows passed or failed | Admin sees which check stopped a request | | Me |
| 18 Dec | Status and reason stay on the request as deliberate copies (denormalization), even though the checks and parts could give them | Clearer and faster to show and search. Written once, never changed, so they can't drift | Working them out from checks and parts each time | AI suggested dropping reason (I asked). Pick: me |
| 18 Dec | Each part keeps when it ended; how long it took is worked out | | | Me |
| 18 Dec | Usage page totals are added up from the request log, not stored | Always match the log | | Me |
| 18 Dec | An admin sets each app's cap on requests running at once; how many are running is counted from requests with status "started" | | | Me |
| 18 Dec | After a gateway crash, requests still "started" are marked failed on restart, reason "gateway crashed", and their reserved money goes back to the budget | They don't block the app's cap forever | | Me |
| 18 Dec | Crash mid-reply: the part is failed with "gateway crashed", tokens and cost empty (unknown). Nothing is counted while a reply arrives. Known limit: the budget can come out slightly under | Crashes are rare and the loss is tiny; counting live costs a write per piece and slows every reply | Saving a running token count while the reply arrives | AI suggested (I asked). Pick: me |
| 18 Dec | Budget alert level is a dollar amount, set by an admin per app per company. It goes off when the money left (carry-over included) is that amount or less | | | Me |
| 18 Dec | A budget alert sends one email when the money left first drops to the alert amount, not one per request after. If a top-up lifts it back above and it drops again, one more email | No email flood | | Me |
| 18 Dec | The gateway remembers a budget alert email was sent, even after a restart, so it isn't sent twice | | | Me |
| 18 Dec | "Alert email sent" is kept on the budget month, yes or no | A new budget month starts at each top-up, so it resets on its own | | Me |
| 18 Dec | Features 1, 2 and 3 store nothing in the database. The model list (model, company, real and demo prices) lives in the settings file; provider keys stay in `.env` | Matches "a second company by changing only the settings file"; old requests keep their own price copies | A models table in the database | AI suggested (I asked). Pick: me |
| 18 Dec | For each developer the gateway keeps a name and email | Admin can see who they are and contact them | | Me |
| 18 Dec | A developer on several apps is stored once, so a change of email is made in one place | Each fact in one place | | Me |
| 18 Dec | When a developer was added to or removed from an app is kept only in the audit; the app lists only current developers | Each fact in one place | Keeping added and removed dates on the app too | Clash: AI. Pick: me |
| 18 Dec | Audit records about a developer keep their name and email as they were at the time (a snapshot, like prices on a part) | The audit can't be edited, so it shows what was true then | | Clash: AI. Pick: me |
| 18 Dec | A developer on no apps is removed from the developer list; the audit keeps their name and email | | | Me |
| 18 Dec | An app has a name. Who added it, and when, is only in the audit | Each fact in one place | Keeping who added it on the app | Clash: AI. Pick: me |
| 18 Dec | App names are unique, even after the app is deleted; adding an app with a taken name is refused | | | Me |
| 18 Dec | A deleted app is kept and marked deleted, so its old requests still show its name and that it was deleted | Old requests stay readable | Really deleting the app | Me |
| 18 Dec | Deleting an app cancels its key and stops its budgets topping up | | | Me |
| 18 Dec | Demo cost is kept on each part, like the real cost; the request's demo total is added up from the parts | Each fact in one place | Demo cost on the request | Me |
| 18 Dec | Made-up-key request IDs start with the word invalid (invalid_20261217_163045_8f3k). "invalid" is a reserved app name | Works in links (no #, %, $); can't clash with a real app | Symbols like $512334%@#$! | Me |
| 18 Dec | A request doesn't store its app; it's read from the key | The key always tells the app (3NF: no app → key → request copy) | Keeping app on the request | Me |
| 18 Dec | Apps can be renamed; old request IDs keep the old name (a snapshot) | IDs never change | Not allowing renames | Me |
| 18 Dec | An app's old names stay taken after a rename | No two apps' request IDs start the same | | Me |
| 18 Dec | An app's old names are read from the audit's rename records when checking if a name is taken | Each fact in one place | | Me |
| 18 Dec | Carried-over money is stored on each budget month (deliberate copy) | Working it out means going back through every month since the start | Working it out each time (my first pick) | Me |
| 18 Dec | Reserved money is stored on the budget month, changed as requests start and finish | | Adding it up from waiting requests | Me |
| 18 Dec | Each request keeps how much it reserved | Needed to release it at the end or after a crash | | Me |
| 18 Dec | The budget month's reserved stays as a deliberate copy of the waiting requests' reserved amounts, both updated in one transaction | Fast budget check on every request | Adding it up each time | Clash: AI. Pick: me |
| 18 Dec | The fake provider's default mode, after a restart, is to answer normally | | | Me |
| 19 Dec | Usernames can't be changed once signed up | Username can be the primary key of People | Allowing username changes | Me |
| 19 Dec | One person can stay logged in on several devices at once | | Logging out the older device | Me |
| 19 Dec | Audit records about a key store the key's id (a foreign key), never the key itself | Links each key-created, cancelled and looked-at record to the exact key | Matching by app and when the key was made | Clash: AI. Pick: me |
| 19 Dec | key_made_at dropped from audit records; when a key was made is read from its "key created" record | Each fact in one place | Keeping key_made_at | Clash: AI. Pick: me |
| 19 Dec | General rule: never store a fact twice. Always read it from the original, unless the copy has a real use or makes it faster (then it's a deliberate copy, written down as one) | Each fact in one place, with planned exceptions | | Me |
| 19 Dec | Keys and all 8 DBMS topics worked out from my schema answers (in 07-schema). Relational DB. Apps, Keys, Developers, Parts, Budgets, Budget months, Audit records and Logins get an id as primary key; Requests use request_id, People use username, Companies their name, the link and Checks a two-column key. Audit who/person stay text, not foreign keys | Every choice cites an answer; app name can change (Q118) and an unblocked sign-up is deleted (Q48) | | AI from my answers. Pick: me |
| 18 Dec | Requests with a made-up key are saved too, marked as "invalid key" | Requirement 7: save every request, including blocked ones | Not saving them | Me |
| 18 Dec | AI writes the tables' attributes from my answers only, and asks its questions so the answers turn into attributes | My answers already decide the tables; writing them up is just rewording | Writing the attributes myself after the questions | Me |
| 18 Dec | Requests with a made-up key get an ID with an "invalid" marker where the app normally goes, then date, time and random part (exact marker still open) | There's no app to start the ID with, but the ID should still make sense when searching | Marker at the end, after an app name | Me |
| 19 Dec | Update the user stories (US-04a, US-06a, US-11, US-09b, US-21, deleting an app) before drawing the UI flows | The flows then rest on final stories and won't need redrawing | Drawing the UI flows now, alongside the tables | Options: AI. Pick: me |
| 19 Dec | On an app's page the key is hidden until an admin clicks to see it. Each click is a look in the audit | | Always showing the full key (every page open a look) | Question: AI. Pick: me |
| 19 Dec | A viewer sees only the start of an app's key (like `gw_8f3k…`), never the full key | | Showing viewers nothing of the key | Question: AI. Pick: me |
| 19 Dec | The alert after 3 months without use shows on the dashboard and is emailed to the admins, like budget alerts | | Dashboard only; email only | Question: AI. Pick: me |
| 19 Dec | Budget alert emails: one email when the money left first drops to the alert amount, one more only after a top-up lifts it back above and it drops again. Replaces "emailed once a day" (18 Dec) | | Once a day while under | Clash between two 18 Dec decisions: AI. Pick: me |
| 19 Dec | A deleted app's requests are refused with the reason "app deleted" | | "key cancelled" | Question: AI. Pick: me |
| 19 Dec | Deleting an app is final; it can't be brought back | | An admin bringing it back, like a removed person | Question: AI. Pick: me |
| 19 Dec | Deleting an app takes its developers off it. A developer left on no apps is dropped from the developer list (the audit keeps them) | | Keeping them listed on the deleted app | Question: AI. Pick: me |
| 19 Dec | A deleted app still shows on the Apps page, marked deleted, and its past spending still counts in the Usage page totals. It isn't shown on the live map | | Hiding it everywhere except its old requests | Question: AI. Pick: me |
| 19 Dec | The fake provider is always shown on the live map, labelled "fake", in every copy of the gateway | | Only during the demo | Question: AI. Pick: me |
| 19 Dec | Adding an app still needs at least one developer (18 Dec decision kept) | | An app starting with no developers (my first pick today) | Clash with the 18 Dec decision: AI. Pick: me |
| 19 Dec | A developer's email is unique: a second developer with a taken email is refused | | Allowing the same email twice | Question: AI. Pick: me |
| 19 Dec | To add a developer, the admin types a name and email. If the email belongs to an existing developer, it's linked to that developer, not stored again | | Picking them from the developer list | Question: AI. Pick: me |
| 19 Dec | If the typed email belongs to a developer saved with a different name, their name changes to the typed one, and the audit records it | | Keeping the saved name; refusing until fixed | Question: AI. Pick: me |
| 19 Dec | Answer the open questions that change screens, and write the app-developer stories, before starting the UI flows | | Drawing the unaffected screens first and answering along the way | Options: AI. Pick: me |
| 19 Dec | UI flows: AI draws boxes only from my stories, and asks me quick picks for anything they don't decide (pages, navigation, landing page, where actions live) | The design stays mine | AI designing the screens itself | Options: AI. Pick: me |
| 19 Dec | After an app's only developer is removed, an admin can add a new developer later and send them the app's new key. Replaces "stay unused until the app is deleted" (18 Dec) | | The app staying unused until deleted; refusing to remove the only developer | Clash: AI. Pick: me |
| 19 Dec | UI flows are drawn on a new Claude whiteboard of their own | | Adding them to the HLD board; markdown with mermaid; Excalidraw | Options: AI. Pick: me |
| 19 Dec | People and Audit are two separate pages in the menu | | One "People and audit" page | Options: AI. Pick: me |
| 19 Dec | A viewer doesn't see admin buttons at all (hidden, not greyed out) | | Greyed out; greyed out with an "admins only" note | Options: AI. Pick: me |
| 19 Dec | An app's page is one page with sections: key, developers, budgets, limits | | Tabs; separate pages for key, budgets and developers | Options: AI. Pick: me |
| 19 Dec | A new app is saved with no key; the admin clicks "Create key" on its page | | Making the key straight away when the app is saved | Options: AI. Pick: me |
| 19 Dec | Pages: admin has Usage, Requests, Apps, People, Audit, Live map. A viewer has the same without Audit, and People is look-only | Matches "a viewer can look at everything except the audit" | Viewer without People | Options: AI. Pick: me |
| 19 Dec | One search box at the top of the Apps page finds apps by name, and (admins only) by any part of a key | I also want to search apps at the top of the Apps page, plus search by key | A separate Keys page; two boxes; one box with a "by name / by key" pick | Options: AI. Pick: me |
| 19 Dec | The outage switch has its own page, Companies (OpenAI and Anthropic with Mark down / Mark up), as well as on the live map | | Top bar on every page; live map only; on the Usage page | Options: AI. Pick: me |
| 19 Dec | The admin sets the fake provider's mode on the dashboard | | Only test scripts set it; both | Options: AI. Pick: me |
| 19 Dec | Admins and viewers both land on the Live map after logging in | | Usage; Apps; Requests | Options: AI. Pick: me |
| 19 Dec | The Companies page has two boxes: OpenAI and Anthropic up or down, and the fake provider's mode. Viewers see it without buttons | | Companies for admins only; a separate Fake provider page | Options: AI. Pick: me |
| 19 Dec | Budget alerts and the 3-month alert show as a short bar on every page, linking to the app's Budgets section, where they show too | | Bar only; an Alerts page; only on the app's page | Options: AI. Pick: me |
| 19 Dec | Every final action (delete app, cancel key, remove developer, reject a sign-up, remove a person, mark a company down) first shows an "Are you sure?" box saying what will happen, with Confirm and Cancel | | Only for deleting an app and cancelling a key; no confirm | Options: AI. Pick: me |
| 19 Dec | A rejected or removed person who tries to log in sees "wrong username or password", the same as a wrong password | | A message saying their access was refused or removed | Options: AI. Pick: me |
| 19 Dec | The New app form has everything: name, at least one developer, each company's monthly amount and alert level, and the limits and cap (filled in at 60, 60,000 and 5) | | Name and developers only; name, developers and budgets | Options: AI. Pick: me |
| 19 Dec | A request's page: a summary strip at the top (ID, app, status, cost, time), then its steps drawn as boxes joined left to right, each with its result and time. A switch to the backup branches off. Prompt and reply below | Idea from a trace picture I found (wallets joined left to right) | A step table under the drawing; a plain numbered list | Idea: me (picture). Options: AI. Pick: me |
| 19 Dec | On an app's page, each section shows its values in boxes you can type in, with a Save button | | An Edit button that opens a small form | Options: AI. Pick: me |
| 19 Dec | Someone not logged in always sees the Login page first, with a "Sign up" link | | The Sign-up page first while nobody has an account | Options: AI. Pick: me |
| 19 Dec | After signing up (not the first person), they go straight to the "waiting for approval" screen, with a Log out button | | Back to Login, then the waiting screen on logging in | Options: AI. Pick: me |
| 19 Dec | The "Demo prices" label shows only on the money pages (Usage, Requests, a request's page, an app's Budgets section), and says clearly the prices are demo | | In the top bar of every page | Options: AI. Pick: me |
| 19 Dec | Usage page: a pick at the top (cost, tokens, requests, errors). The line chart shows that number per day, the bar chart per app, and the table has rows by app, model and day | | Cost-only charts; the bar chart per model | Options: AI. Pick: me |
| 19 Dec | An admin can close the warning bar; the warning stays in the app's Budgets section until it's fixed | | The bar going only when the warning is fixed | Options: AI. Pick: me |
| 19 Dec | A deleted app can be opened from the Apps list, look-only: no buttons, past budgets, its cancelled key, marked deleted | | Not clickable | Options: AI. Pick: me |
| 19 Dec | People page has three lists (Waiting, People, Blocked). Clicking a person opens their page, where the buttons are | | Buttons on each row | Options: AI. Pick: me |
| 19 Dec | Removed people stay in the People list, marked "removed" | | A fourth list, Removed | Options: AI. Pick: me |
| 19 Dec | Apps search: app names filter while typing; key matches show only after Enter | | Enter for both | Options: AI. Pick: me |
| 19 Dec | Someone logged out by the gateway (a day without use, or removed) sees the Login page with a "You've been logged out" line | | The Login page with no message | Options: AI. Pick: me |
| 19 Dec | Viewers see the warning bar too and can close it any time; it shouldn't keep coming back for them | It shouldn't be persistent for the viewer | Admins only; viewers with no close button | Options: AI. Pick: me |
| 19 Dec | Each role gets its own flow: the UI-flows board has 3 pages, New person (sign-up, waiting, login), Admin and Viewer, each with its own full set of screens | Their flows are different | 3 sections on one page; full admin flow plus a short viewer flow | Separate flows: me. Pages: Options: AI. Pick: me |
| 19 Dec | UI-flows board is one page with a block per role, stacked: New person, then ADMIN with the whole admin flow below it, then VIEWER with the whole viewer flow below it. Screens are boxes and arrows show the path from one screen to the next. Replaces the 3 board pages | "Admin then below the whole admin flow, then viewer then below that the whole view flow … but just not everything in one flow" | 3 board pages; roles side by side | Me (picture) |
| 19 Dec | No Operator block on the UI-flows board: the operator only changes the settings file, so there is no screen to draw | "if we are changing in settings file not needed" | An Operator block saying "no screens" | Options: AI. Pick: me |
| 19 Dec | Board made clearer for a newcomer: a "how to read" key in each block, a glossary at the top, a "what's different from Admin" box in Viewer, one "menu" arrow into a labelled column of menu pages, the shared box renamed "Not a screen: what every … page has", open questions marked "not part of the design". Story tags kept (needed to trace each line) and explained in the key | "ok fix the stuff needed to make it more clear" | Removing the story tags | List: AI. Go-ahead: me |
| 19 Dec | Sign-up with a blocked username or email says "This username or email is blocked" | | Vague "can't sign up with these details"; pretend it's taken | Options: AI. Pick: me |
| 19 Dec | Sign-up page has "Already have an account? Log in" linking back to Login | | No link | Options: AI. Pick: me |
| 19 Dec | A person still waiting for approval who logs in stays on Login, which says "Your account is still waiting for approval" | | Login takes them to the Waiting screen | Options: AI. Pick: me |
| 19 Dec | Menu is a sidebar on the left of every page. Order: Live map, Usage, Requests, Apps, Companies, People, Audit (viewers: no Audit). Log out sits at the bottom of the sidebar, nowhere else | "put the log out in the bottom of the menu if its a sidebar" | Top bar; Requests or Apps first; Log out on its own Account page (picked first, then changed) | Options: AI. Pick: me |
| 19 Dec | Clicking OpenAI or Anthropic on the Live map opens a small box over the map with its state and Mark down / Mark up (viewers see the box without buttons) | | Go to the Companies page | Options: AI. Pick: me |
| 19 Dec | Requests list columns: time, app, company, model, status, time taken, tokens in and out, cost | | Fewer columns | Options: AI. Pick: me |
| 19 Dec | Fake provider mode on the Companies page: pick a mode, then press Save; the change goes in the audit | | Saved straight away; not in the audit | Options: AI. Pick: me |
| 19 Dec | "Are you sure?" also before Remove from blocked list, but not before marking a company back up | "not for company back up but for removing someone from the blocked list" | Box for both; box for neither | Options: AI. Pick: me |
| 19 Dec | Audit page has filters: who, kind of change, and dates | | No search; one search box | Options: AI. Pick: me |
| 19 Dec | A viewer can open a person's page, look only | | Lists only | Options: AI. Pick: me |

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
