# Working With an AI Coder: My Blueprint (Hybrid)

**Project:** LLM Gateway (ZoomRx winter internship) · **Updated:** 20 Dec 2026

**The goal is learning.** The skills I'm building: **design**, **specifying** exactly what the AI builds, **checking** its work, and **debugging** (the main one). Above all: **know my project** and explain it without opening the chat. The AI writes the code.

**What's already done is all mine:** scope, requirements, user stories, schema, UI flows, HLD, LLD and tech stack. I had the AI ask me ~150–200 questions instead of giving me answers. I accepted a recommendation only when I understood it and agreed with it.

---

## The hybrid in one page

107 tasks. Full learning on every task ≈ 70–99 h; I have ≈ 42 h (21–27 Dec at 6 h/day). So every batch runs in one of two modes.

### 🧠 Learning mode: 12 batches, full loop

| Batch | Tasks | Why it's here |
|---|---|---|
| Locked keys + key check | 8–10 | Security: encryption, authentication |
| Check-and-reserve, settle, crash recovery | 18–20 | Money + concurrency: my ACID / locking part |
| Login, log out, roles | 29–31 | Auth and access control |
| Automatic failover | 67–70 | The defining feature of a gateway |
| Rate limits | 74–77 | Counting under load and concurrency |

I predict → approve the approach → send break-it ideas → read the code line by line → run tests → **hunt bugs myself** (10 min first look, up to 30 on a new kind) → accept/reject → commit → task note.

### 🤖 AI mode: everything else (~42 batches)

The AI builds and tests. I do the **check layer**:

- **Explain question** every batch: "why is it done this way? what breaks if I remove X?" (~2 min)
- **Read the test list** on anything touching money, keys or auth; add one break-it if missing (~2 min)
- **10-minute hunt** on every **backend** bug before handing it over
- **Guess first** before reading any AI fix
- **Click through** screens instead of reading their code
- **Daily 15-minute quiz** on that day's AI-mode work

### Always mine, in both modes
Design decisions and open questions · accept/reject with a reason · the logs.

### Models

I switch between Claude Code and Antigravity. Both follow the same rules (AGENTS.md) and the same table, copied from the apprentice skill. The AI can't change its own model: it names the right setting at the start of each mode or batch, and I switch.

| Job | Claude | Gemini |
|---|---|---|
| `plan`, `replan`, design reviews | Fable, high | Carbon, high (or Neon, xhigh) |
| 🧠 Learning batch build, bug handover explanations | Opus, high | Neon, high |
| 🤖 AI-mode backend batch | Opus, medium | Neon, medium |
| `ai-screen`, setup fixes | Opus, medium | Neon, medium (Helium for small fixes) |
| `quiz`, `trace`, explain questions | Opus, medium | Neon, medium |

- Neon starts on high, so I set it to medium myself for AI-mode batches.
- xhigh costs about 70% more for about 1 point better: design only.
- Every task-notes line and bug entry records the model (`model: neon-medium`), so `finish` can compare them.
- The skill's table is the source. If it changes, update this one.

### Time and dates

| | My hours (estimate) |
|---|---|
| 12 learning batches | ~12 h |
| AI-mode batches + explain questions | ~8 h |
| 10-min hunts on AI-mode backend bugs | ~2–3 h |
| One-off costs (setup, rules page, request trace, final pass) | ~5 h |
| Rest of Phase 2, AI mode | ~3 h |
| **Total** | **~30–31 h** vs ~42 h available |

- **21–23 Dec:** core backend. **Wed 23 night = checkpoint** against the estimate.
- **24–26 Dec:** auth, admin, apps + keys, screens, failover, rate limits.
- **27 Dec:** demo apps, README, full run-through. **Complete product** = Phase 1 + ~83% of Phase 2 (all but the live map).
- **28 Dec:** buffer, then the live map if there's time.
- **29 Dec:** mentor session. No building.

**AI-only by choice** (no prediction, no careful read): 37, 38, 41, 45, 49, 63, plus 23, 24, 55 with a 2-minute test-name check (55 must have a "viewer is refused" test). I still decide **Q3** (how "a month passes" is faked in tests) before task 23.

---

## Why this process

### How it compares with top engineers

| Part of my process | Do the pros do it? |
|---|---|
| Own every line I accept: never commit code I can't explain | Yes. Simon Willison (Django co-creator), Addy Osmani (Google) |
| Small tasks, one commit each | Yes. Addy Osmani |
| Plan first, then let the AI build | Yes. Boris Cherny (built Claude Code at Anthropic) |
| Do useful work while it builds | Yes. Mitchell Hashimoto (built Terraform, Ghostty) |
| Predict before learning batches | **Learning drill.** Builds judgment fast |
| Hunt bugs myself first | **Learning drill.** Debugging is my main skill |
| "Ask before edits" on | Pros relax this once senior; I'm not there yet |

### How it compares with how engineers understand code (research)

| Finding | My hybrid |
|---|---|
| Engineers set ownership boundaries **"to minimize how much they must understand"** (LaToza et al., ICSE 2006) | Deep on 12 batches, working knowledge elsewhere |
| Deep knowledge sits in a few areas and people (open-source "heroes" study) | My deep areas are the core backend |
| **67–86% of developers** understand a module only by **reviewing** it (Qt/OpenStack, ICSE 2016) | AI-mode parts: test lists, explain questions, quiz |
| ~58% of engineering time is understanding code; **seniors do it more efficiently** (Xia et al., TSE 2017) | Request trace + deep batches train exactly this |
| AI use cut skill formation by 17%, worst in debugging, **except for people who asked the AI to explain** (Anthropic, Jan 2026) | Explain question every AI-mode batch; my own hunts |

**Where I differ:** a real team has people who wrote and reviewed the parts you don't know. Here the AI wrote them and I'm the only reviewer, so the check layer and quiz carry more weight. Engineers get months on a codebase; I get 7 days plus the deep phase after the internship.

### What I give up, honestly

| Goal | What hybrid keeps | What it loses | Worth losing? |
|---|---|---|---|
| Design | 100%, already done | Nothing | |
| Specifying | Full on 12 batches; tasks.md specs I approved | Per-task practice on ~42 batches | 🟢 Mostly repeats |
| Checking | Line-by-line on 12; test lists elsewhere | Line-by-line on ~42 batches | 🟡 Mostly repeats |
| Debugging | Full hunts on 12, 10-min hunts on all backend bugs | Long hunts on AI-mode bugs | 🟢 Kept most of it |
| Know my project | Whole system ✅, core deep ✅, rest via quiz | Code-level depth in AI-mode parts | 🟡 Deep phase after the internship |

---

## 1. The map: where am I, what do I do?

Find the row that matches **what just happened**. Do that stage. When "done" is true, go to "next".

| I'm here when… | I do | Done when… | Next | § |
|---|---|---|---|---|
| **Nothing built yet** | Setup: database, drivers, credits, keys | It all runs | Plan review | 2 |
| **AI handed me the plan** | 6 checks + confirm modes | Plan approved | Batch 1 | 3 |
| **Learning batch starts** | Predict, approve approach, break-it ideas | AI building | Prep next batch | 4 |
| **AI-mode batch starts** | Glance at the tasks | AI building | Its summary | 5 |
| **AI says it's done** | Learning: read + test list + run. AI: check + explain question | Results noted | Pass → wrap up. Fail → debug | 4, 5 |
| **Something's wrong** | Sort the bug, hunt, guess first | All tests pass | Back to batch | 7 |
| **Batch passes** | Accept/reject, commit, log | Committed | Next batch | 9 |
| **End of the day** | `/apprentice quiz` | Gaps noted | Tomorrow | 10 |
| **Plan missed something** | Stop, fix plan, log why | Plan updated | Same batch | 8 |
| **All batches done** | Full test run, counts, quiz | I can explain any core file | mentor report | 10 |

---

## 2. Before batch 1

> **Start when:** nothing is built yet. **Done when:** setup works and I've traced one request. **Next:** batch 1.

- **Setup (tonight):** PostgreSQL, drivers, API credits. **Keys go in `.env` myself, never pasted into the chat.**
- **No separate framework tutorial.** I learn the request flow and database setup from **my own code** in batches 1–2, with the AI explaining.
- **Request trace (~20 min, after the first end-to-end batch):** `/apprentice trace`. One request from curl to the database row and back; I explain each hop. Every later bug hunt is "follow the data", so this is the base.

---

## 3. The plan

> **Start when:** my design is ready. **Done when:** tasks, batches and modes are approved, and the 1-page rules are read. **Next:** batch 1.

1. The AI writes tasks.md **purely from my design files**: latest decisions win, no interview, real gaps only as "Open questions".
2. Clashes and recommendations come in a separate section. I accept or reject each with a reason.
3. Implementation plan = **1 page of shared rules** (folder layout, error format, how tests run, naming, short test timeouts, empty/loading/error states built with each page), not a per-task document.
4. Every batch is marked **learning**, **ai** or **ai-screen**. I confirm or change each.

### The 6 checks

| # | Check | Example of what goes wrong |
|---|---|---|
| 1 | **Does it match MY design?** | It adds Redis; my HLD never had it → ask why, decide, log it |
| 2 | **Anything outside the scope?** | It includes streaming, which I cut → delete |
| 3 | **Every task has a "Done when"?** | "Implement retries", done when? → add one. These become tests |
| 4 | **Each task small enough?** | "Build auth" = 4 tasks → split |
| 5 | **Sensible order?** | Fake provider needed before retries → move it early |
| 6 | **Do I understand every task?** | "Idempotency keys"? → 3-line explanation first |

---

## 4. 🧠 Learning loop (12 batches)

> **Start when:** I begin a learning batch. **Done when:** committed and the batch note is written. **Next:** the next batch.

### Before
1. **Predict (2 min):** 2–3 lines on what it should *do*: "over budget → blocked, spent unchanged". Can't write it → the task is unclear, ask now.
2. **Approach:** the AI lists files + 3–4 lines on how. I check it against my HLD, then approve.
3. **"Implement batch N."**

### While it builds
4. Send my **break-it and edge ideas**; the AI turns them into tests. (How: section 6.)
5. Spare time: write the **next batch's prediction**.

### After
6. **Summary:** what changed, slips it fixed, anything flagged, and the **test list** marking which of my ideas each test covers.
7. **Read the diff carefully** where money, keys, data or concurrency live; skim the rest.
8. **Check the test list:** all my ideas there? nothing asserting what my design doesn't say?
9. **Run the full test command** and try to break it.
10. **Bug?** Section 7, learning rules.
11. **Can I explain what changed?** If not: "why did you do X?" before accepting.
12. **Accept or reject** (reason for each rejection) → **commit** → batch note.

---

## 5. 🤖 AI-mode loop (~42 batches)

> **Start when:** I begin an AI-mode batch. **Done when:** committed and the one-line log is written. **Next:** the next batch.

1. **Glance** at the tasks and "Done when" lines. Optional one-line prediction.
2. **The AI builds and runs the tests.** If behaviour is wrong, it **stops and hands it to me** (trigger, expected, got) instead of quietly fixing it.
3. **My check:**
   - **Touches money, keys or auth:** read the test list (2 min), add one break-it if missing.
   - **Other backend:** test results in one line.
   - **Screens:** click through the "Done when" lines, as each role.
4. **Explain question (2 min):** "why is it done this way?" / "what breaks if I remove X?" Never skip this. It's what keeps AI mode from becoming vibe coding.
5. **Bug?** Section 7, AI-mode rules.
6. **Commit** + one-line log.

---

## 6. Testing

> **Two moments:** ideas while the AI builds, results after. **Next:** all pass → wrap up. Any fail → section 7.

Testing tells me **whether** something is wrong; debugging finds **why and where**.

### Who does what

| | Learning batches | AI-mode batches |
|---|---|---|
| Test **ideas** | **Mine:** break-it + edge cases | The AI's, from the "Done when" lines |
| Test **code** | The AI's | The AI's |
| **Checking** the test list | **Mine** | **Mine** if money/keys/auth |
| **Running** | **Me:** one command | The AI runs; I see results |
| **Judging** results | **Me** | **Me** |

A green run only proves what the tests check. That's why I read the test list: the AI that wrote the code shouldn't be the only one deciding what "working" means.

### The 4 kinds (for my ideas)

| Kind | Question | Gateway example |
|---|---|---|
| **Normal** | Does the happy path work? | Valid key, cheap request → answer, cost logged |
| **Failure** | Does it fail the way I designed? | Wrong key → rejected, nothing spent |
| **Edge** | What about the boundary? | Request costs *exactly* what's left |
| **Break it** | What would a bad day do? | Two requests at once, provider times out, huge input |

### My "break it" list
- **Two at once:** money and counters must stay correct (my ACID spot).
- **Provider fails:** error, hang or garbage → retries and backup must kick in.
- **Bad input / bad key / one over a limit / restart the server.**

### How tests run
- **One command runs every test**, task tests and bug triggers. Re-run all of it after every batch, so anything that used to work and breaks gets caught.
- **Short timeouts in test settings** (1 s, 6 s); the real 10 s / 60 s values get one run at the end.
- **Check the right place:** the response, the database (did `spent` change?), the request log.

---

## 7. Debugging: hunting bugs

> **Start when:** behaviour is wrong, something crashes or acts weird. **Done when:** the trigger and the full test command pass. **Next:** back to the batch.

### First: what kind of bug?

| Bug | My time | Then |
|---|---|---|
| **Learning batch, backend** | 10 min first look with a written guess. **New kind** of bug → up to 30 min. **Kind I've seen** (in bug notes) → hand over after 10 | AI explains the cause; I compare with my guess |
| **AI-mode batch, backend** | **10-minute hunt** | Not found → AI explains; I compare with my guess |
| **Screen-only** | None | AI fixes; one-line log |
| **Setup / environment** | None | AI fixes; I read the one-line cause |

**Always:** my one-line guess is written **before** the AI reveals any cause.

### The 5 steps
1. **Make it happen again.** A trigger: the exact command or steps that fail every time. A failed test is a trigger. Without one, I can't prove a fix worked.
2. **Narrow it down.**
   - **Crashed:** bottom of the error first, then the first stack line in **my** files.
   - **Wrong result:** follow the request stop by stop (route → key check → budget → provider → log), printing the key value. The bug is just before the first wrong stop.
   - **Only sometimes:** suspect timing (two things at once) or leftover state.
   - **Use my trace feature:** it shows where a request went off.
3. **Read a small slice.** That one function, line by line: what did I expect, what does it do? Unknown framework thing → ask the AI to **explain**, not fix.
4. **Guess, then prove.** One guess, one change; undo it if wrong.
5. **Fix and confirm.** Trigger passes, full test command passes, trigger saved under "Bug triggers".

### Log every bug
```
Bug:       both racing requests passed the budget check
Batch:     9 · learning
Trigger:   two $0.05 requests at once, $0.92 spent
My guess:  both read the balance before either saved
Cause:     check and update weren't one step
Fix:       row lock in a transaction
Found by:  me, 20 min
Kind:      race condition
Lesson:    anything with money is checked + updated in one locked step
```

---

## 8. When the plan is wrong mid-way

> **Start when:** I notice the plan missed something. **Done when:** plan updated, reason logged. **Next:** the batch I was on.

1. **Stop.** Don't patch around it.
2. Update the plan (what changed, why, any mode changes), then continue.
3. Log: "Missed X in planning because Y." Great material for the mentor report.

---

## 9. Notes and logs

> **When:** one line after every commit. A full block only when something happened.

**One line per batch:**
```
Batch 14 (tasks 23–24) · ai · read: test-list · bugs: none
```

**Full block** only for a wrong prediction, a rejection, a bug or a quiz gap:
```
## Batch 9: check and reserve
Predicted:          two at once → only one passes
Happened:           both passed the race test, spent went to $1.02
I was wrong about:  checking first isn't enough; check + update must be one locked step
Rejected:           the cache (stale money numbers)
Can I explain it?:  yes: row lock in a transaction, where and why
```

### What goes in the report (transparency)
- Batches by mode, and how each was read (full / test list / click-through)
- Every bug: who found it, how long, whether my guess was right
- Every rejection and every unasked AI addition I caught
- Decisions from AI options, marked "Options: AI. Pick: me"
- This blueprint itself

### The line: allowed vs cheating

**One-question test:** *If my mentor pointed at this and asked "why is it like this, and how do you know it works?", could I answer without opening the chat?* If I'd need to, it's mine to do. If "the AI built it, and here's how I checked" is a complete and honest answer, it's the AI's.

**❌ Would be cheating:**
- Accepting a learning batch I didn't read, or couldn't explain
- Reading the AI's bug cause before writing my guess
- The AI writing my predictions, "I was wrong about" lines, decision reasons or quiz answers
- Changing a test or a "Done when" so a failing batch passes
- Keeping an unasked AI addition without reviewing it
- A report that hides what the AI did

**Not vibe coding:** vibe coding means building with AI *without reviewing what it writes* (Simon Willison). Here everything is reviewed at some depth, and every decision is mine.

---

## 10. Daily quiz and finish

### Daily quiz (`/apprentice quiz`, 15 min, end of each day)
The AI asks 5–8 questions about today's AI-mode work: what it does, why it's built that way, what happens on failure, how it's tested. **I answer first**, it corrects. Gaps go in task notes. This stops any AI-mode part from becoming a blind spot.

### Finish (`/apprentice finish`)
- Full test run: all task tests + bug triggers.
- Counts for the report: batches by mode, bugs by who found them, guess-right rate, rejections, unasked additions caught.
- Read all my "I was wrong about" lines and quiz gaps to find patterns.
- **Finish line:** I can explain any core file without opening the chat.

### After the internship: the deep phase
Keep building, and redo AI-mode parts in learning mode one by one: timeouts, usage numbers, alerts. Same project; the shallow parts become deep.

---

## 11. Worked example: batch 9, check and reserve (learning)

- **Predict:** $0.98 spent of $1.00, $0.05 request → blocked. Two $0.05 requests at once with $0.92 spent → only one passes.
- **Approach:** it never said when `spent` goes up → asked → "after the response". Approved.
- **While it builds:** sent break-it ideas. Found a **spec gap**: a request costing exactly what's left: allowed or blocked? Decided "allowed", logged it.
- **Summary:** "also added an in-memory budget cache". Never asked for it 🚩
- **Tests:** normal ✅ over budget ✅ exact ✅ race ❌: both passed, spent = $1.02.
- **Hunt:** guess written; prints showed both requests read $0.92 before either updated. Check and update weren't one step. Asked the AI how to make them atomic → row lock in a transaction. Read the fix, re-ran the race test ✅.
- **Cache:** rejected: a cache means stale numbers, and that's exactly what just broke.
- **Commit:** `budget check with row lock, no cache`.

**One batch produced:** a spec gap, a rejected AI idea with a reason, a real bug I found myself, and my ACID requirement done.

---

## `/apprentice` commands

| Command | When |
|---|---|
| `/apprentice setup` | Once: find/create the notes files, check the test runner |
| `/apprentice plan` | Tasks, batches and modes from my design files |
| `/apprentice task N` | Run batch N in its mode (learning or AI) |
| `/apprentice bug` | Something's wrong: sorts the bug type, coaches my hunt |
| `/apprentice quiz` | End of each day, 15 min |
| `/apprentice trace` | Once, after the first end-to-end batch |
| `/apprentice replan` | The plan missed something |
| `/apprentice finish` | All batches done |

---

## Never skip

- **Learning batches:** prediction, break-it ideas, careful read, my own hunt.
- **AI-mode batches:** explain question, test-list check on risky ones, 10-minute hunt on backend bugs.
- **Always:** guess before any bug's cause is revealed. Daily quiz.

**Finish line (27 Dec product, 29 Dec mentor):** I can explain any core file without opening the chat.
