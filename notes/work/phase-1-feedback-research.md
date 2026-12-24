# Research for the Phase 1 feedback: key search and UI

> 24 Dec 2026, by three AI subagents, for points B1 and D1 of [[notes/work/phase-1-feedback|phase-1-feedback]]. Nothing here is built.
> "Measured" = tested on my computer. The rest comes from the sources, or is the AI's opinion where it says so.

## B1. Finding keys

**Picked**
- **App requests:** a new column with a fingerprint (HMAC-SHA256) of the key and a unique index. One lookup, nothing decrypted. The encrypted key stays, so admins can still see it.
- **Admin's search:** stays "any part of a key", as decided on 19 Dec. It decrypts all keys, but only when an admin searches.

**Measured** (dummy keys, without the time to load them from the database)

| Work | Time |
|---|---|
| Decrypt and compare 1,000 keys | 2.2 ms |
| 2,000 keys | 4.5 ms |
| 10,000 keys | 22.5 ms |
| One fingerprint | about 0.001 ms |

So today's way isn't slow at 1,000 apps. The gain is that it stops growing with every key, cancelled ones too.

**Why a fingerprint with a secret (HMAC) and not a plain hash:** someone who can write to the database still can't add a key of their own. It uses a second secret made from the one in `.env`, so `.env` needs nothing new. A slow password hash isn't needed, because the keys are long and random.

**Not picked**
- Full key only: a partial key finds nothing.
- Full key or its start: the start of every key would be readable in the database.
- A text index over the keys: needs the keys readable.

**When building it**
- The migration decrypts each key once to fill the column. A key that can't be decrypted stays empty, and its ID is printed. If none can be decrypted, the secret is wrong and it stops.
- Every place that adds a key must fill the column too, also `backend/scripts/seed.py` and the tests. If one is missed, the key shows fine but is refused.
- Files: `key_lock.py`, `key_check.py` (`find_key`), `keys.py` (`add_key`), `models.py`, and a new migration.

**What others do:** Unkey is closest: a hash to find the key, and an encrypted copy to show it again. LiteLLM also looks keys up by hash. No product was found that searches by any part of a key.

## D1. UI: where the empty space is
Measured on the real screens at 1440x900 and 1920x1080, on a copy of the demo data. On a laptop, pages already fill 79% of the width. The space is lost inside the pages.

| Page | Problem | Fix |
|---|---|---|
| Live map | 124 px per app: the busy app is off screen, the top right is blank | Busy apps first, one-line cards, companies near the top |
| One request | The prompt is a narrow strip, with about 1,000 px blank beside it | Wide prompt left, reply and cost on the right |
| One app | Budgets only after scrolling, a third of each card blank | Details, key and developers left, budgets right |
| Requests, Apps, People | Two-line rows: 9 of 50 requests fit | One-line rows |
| One person | Half the width unused | Details left, recent changes right |
| All | The title shows twice, tables sit in a box in a box | One header line, one box |

**With 1,000 apps and people** (from the code, not tested): the Live map, Apps and People break, because they load everything at once, and Usage gets very long. Requests and Audit are fine.

**Advice for the other D points** (AI's recommendation from the sources, not decided)
- Long lists: "Load more", 50 at a time, as Requests and Audit already do. Search on the server, over all rows.
- Timeframe: one shared picker, kept in the page's address, so a reload keeps it.
- Live map: the 20 busiest, "+980 more", and a search result gets added to the map.
- Form errors: show when leaving a field, clear while typing, show all on Save.

**Directions**
- **Tighten v5: picked, as a trial.** Shown in [[notes/ui/ui-prototype-v6.html|ui-prototype-v6]]. Final once I've looked at it.
- Flat console, without cards: moves away from v5.
- List with a side panel: the most code to build and explain.

**Page width:** stays centred at 1280 px, also a trial with v6. Filling the window would push the numbers further from their names.

## Sources
- Keys: [Unkey](https://unkey.com/docs/security/recovering-keys), [LiteLLM's code](https://raw.githubusercontent.com/BerriAI/litellm/main/litellm/proxy/utils.py), [NIST 800-63B](https://pages.nist.gov/800-63-4/sp800-63b.html), [PostgreSQL pg_trgm](https://www.postgresql.org/docs/current/pgtrgm.html)
- Layout and lists: [Carbon tables](https://carbondesignsystem.com/components/data-table/style), [Cloudscape](https://cloudscape.design/patterns/resource-management/view/table-view/), [Elastic](https://eui.elastic.co/docs/patterns/tables/table-pagination/)
- Timeframe: [OpenRouter](https://openrouter.ai/docs/guides/features/activity), [Datadog](https://docs.datadoghq.com/dashboards/guide/custom_time_frames/)
- Big maps: [Grafana](https://grafana.com/docs/grafana/latest/visualizations/panels-visualizations/visualizations/node-graph/), [Datadog](https://docs.datadoghq.com/tracing/services/services_map/)
- Form errors: [Nielsen Norman Group](https://www.nngroup.com/articles/errors-forms-design-guidelines/), [A List Apart](https://alistapart.com/article/inline-validation-in-web-forms/)
