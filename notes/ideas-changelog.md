# Ideas changelog

> Which way the project is heading, and when that changed. Newest first.
> Only changes of direction go here: scope, approach, tools, plans. Single design decisions stay in [[notes/02-decisions-log|02-decisions-log]].
> A separate changelog for the code starts when we begin building.

Each entry: what changed, from what to what, and why (if known).

## 19 Dec 2026
- **UI flows drawn per role, on a whiteboard.** Plain boxes and arrows on one Claude whiteboard page, a block per role stacked top to bottom: New person, Admin, Viewer. Each role gets its own flow, because their flows are different. (First tried as 3 board pages, then changed to stacked blocks.) Every screen comes from my stories and my layout picks.
- **Pages grew from 5 to 7.** People and Audit split into two pages, and a new Companies page holds the outage switch and the fake provider's mode.

## 18 Dec 2026
- **Schema: my answers are the design, AI writes them up.** I answer questions on how the gateway behaves; AI turns only my answers into tables and attributes in [[notes/07-schema|07-schema]], and lists what my answers left open.
- **Schema: back to me designing it.** The AI draft and its whiteboard were scrapped. An AI draft takes away the rule that I do the design myself.
- **Schema: AI drafts, I review.** Instead of designing the tables from scratch, AI writes a rough first version and I cut, add and change it.
- **DBMS topics list set: 8 topics, all in the project.** DBMS types, keys, functional dependencies, anomalies, ER to tables, normalization (1NF up to 3NF, BCNF maybe not), indexing, transactions and ACID. They are used to prevent problems (e.g. avoid anomalies), not to cause them for show.
- **Implementation waits for the mentor's OK.** The whole low-level design goes to the mentor first. Coding starts only after they approve it.
- **Code review added at the end.** One review pass by me first, then the mentor reviews the code and asks me to remove anything unnecessary or slow.
- **User stories drafted by AI, waiting for my review.** The final version comes only after I review it.
- **Low-level design added before coding.** Next comes user stories with acceptance criteria, exact table columns and keys (using the DBMS topics from the internship fundamentals), and simple box-drawing UI flows.
- **Updates to the mentor should follow one format.** Which format is still open.
- **One to-do list for the project.** Open items moved from the notes README into [[notes/todo|todo]].
- **One gateway key per app, not several.** Changed from the 17 Dec plan to keep it simpler, since a leaked key is cancelled first anyway.
- **HLD questions done, moving to after-HLD steps.** Next: check the tables, ask AI about the HLD, choose the stack.

## 17 Dec 2026
- **HLD drawing moved to a Claude whiteboard.** It started on an Obsidian canvas, then Excalidraw. Now I give instructions and Claude draws.
- **Scope grew from 18 to 20 features.** Added a cap on simultaneous requests and budget alerts, because budget alerts matter.
- **Scope cut from 20 to 18 features + a demo app.** Streaming and forgot password went for now, to leave some slack.
- **General product, one copy per company.** Not one shared website for many companies, which would take longer.
- **Scope became one set of 20 features in 2 phases.** It was 15 + 9 in two rounds before. All of the mentor's suggestions are in.
- **One version, not two.** The two-version rule was dropped. I do my own HLD first, then ask AI and decide what to take.
- **Picked 24 features from a menu of 38**, then split them into rounds of 15 and 9.
- **Project chosen: an LLM gateway.** Over Front Door and Fast Numbers (Search Desk parked).
