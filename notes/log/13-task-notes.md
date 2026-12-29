# Task notes
One line per batch. Full block only when something happened
(wrong prediction, rejection, bug, quiz gap).

Copy these:

```
Batch N (tasks a–b) · learning|ai|ai-screen · model: <name-effort> · read: full|test-list|click · bugs: none|<names>

## Batch N: <name>   (only when something happened)
Predicted:
Happened:
I was wrong about:
Rejected:
Can I explain it?:
```

---


## Batch 3: Tables and locked keys
Predicted:
Task 8: "I guess this completely works on the Postgres SQL part of thing. So it creates the necessary tables that we have planned earlier, and then it'll populate the tables with the necessary attributes again which you have decided earlier, and then create the keys for the required attributes. So all this is done when we this is done, and everything is verified once we try to create a company with the name that already exists, and if it refuses, then our keys and everything is set correctly."
(Clarified after: "For task 8, I did main apps. Also, keys in the sense I meant the database keys there. And yes, I did design the schema and columns and everything. So that was a typo.")
Task 9: "this key is again encrypted and isn't stored as plain text"
Task 9, the row after the seed: "ID is basically key ID must basically what I probably will use to search, right? Because since every key is assigned a key ID, also the key attribute is the complete key. App is when which app uses this current key, so it's a reference attribute. Cancelled means whether it indicates whether this key is cancelled or not. This is my prediction."
Happened:
I was wrong about:
Rejected:
Can I explain it?:

## From batch 4 on (new process, 22 Dec: the AI writes all the code, I test by hand and review)
Batch 4 (task 10) · model: opus · bugs: none
Batch 5 (tasks 11, 12, 14) · model: opus · bugs: a broken character in a message crashed the reply (found by a test, fixed)
Batch 6 (task 13) · model: opus · bugs: none
Batch 7 (task 15) · model: opus · bugs: none
Round 0 (fixes F1–F7, clean-ups C1–C7 on PR 2) · model: opus · bugs: none
Round 2, PR 4 (tasks 25–27) · model: 25 and 26 sonnet-high, 27 opus-high · bugs: a crash while saving a failure could print a company's error text, key included, in the server log (found by the agent, fixed) · tested with the real keys by the AI on 23 Dec, everything matched
Round 2, PR 5 (tasks 28–34) · model: 28 opus-medium, 29 and 31 opus-high, 30 opus-medium planned but built by the same opus-high agent, 32 and 34 sonnet-medium, 33 sonnet-high · bugs, all found by the reviews and fixed: look-alike usernames, password hashes in database errors, two gateway copies logging each other out, an old password getting in while it's changed, another website clearing the login cookie, a late sign-up answer thrown away, the wrong screen after a login ended
Round 3, PR 6 (tasks 35–43) · model: 35 opus-high, 36 and 37 sonnet-medium, 38 haiku-medium, 39 and 41 opus-medium, 40 sonnet-high, 42 and 43 sonnet-medium · bugs, found by the building agents and the reviews, and fixed: a removed person's click inside a page didn't lead to Login, a blocked email could sign up again with an invisible character in it, "Load more" on the audit could stay forever, or leave records out together with "Try again", closing the password box while it saved could hide a refusal, the audit's filters could stay empty without saying so, an earlier block hidden when someone signs up again with other capitals, the new tables' styles making the Live map's labels bigger, three tests that passed with the code broken
Round 4 (tasks 44–52, 60–63) · model: 44, 50 and 51 opus-medium, 45 and 49 sonnet-medium, 46–48, 52, 62 and 63 opus-high, 60 and 61 sonnet-medium · bugs, found by the reviews and fixed: changing budgets and crash recovery could block each other, Cancel could cancel a key made meanwhile, an address with an id below 1 crashed, a `developer` message wasn't treated as instructions at Anthropic · 62 isn't done until I've tested with the real keys
Round 5 (tasks 53–59, 64–66) · model: 53, 54 and 56–59 sonnet-high, 55 opus-medium, 64 sonnet-medium, 65 and 66 sonnet-high · bugs, found by the reviews and the browser check, and fixed: Save could undo another admin's change, removing a developer could cancel a key made meanwhile, a new key could vanish from the screen when the page didn't load again, a total could be 0.0001 too low
Found in my QA, 23 Dec (tasks 33, 42, 54, and small versions of 83 and 91) · model: 33, 42 and 54 sonnet-medium, 83 and 91 opus-medium · bugs, found by the reviews and fixed: Northwind AI's failed requests weren't on the map, app names on Usage broke into single letters in a narrow window
Budgets, 23 Dec (task 52, a raised amount counts right away) · model: opus-high · bugs: none. The review ran 400 random sequences against its own model of the rules
Round 6 (tasks 114–116: folders, "providers") · model: all sonnet-medium, `/simplify` sonnet-high · bugs: none. All three are renames and moves: the same 843 backend, 24 Survey chat and 378 frontend tests pass before and after
Round 7 (tasks 117–129, 132) · model: 117–123 opus-high, 124 the orchestrator, 125–129 and 132 sonnet as listed in tasks · bugs, found by the building agents and the reviews, and fixed: a key secret without its last "=" crashed every request, two admins setting each other's password would have waited for each other for ever · the tables were compared with the old code on hundreds of random runs: the same
The real database, 25 Dec (task 124) · rehearsal on a copy first, then in place, in about a second. All 12 tables, the total cost, dates, links, keys, rules and indexes match the backup. One Northwind request went through. Not checked by the AI: logging in with my password
Round 8 (tasks 130, 131, 133–141) · model: all sonnet-high or as listed in tasks · bugs, found by the building agents and the reviews, and fixed: a search got 3 times slower after a few uses, what's searched for ended up in the gateway's log, one "Show key" would have kept a dummy app's whole pile of requests for good, after picking an app on the Live map the next search was typed onto the old name, labels lay over the cards in a narrow window, $29 of $100 showed as 28% · the tiles were counted again for 283 timeframes: the same
Round 9 (tasks 142–144) · model: 142 and 143 as listed in tasks, 144 sonnet-medium · bugs: none in how it works. Four in the look, found by the last check and fixed: words cut in two in the cancelled keys, the Requests list scrolling sideways at 1,105 wide, app names cut too short on Apps, a refusal's long reason running into the next column · every search under 0.15 seconds in the gateway, also with 100,000 requests and 100,000 audit entries
Dummy app names, 25 Dec (task 130) · model: sonnet-medium, the real database the orchestrator · bugs: none. The first try had 71 subjects, and sorted by name that still gave 14 "Audit …" in a row, so there are 250 now. Tried on a copy first, with the removal. In the real database only the dummies' names and request codes changed
Round 10 (tasks 67–76, 79, 81, 82, 85, 87, 108, 110, 113, and 96 early) · model: as listed in tasks · bugs, found by the reviews and fixed: a retry the budget couldn't pay ended the request although the backup had money, a finished reply counted as failed when the connection broke right after its end, a frozen database let apps wait for ever, a flood of made-up keys looked like a database that's down, an address could be made up with `X-Forwarded-For`, six tests that depended on the time of day
Round 11 (tasks 77, 78, 80, 88–94, 168, 169) · model: as listed in tasks · bugs, found by the reviews and fixed: a restart between sending and marking could send an alert email twice, the Live map kept a login alive for ever, a red dot faded before it could be seen, a model's budget looked like its own although it's the provider's
Round 12 (tasks 97–99, 101, 104, 109, 111, 112) · model: as listed in tasks · bugs, found by the reviews and fixed: a hang-up before the first word cost nothing even if the provider had told its tokens, hang-ups counted as the provider's failures on the Live map, the start of the gateway went through every budget (42 seconds with 3,000 on a busy computer)
Clean-up and 107 · model: sonnet-high and sonnet-medium · bugs: an undo typed while budgets were being saved got lost (from Phase 1), Survey chat's setup step in the README would have copied over a key
Last check of Phase 2 (task 172) · model: two opus-high, the real keys the orchestrator · bugs, all fixed: the "Are you sure?" box stayed open when its page was left, texts cut off in narrower windows, after a flood the app didn't always show as blocked · money exact after 10,242 requests with random failures and a killed gateway · real providers: 9 requests, $0.0006, first word after 0.6–1.1 seconds
The real database, 27 Dec (tasks 171, 170) · model: the orchestrator · bugs: none. Rehearsed on a fresh copy, then in place, in 5 seconds. Backup, dummies out (1,000 apps, 1,000 people, 12,029 requests), second backup, migrations 0019–0023. Both backups were read back and compared row by row. No row of my own changed, all counts and sums are the same, all 10 app keys unlock, one Northwind request went through. Not checked by the AI: logging in with my password
The dummies back in the real database, 29 Dec (undoes task 171) · model: the orchestrator · bugs: none. No code changed: `scripts/dummy_data.py` and "Load more" were still there. Backup `llm_gateway_phase1_before-dummies-back_20261229_0733.dump`, read back. Rehearsed on a copy, then `add` and `add-usage` on the real one: 1,000 apps, 1,000 people, 12,029 requests. A checksum of my own rows in every table is the same before and after. Every page opened on the copy as a dummy admin, "Load more" took 33 to 79 ms. Not checked: as a viewer, and the searches
The gateway box opens Usage, 29 Dec (task 183) · model: Opus · bugs: one, found by me: Tab skipped the box, because Safari's Tab key skips links. Fixed, but the AI couldn't check it in Safari. One older test counted every link's box on the map as an app's row, so it now names the rows. Tried in a browser on a test database with dummy data, by mouse and keyboard, in the dark theme as an admin
