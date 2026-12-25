# Real companies: OpenAI and Anthropic (tasks 25–27)

> **Phase 1.** Written 22 Dec 2026 by AI from my notes. Requirements, stories and "Done when" lines are copied word for word.
> If this file and the [decisions log](../../log/02-decisions-log.md) disagree, the log wins.
> **Status:** built, on the branch `phase-1`, and tried with both real keys (23 Dec): real replies in one format, the token counts match what each company reported, and no key was found anywhere.
> All questions for these tasks are answered (22 Dec). The picks are in section 9.
>
> **Changed 24 Dec, built 25 Dec** ([file 11](11-phase-1-feedback-tasks-114-144.md)). This file describes the app as it was before. Where it differs, these points win:
> - "Company" becomes "provider" everywhere (115, 116), and tables and columns get new names, listed in [07-schema-table-format](../07-schema-table-format.md) (118–123)
> - The backend files move into folders by type (114)

## 1. Goal

Requests are answered by the real OpenAI and the real Anthropic. The app sends the same request to both and gets the same kind of reply. The real keys stay on the server and never leak.

## 2. Scope

| In | Not in, and where it is |
|---|---|
| Calling OpenAI and Anthropic with real keys | Retry, backup and giving up on a silent company (tasks 67–73, Phase 2) |
| Turning the request into Anthropic's format, and its reply back | Switching while a company is marked down (task 62) |
| Making sure the real keys never show up anywhere | Pictures, tools and other extras in a request |
| | Streaming to the app (cut for now) |

## 3. Requirements and user stories

### Requirements

| # | Feature | It must | Test |
|---|---|---|---|
| 2 | OpenAI and Anthropic | Accept the same request format whichever company answers | Change only the model name, and the app's code still works |
| 3 | Provider keys hidden | Keep the real keys on the server and never return, show or log them in full | Search replies, logs and browser traffic: no real key |
| 12 | Early timeout (my idea) | Ask the provider for the reply in pieces, collect them, and send the app one full reply. Switch to the backup if no words arrive within 10 seconds, if they stop for 10 seconds, or if it's still writing after 60 seconds | Fake provider never starts: backup within about 10 seconds. It stops halfway: backup takes over and the app gets one complete reply, not a mix |

*Requirement 12 is Phase 2. Only "ask for the reply in pieces, collect them, and send the app one full reply" is built here.*

How well it should work:

- **Safe:** passwords and keys are never stored or shown in plain form where they don't need to be
- **General:** a second company runs on the same code by changing only the settings file

### User stories

#### US-02 OpenAI and Anthropic support

**As an** app developer, **I want** to send the same request format whichever company answers, **so that** switching company doesn't mean rewriting my app.

- **Given** a request that works with an OpenAI model, **when** I change only the model name to an Anthropic model, **then** I get a reply in the same format.
- **Given** any request, **when** the gateway receives it, **then** the model name decides the company: an OpenAI model goes to OpenAI, an Anthropic model to Anthropic, `northwind-1` to the fake provider. The model is always required (US-01). *(Changed 20 Dec: was "a request that doesn't name a company goes to OpenAI".)*
- **Given** a request that asks for Anthropic, **when** that app has Anthropic budget left, **then** Anthropic answers.
- **Given** a request that doesn't ask for a long reply, **when** the gateway sends it on, **then** it asks the company for a short reply.

#### US-03 Real provider keys hidden on the server

**As an** admin, **I want** the real OpenAI and Anthropic keys to stay on the server, **so that** a leak from an app or the dashboard can't spend our company credit.

- **Given** the real keys are in `.env`, **when** I search the gateway's replies, request log, server logs and browser traffic, **then** no real key appears in full.
- **Given** any person, admin or viewer, **when** they open any dashboard page, **then** they can't see a real key.

*The dashboard line is checked again when the pages exist (tasks 53–66). No page asks the backend for a real key.*

- **US-01** **Given** an app that used to call OpenAI, **when** its developer changes only the address and the key to the gateway's, **then** the app works without other code changes.

## 4. How it works

```mermaid
flowchart LR
    A[App] -->|one format| G[Gateway]
    G -->|gpt-6-luna| O[OpenAI adapter] -->|OpenAI key from .env| OA[OpenAI]
    G -->|claude-haiku-5-5| C[Anthropic adapter] -->|Anthropic key from .env| AN[Anthropic]
    G -->|northwind-1| N[Northwind adapter, fake]
```

Each company sits behind the same shape: messages and a reply limit go in, pieces of text and token counts come out. Everything around it (key check, budget, log, cost) is already built and doesn't change.

1. The checks pass and the money is reserved, as for Northwind.
2. The model name picks the company.
3. The gateway adds the real key from `.env` and asks for the reply in pieces.
4. It collects the pieces and reads the token counts the company reports at the end.
5. It settles the cost with those counts and sends the app one full reply.

### What the gateway changes for each company

| | OpenAI | Anthropic |
|---|---|---|
| Messages | Sent as they are | System messages move to their own field. User and assistant messages stay in order |
| Reply limit | Sent under OpenAI's name for it | Always needed by Anthropic, so it's always sent |
| Token counts | Asked for, because they aren't sent by default with pieces | Come with the pieces |
| Reply | Already the right format | Turned into OpenAI's format |

### Hidden thinking

Both models "think" by default, and thinking is paid for as output tokens.

- [`gpt-6-luna`](https://developers.openai.com/api/docs/models/gpt-6-luna) thinks at medium effort unless told `none`.
- [Claude Haiku 5.5](https://platform.claude.com/docs/en/models/haiku-5-5/overview) has thinking on by default, also at medium effort.

It counts towards the reply limit. With a short limit of 500 tokens, thinking could use it all and leave an empty reply. So the gateway turns thinking off, or as low as the model allows.

### Other settings an app sends

An app can send extras like `temperature`. They're ignored, and the app isn't told. Anthropic says to leave out `temperature`, `top_p` and `top_k` for Haiku 5.5, so passing them on could break requests.

## 5. Data

No new tables or columns. On `parts`, for a real company:

| Column | Comes from |
|---|---|
| `model` | The model in the settings file |
| `tokens_in`, `tokens_out` | What the company reported. Thinking tokens are part of `tokens_out` |
| `input_price`, `output_price` | The settings file, at that time |
| `real_cost` | tokens × prices |

`.env`:

| Name | What |
|---|---|
| `OPENAI_API_KEY` | The real OpenAI key |
| `ANTHROPIC_API_KEY` | The real Anthropic key |

## 6. API

`POST /v1/chat/completions` doesn't change. Only the model name does:

```json
{ "model": "claude-haiku-5-5", "messages": [{ "role": "user", "content": "Hi" }] }
```

The reply has the same shape whichever company answered. `model` says which model it was.

| Error | Code | When |
|---|---|---|
| provider failed | 502 | The company gave any error. The company's own words go on the part, not to the app |
| 501 "not implemented yet" | | Gone after these tasks |

Sorting a company's errors into kinds comes in task 67.

## 7. UI

Doesn't apply. No screens in these tasks.

## 8. Failures and edge cases

| What happens | Result |
|---|---|
| A real key is missing in `.env` | The gateway still starts and says which key is missing. Requests to that company get "provider failed" |
| A real key is wrong | provider failed. The part's error says the company refused the key, without the key itself |
| The credit runs out | provider failed. From Phase 2 it switches to the backup |
| The company is silent | The app waits. The 10-second rule is Phase 2 (tasks 71 and 72). **Known gap in Phase 1** |
| The reply hits the limit | It's cut there, and `finish_reason` says so |
| The company sends back an error that contains the key | The key is removed before anything is saved or logged |
| Our cost and the company's own bill differ | Possible for prompts above 100,000 (Haiku) or 272,000 tokens (Luna). Known limit |

### Where a key could leak, and what stops it

| Place | What stops it |
|---|---|
| Replies and errors to the app | The company's raw error is never sent on |
| Request log | Only the app's own prompt and the reply are saved. The part's error is cleaned |
| Server log | Request headers are never logged |
| Dashboard | No address returns a real key |
| Git | `.env` is ignored |

## 9. Decisions that apply

A blank "Why" means none was recorded.

| Date | Decision | Why |
|---|---|---|
| 17 Dec | AI companies: OpenAI and Anthropic. $5 minimum each, about ₹950 total, not paid yet | |
| 17 Dec | Watch for the first words, not the whole reply: no words in 10 s, a 10 s stop, or 60 s in total means switch to the backup | A dead reply is spotted in about 10 s, so the user doesn't wait 90+ s |
| 17 Dec | Demo on real keys with a labelled demo price list, showing both costs | Real spending is a few cents, which looks too small to show budgets working |
| 17 Dec | OpenAI is the default for now, but an app can ask for a company. Budget has the final say: if that company has none left, tell the app, and it can choose the other one | |
| 17 Dec | Reserve money from the budget before sending. Whoever comes first gets it | |
| 18 Dec | Features 1, 2 and 3 store nothing in the database. The model list (model, company, real and demo prices) lives in the settings file; provider keys stay in `.env` | Matches "a second company by changing only the settings file"; old requests keep their own price copies |
| 20 Dec | The model name in a request decides the company: an OpenAI model goes to OpenAI, an Anthropic model to Anthropic, `northwind-1` to the fake provider. The model is always required; no model is a "bad request" (US-01). Replaces "a request that names no company goes to OpenAI" (US-02, 17 Dec) | |
| 20 Dec | The settings file pairs each model with its backup model at the other company | |
| 21 Dec | One model per real company, and the cheapest one (OpenAI and Anthropic). Answers Q1 in `notes/work/tasks.md`; the exact models come from the companies' price lists. (Logged 22 Dec) | "to not overspend my real money on api credits" |
| 22 Dec | OpenAI's model is `gpt-6-luna` ($0.10 in / $0.50 out per 1M tokens), the cheapest one still running. `gpt-4.1-nano` was shut down by OpenAI on 23 Oct 2026 | |
| 22 Dec | One price per model in the settings file. Known limit: very long prompts really cost more (Claude Haiku 5.5 above 100,000 tokens, `gpt-6-luna` above 272,000) | |
| 22 Dec | Demo prices are 500 times the real prices | |
| 22 Dec | A message can also be sent as a list of text parts, which OpenAI's format allows | |
| 22 Dec | A request that asks for streaming is refused with "streaming is not supported" | |
| 22 Dec | Until tasks 25 and 26, a model whose company isn't connected yet gets error 501, "not implemented yet" | |
| 22 Dec | Thinking is turned off on both real models, or set as low as the model allows | |
| 22 Dec | Extra settings an app sends, like `temperature`, are ignored | |
| 22 Dec | If a real key is missing, the gateway still starts and says which one. Only that company's requests fail, with "provider failed" | |

"OpenAI is the default" (17 Dec) was replaced on 20 Dec: the model name decides the company.

## 10. Tasks

#### 25. OpenAI

- **Build:** OpenAI behind the same provider shape as the fake one. The real key comes from `.env`. The reply is received in pieces and returned to the app as one full reply.
- **Done when:** a request with an OpenAI model → a real reply, and the tokens saved on the part match what OpenAI reported.
- **From:** US-02, requirement 12 (replies received in pieces)
- **Note:** the model is `gpt-6-luna`.

#### 26. Anthropic

- **Build:** Anthropic behind the same shape. The gateway turns the request into Anthropic's format and the reply back into the same format the app always gets.
- **Done when:** I change only the model name from an OpenAI model to an Anthropic model → I get a reply in the same format.
- **From:** US-02
- **Note:** the model is `claude-haiku-5-5`.

#### 27. Provider keys never leak

- **Build:** make sure the real keys are never returned, saved or logged.
- **Done when:** after a few requests, including failed ones, I search the replies, the request log and the server log for both real keys → nothing found.
- **From:** US-03

## 11. Testing

### Automated

The normal test run never calls a real company, so `./test.sh` costs nothing. A stand-in plays each company.

| Task | Tests |
|---|---|
| 25 | Pieces become one reply. Reported tokens land on the part. An error becomes "provider failed". Thinking is turned off in what we send. `temperature` is ignored. A missing key: the gateway starts and names it |
| 26 | System messages move to their own field. The reply has the same shape as OpenAI's. The reply limit is always sent |
| 27 | With known pretend keys, and with companies that repeat the key in an error: the replies, the request log and the server log contain neither key |

### By hand

This spends a little real credit: far less than 1 cent for each short request.

| Task | Do | See |
|---|---|---|
| 25 | Send "Hi" to `gpt-6-luna` | A real reply. The part's tokens match OpenAI's usage page |
| 26 | Change only the model to `claude-haiku-5-5` | A reply in the same format |
| 27 | Send a few requests, one with a wrong key in `.env`. Search the replies, the request log and the server log for both keys | Nothing found |

## 12. What I have to do

**Decisions:** none left for these tasks. My picks from 22 Dec are used here.

### Keys and credits

- [ ] Buy $5 of credit at OpenAI and $5 at Anthropic (about ₹950 in all). Auto-reload **off**.
- [ ] Make one key at each and put both in `.env` myself. Never in the chat, a note or a commit.

**Checks:** the "By hand" table.

**Be ready to explain in review:**

- Why the real keys are only in `.env`: a leak from an app or the dashboard can't spend the company's credit.
- Why replies are received in pieces even though the app gets one full reply: later the gateway can notice silence in about 10 seconds, without waiting for the whole reply.
- Why one adapter per company: adding a company doesn't touch the checks, the budget or the log.
- How I know no key leaks: the search in task 27.
