# Demo checklist (24 Dec 2026)

> Say **"do the demo checklist"** or **"it's demo time"** just before the demo, in any session. The AI does part 2 and gives me the links. Parts 1 and 3 are mine.
> Everything runs on the database that already has the demo people and apps (`llm_gateway_phase1`), with demo prices.
> **Until the Phase 1 feedback PR is merged, the gateway and the dashboard run from `~/projects/llm-gateway-worktrees/phase-1-review`,** because the database has had the new table format since 25 Dec (task 124), and `main`'s code can't read it. After the merge, change that folder back to `/Users/sanjeev/projects/llm-gateway` everywhere below. The keys still come from the `.env` in the main folder. Survey chat stays there too: it didn't change.

> **The 1,000 dummy apps and people are in this database since 25 Dec (task 144).** On the Live map and in Usage they're most of what you see. To show only my own apps, take them out first, with the gateway stopped (about 2 seconds, and my own rows stay as they are):
>
> ```bash
> cd /Users/sanjeev/projects/llm-gateway-worktrees/phase-1-review/backend && SETTINGS_FILE=/Users/sanjeev/projects/llm-gateway/notes/review/settings-demo.yaml uv run python -m scripts.dummy_data remove
> ```
>
> The AI does this only when I say so. `add` instead of `remove` brings new ones: that needs `DUMMY_PASSWORD` from the main folder's `.env`, loaded as in part 2, step 3.

| Open | Address |
|---|---|
| Dashboard | http://localhost:5173 |
| Survey chat on Northwind (fake) | http://127.0.0.1:8101 |
| Survey chat on OpenAI | http://127.0.0.1:8102 |
| Survey chat on Anthropic | http://127.0.0.1:8103 |

To switch provider in the middle of the demo, go to another tab. All three use the same app and key.

## 1. Set up once: done (24 Dec)

- [x] Survey Chat's budgets are $3 for each provider. A request first reserves $0.10 or more on demo prices, so don't go much lower
- [x] Its key is saved in `demo/survey_chat/.env`, which isn't committed. The AI doesn't ask for it again, unless the pages say "invalid key" or "key cancelled" (after I cancel it or remove one of the app's developers)

## 2. The AI, just before the demo

Rules: never print a key. Run each server in the background and leave it running until I say the demo is over. If a step fails, say which one and stop.

1. **PostgreSQL is running:** `pg_isready`
2. **Stop the old copies.** Look at what listens on 5173, 5210, 8000, 8060, 8101, 8102 and 8103. Stop it only if its folder is in `llm-gateway` or `llm-gateway-worktrees`. Anything else: ask me.
3. **Make the demo settings and start the gateway:**

   ```bash
   cd /Users/sanjeev/projects/llm-gateway-worktrees/phase-1-review
   sed 's|/llm_gateway$|/llm_gateway_phase1|; s|price_list: real|price_list: demo|' settings.yaml > /Users/sanjeev/projects/llm-gateway/notes/review/settings-demo.yaml
   cd backend
   set -a; source /Users/sanjeev/projects/llm-gateway/.env; set +a   # this folder's own .env has no real keys
   export SETTINGS_FILE=/Users/sanjeev/projects/llm-gateway/notes/review/settings-demo.yaml
   uv run alembic upgrade head
   uv run python -m app.main
   ```

4. **Start the dashboard:**

   ```bash
   cd /Users/sanjeev/projects/llm-gateway-worktrees/phase-1-review/frontend
   npm run dev -- --strictPort
   ```

5. **Survey chat's key** is already in `demo/survey_chat/.env`. Check that it isn't empty, without printing it.
6. **Start Survey chat three times,** one per provider:

   ```bash
   cd /Users/sanjeev/projects/llm-gateway/demo/survey_chat
   MODEL=northwind-1 uv run python server.py
   MODEL=gpt-6-luna uv run python -c "import server; server.PORT = 8102; server.main()"
   MODEL=claude-haiku-5-5 uv run python -c "import server; server.PORT = 8103; server.main()"
   ```

7. **Fill the Live map,** which only counts the last hour. It sends free requests to Northwind for the other demo apps, and takes about a minute. Some are refused on purpose (over budget, a cancelled key, a made-up key). **The map is empty again an hour later.** Always run this for the demo, even if it was done earlier that day, and again if the demo starts more than about 45 minutes after it.

   ```bash
   cd /Users/sanjeev/projects/llm-gateway-worktrees/phase-1-review/backend
   (set -a; source /Users/sanjeev/projects/llm-gateway/.env; set +a; SETTINGS_FILE=/Users/sanjeev/projects/llm-gateway/notes/review/settings-demo.yaml PYTHONPATH=. uv run python /Users/sanjeev/projects/llm-gateway/notes/review/demo_data.py traffic)
   ```

8. **Check it all.** Send one answer through each Survey chat. The OpenAI and Anthropic ones cost a tiny bit of real money. All three must give a question:

   ```bash
   for port in 8101 8102 8103; do
     curl -s http://127.0.0.1:$port/next-question -H 'Content-Type: application/json' \
       -d '{"turns":[{"question":"Which condition do you treat most often?","answer":"Asthma"}]}'; echo
   done
   ```

   "no budget" or "over budget" means Survey Chat's budgets are used up: ask me to raise them on its page.
9. **Check that no provider is marked down:** `psql -d llm_gateway_phase1 -c "select name, is_down from ai_providers"`. If one is, tell me, so that I mark it up on the Providers page.
10. **Show me the links.** End with the table of four addresses from the top of this file, as links I can click, with whether each one works and what it answered. Under it, show the commands from part 5.

## 3. Me, during the demo

| # | I do | They see |
|---|---|---|
| 1 | Answer in the **Northwind** tab | It repeats my answer. I say it's a fake provider, for testing |
| 2 | Open **Requests**, then that request | Prompt, reply, tokens and cost |
| 3 | Open Survey Chat's page | The Northwind budget went down |
| 4 | Providers: Northwind to **Slow**, answer again, and reload Survey Chat's page while it waits | Money is reserved, then settled |
| 5 | Northwind to **Error**, answer again | "AI is unavailable". The request is failed, and nothing is charged |
| 6 | Northwind to **Normal**, press **Try again** | It works again |
| 7 | Answer in the **OpenAI** tab | A real survey question |
| 8 | Providers: mark **OpenAI down**, answer in the same OpenAI tab. I say the outage is simulated | Anthropic answers by itself. "backup" on the request |
| 9 | Mark OpenAI **up** | Back to normal |
| 10 | Requests: open a refused one from Slide drafter | "over budget": a small budget stops an app |
| 11 | Live map, Usage, then Audit | The timeframe I pick (it opens on the last hour), the costs by app, and every change I just made |

- **Too many requests**, **Out of money** and **Written wrong** look like Error, with another reason. One is enough.
- **Don't use Never starts or Stops halfway.** The gateway has no timeout yet (Phase 2), so Survey chat waits 75 seconds.
- A survey ends after 5 answers. Press **Start again**.
- Reload the Live map and Usage to see new requests. They don't move by themselves yet.

## 4. After the demo

Say **"stop the demo"**. The AI stops only the servers it started in part 2.

## 5. Commands, if I want to run something myself

Each one needs its own terminal tab, which stays open. **Ctrl + C** in that tab stops it. If the AI started it, ask the AI to stop it first, or the port is taken.

**Gateway** (port 8000). Step 3 of part 2 makes its settings file.

```bash
cd /Users/sanjeev/projects/llm-gateway-worktrees/phase-1-review/backend && set -a && source /Users/sanjeev/projects/llm-gateway/.env && set +a && SETTINGS_FILE=/Users/sanjeev/projects/llm-gateway/notes/review/settings-demo.yaml uv run python -m app.main
```

**Dashboard** (http://localhost:5173). It needs the gateway.

```bash
cd /Users/sanjeev/projects/llm-gateway-worktrees/phase-1-review/frontend && npm run dev -- --strictPort
```

`--strictPort`: use exactly this port, or stop with an error. Without it, Vite quietly takes the next free port, and I could be looking at an old copy.

**Survey chat with another model** (http://127.0.0.1:8101). Stop it, start it with the model I want, and reload the page. Only Survey chat restarts, not the gateway or the dashboard.

```bash
cd /Users/sanjeev/projects/llm-gateway/demo/survey_chat && MODEL=claude-haiku-5-5 uv run python server.py
```

- Models: `gpt-6-luna` (OpenAI), `claude-haiku-5-5` (Anthropic), `northwind-1` (fake). The first two cost a tiny bit of real money.
- Without `MODEL=...` it uses the one in `demo/survey_chat/.env`.
- **From Phase 2 on** (once it's merged) one Survey chat is enough: the model is picked on its page, from `MODELS` in its `.env`. `MODEL=...` no longer counts when `MODELS` is there. It opens on "Gateway's default", which is `gpt-6-luna` and costs real money.
- To check: answer one question, then open Requests. The newest one shows which provider answered.
