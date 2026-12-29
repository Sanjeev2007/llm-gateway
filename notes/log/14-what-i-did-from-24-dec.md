# What I did, from 24 Dec, noon

> My own work: what I decided, reviewed, tested and asked for. What the AI built is at the end, in short.
> The times are those of my prompts, not how long something took. Claude keeps this up to date.
> The reasons behind the decisions are in the [decisions log](02-decisions-log.md).

## In short

| | What I did |
|---|---|
| **Decided** | The new table format and names, the scope of Phase 2, the final UI (v6), how the Live map and the whole dashboard look |
| **Reviewed** | The Phase 1 feedback file, the table format, the real database after the change, the schema |
| **Tested by hand** | The whole dashboard on 25 Dec, twice. It led to tasks 145–167 |
| **Ran** | The AI as orchestrator with subagents, and which models it may use |
| **Set up** | TablePlus / TablePro for the database, DBeaver, Sourcetree for git |

## Thu 24 Dec

**12:14–12:36 · Feedback on Phase 1**
- Wrote the full feedback list: table columns, names, the audit, searches, the Live map's timeframe, dummy data, folders, duplicate code.
- Set a goal for myself: explain every operation from the page to the backend to the database, down to the file and function. I couldn't yet explain how the waiting page refreshes after an approval.
- Added to Phase 2: limits against floods, streaming, an email to admins, changing the model.
- Set the rule: Phase 2 starts only when the Phase 1 feedback is done.
- Looked for free tools, installed DBeaver and Sourcetree, and picked what I use for what.

**13:13–14:01 · Design and database names**
- Picked the direction for the UI, added five simplifications, and locked v6 as the final design.
- Answered the open questions on dates, searches, timeframes and error messages.
- Decided the names of the tables and columns, such as `ai_providers`, `gateway_keys` and `key_fingerprint`.
- Decided that someone who is unblocked goes back to waiting.

**14:03–14:49 · Phase 2 scope and the tables**
- Locked the scope of Phase 2: no more demo apps and no second copy.
- Went through the new tables in a throwaway database, asked where the data of people and developers comes from, and why the key has a fingerprint.
- Approved the table format, the uniqueness rules and the indexes, and reviewed the feedback file.

**18:42–20:43 · Planning, partly by voice**
- Asked for the tasks, the design file and the plan, with what can be built side by side.
- Answered the open questions, also the AI's nine small choices.
- Decided: one branch and one pull request, the folders first and then the database, and the real database is changed itself, not a copy.
- Checked that every task has a model and an effort.

**20:55–22:23 · Start of the build**
- Started round 6. At 22:22 I gave the go for rounds 7 to 9 in one go, with the real database, and went to sleep.

## Fri 25 Dec

**07:22–08:09 · Checked the night's work**
- Opened the changed database myself and checked it: everything is linked by id.
- Asked that the schema on GitHub and on the whiteboard use the exact names, in reading order.
- Noticed that the folder structure in the notes wasn't updated.
- Started my hand test.

**11:17–14:15 · Hand test, first round**

| What I found or wanted | Became |
|---|---|
| 1,000 dummy apps with the same name | 130 |
| A search on Requests is gone when I come back from a request | 145 |
| People can't be searched by role | 146 |
| Long lists on People can't be collapsed | 147 |
| Apps can't be searched by field | 148 |
| The Live map doesn't show the traffic well | 149, 150 |
| No slider for the alert amount | 151 |
| Usage has no graphs, and an app has no usage of its own | 152–154 |

- Looked at four designs for the Live map and picked the flow bands: 20 apps, in colours, with one thin line for each other app.
- At 14:15 I finished the test and gave the go for tasks 145–155.

**17:23–17:37 · Hand test, second round**
- Found: `name:` and a developer's name don't find apps, the timeframe jumps back, and "other busy apps" opens the list of all apps.
- Asked for: sample usage with some apps at zero, the developer shown beside a found app, simple animations, the timeframe on the left, 3 days as the Live map's start.
- Moved the notification center to Phase 2.
- Set the rule: nothing is pushed or merged before I've reviewed all of it.

**17:33–18:57 · How it looks**
- Picked the 3D look C, after I sent it back: first there was too much white, then almost none. It goes on every page.
- Sent the bands back until they looked like chrome, with a picture of what I meant, and told the AI to research it instead of guessing.
- Picked the "Waist" box for the gateway and the slow, flowing light.

**19:07–20:43 · More looks, in two chats**
- Asked for the new README with pictures.
- Asked for the light that circles around text boxes and rows, also on the log-in page and in the light theme.
- In the other chat: looked at fonts, picked Mona Sans for every page, the apps' names sized by traffic, and the metal look for all graphs.
- Found that the light stops when I point at a band.
- Asked that `name:` corrects itself to `Name:` with a small box.

**21:19–21:34 · Review**
- Had the AI measure what the Live map's light costs my Mac.
- Reviewed the pages and wrote down nine new ideas: groups on Requests, tiles on People, provider picks, the Live map by budget, and more. Gave the go for all but the "by model" parts, which wait for Phase 2 (tasks 160–167).

**From 22:15 · Review of the new parts**
- Noticed that "Answered" was still on the Usage page as a tile, and had it removed.
- Tried to add an app with a taken name: the message only came after Save. Had it changed, so that it shows while filling in the form. Decided that sign-up does the same.
- Said to push and merge: tasks 114–167 went to `main` with PR 35.

## Sat 26 Dec

**Evening · Phase 2 begins**
- Looked at the AI's product brief and postponed it: Phase 2 keeps the confirmed scope, and I build on the brief later.
- Said what my mentor wants in Phase 2: the scope I proposed, plus the five things of 24 Dec (108–112).
- Answered all open questions for Phase 2: how money is reserved for a second try, the limits against break-ins, emails through Gmail, what the notification center shows, and how the Live map moves.
- Had the task list, the design file and the implementation plan written.

## Sun 27 Dec

**Night · Phase 2 is built**
- Said that all of Phase 2 is built in one go, without questions, while I sleep. Nothing is merged before I've tested it.

**Morning, from 09:27**
- Asked if it's done. It wasn't: the Mac had been asleep on battery from 04:45 to 08:48. Had it finished.
- Checked that nothing from Phase 2 is on `main`.

**Evening · Testing Phase 2**
- Tested Phase 2 by hand and found 12 things, from hard-to-read prompts in the dark theme to a chat that doesn't say when the backup answered. First had them only noted, then built.
- Asked for a sound for new alerts.
- Made a Gmail app password and tried the "forgot password" email with it: it came and the link worked. Found that my old password was accepted as the new one, and had that refused.
- Put a login code for admins off until after Phase 2.
- Had Phase 2 merged into `main` with my own message, and with proof in the pull request (PR 36).
- Had my real database changed: dummies out, Phase 2's tables in.
- Had the README, the schema notes and both whiteboards brought in line with the 13 tables, with the exact names.
- Had the rest of the HLD whiteboard (Parts 1 to 8) rewritten from the plan to what's built.
- 29 Dec: asked why the dummy data was gone since Phase 2, and had it put back into the real database.

## What the AI built in that time

| When | What | Tasks |
|---|---|---|
| 24 Dec, evening | Folders and names | 114–116 |
| 24–25 Dec, night | New tables and the v6 look, then searches, timeframes, dummy data, clean-up. The real database was changed after a backup | 117–144 |
| 25 Dec, afternoon | What my first test found | 145–155 |
| 25 Dec, evening | What my second test found, the new look, the README | 156–159 |
| 25 Dec, from 21:34 | The ideas from my review | 160–167 |
| 27 Dec, night and morning | Phase 2 on the branch `phase-2`, tried with the real providers on a copy of my data | 67–113, 168, 169, 172 |
| 27 Dec, evening | What my Phase 2 test found | 173–182 |

## Still mine to do

- Go through the code flow by flow, so that I can explain it.
- Learn the basic PostgreSQL queries.
