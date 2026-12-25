# Survey chat, the first demo app (task 102)

> **Phase 1.** Moved from Phase 2 on 22 Dec. It can be built early, side by side with budgets, but its "Done when" line is checked last, once the dashboard exists. Written 22 Dec 2026 by AI from my notes and picks.
> If this file and the [decisions log](../../log/02-decisions-log.md) disagree, the log wins.
> **Status:** not built. My picks are in section 9. Small choices the AI made to fill the gaps are listed in section 9 too, so I can change them.
>
> **Changed 24 Dec, built 25 Dec** ([file 11](11-phase-1-feedback-tasks-114-144.md)). This file describes the app as it was before. Where it differs, these points win:
> - "Company" becomes "provider" in the gateway (115, 116). Survey chat itself doesn't change

## 1. Goal

A real app that uses the gateway, so the demo on 24 Dec shows more than a dashboard. A doctor answers a question, and the AI asks the next one. The app knows only the gateway's address and its own gateway key. It never talks to OpenAI or Anthropic.

## 2. Scope

| In | Not in, and where it is |
|---|---|
| One page with the survey | Response summariser and market report writer (dropped 24 Dec) |
| Its own small server, which holds the gateway key | The flood script (task 104, Phase 2) |
| "AI is unavailable, try again" for this app | The QuickBites copy (dropped 24 Dec) |
| | A script that adds the demo apps (task 101, Phase 2). Here I add the app in the dashboard |
| | Saving surveys: answers are only in the open page and in the gateway's request log |
| | Words appearing one by one (streaming is cut for now) |

## 3. Requirements and user stories

From the [scope](../01-scope.md):

- **Survey chat:** you type a doctor's answer, AI asks the next question.
- Each demo app is one page that calls the AI through the gateway. Keep each page minimal.
- The demo runs on real keys, replies and tokens. Only the price list is pretend.

Stories it shows:

- **US-01** **Given** an app that used to call OpenAI, **when** its developer changes only the address and the key to the gateway's, **then** the app works without other code changes.
- **US-NF3** **Given** the gateway is down, **when** the app tries to call it, **then** the app shows "AI is unavailable, try again".

The person filling in the survey is the **app user**: they never see the gateway.

## 4. How it works

```mermaid
sequenceDiagram
    participant P as Page (browser)
    participant S as Survey chat's server
    participant G as Gateway
    participant A as AI company
    P->>S: the questions and answers so far
    S->>S: adds the instructions, the model and the gateway key
    S->>G: POST /v1/chat/completions
    G->>A: after the key and budget checks
    A-->>G: reply
    G-->>S: reply, or an error with its reason and request ID
    S-->>P: the next question, or what went wrong
```

### One survey

1. The page opens with a fixed first question: "Which condition do you treat most often?" No request is sent yet.
2. The doctor types an answer and presses **Send**. The page sends every question and answer so far.
3. The server adds the instructions and calls the gateway. The reply is the next question.
4. After the 5th answer: "Thank you, that's all." and **Start again**. Nothing is sent for the 5th answer, because no question follows it.

So one full survey is **4 requests** in the dashboard: questions 2, 3, 4 and 5.

### What the server sends

```json
{
  "model": "northwind-1",
  "messages": [
    { "role": "system", "content": "You run a short survey with a doctor for Veridian Insights, a pharma research company. Ask one short, clear question that follows from the last answer. Reply with the question only. Don't give medical advice, and don't ask for patients' names or details." },
    { "role": "user", "content": "Start the survey." },
    { "role": "assistant", "content": "Which condition do you treat most often?" },
    { "role": "user", "content": "Mostly type 2 diabetes." }
  ]
}
```

- "Start the survey." is there so that the conversation starts with the user. That way it also fits Anthropic when it answers instead of OpenAI.
- No `max_tokens`, so the short limit of 500 tokens applies.
- On `northwind-1` the reply is made up, so it won't be a real next question. That's fine for building and testing.

## 5. Data

No database. Nothing is saved by the app: reloading the page starts over. Each request, with its full prompt and reply, is in the gateway's request log as usual.

### Settings

In `demo/survey_chat/.env`, which is never committed. `.env.example` beside it lists the names.

| Name | What | While building | In the demo |
|---|---|---|---|
| `GATEWAY_URL` | The gateway's address | `http://127.0.0.1:8000` | Same |
| `GATEWAY_KEY` | Survey chat's own key, copied from its page in the dashboard | | |
| `MODEL` | Which model answers | `northwind-1`, free | `gpt-6-luna` |

Changing one means restarting the app, not the gateway.

## 6. API

The app's own server, on port 8101, on this laptop only:

| Address | In | Out |
|---|---|---|
| `GET /` | | The page |
| `POST /next-question` | The questions and answers so far | `{ "question": "…" }`, or an error |

```json
{ "error": { "message": "AI is unavailable, try again", "reason": "key cancelled", "request_id": "survey-chat_20261224_101500_8f3k" } }
```

| Refused by the app's own server | When |
|---|---|
| 400 | An empty answer, one over 2,000 characters, or more than 4 answers (the 5th is never sent) |

The gateway key is never in the page or in an answer from this server.

## 7. UI

One plain HTML page with its own light look: white, chat bubbles, "Veridian Insights" and "Doctor survey" at the top. It doesn't use the dashboard's colours, so it's clearly a different product.

| Part | Shows |
|---|---|
| Progress | "Question 2 of 5" |
| Bubbles | Questions on the left, answers on the right |
| Answer box | "Type your answer", with **Send**. Enter sends too |
| Waiting | "…" in a bubble. Send can't be pressed twice |
| End | "Thank you, that's all." and **Start again** |
| Something went wrong | "AI is unavailable, try again" with **Try again**. Below it, small: the reason and the request ID, if there are any |

**Try again** sends the same answers again. Nothing typed is lost.

## 8. Failures and edge cases

| What happens | The page shows | Small text |
|---|---|---|
| Gateway stopped | AI is unavailable, try again | Nothing: there's no request ID |
| Key cancelled, or wrong in `.env` | Same | key cancelled, or invalid key, and the ID |
| App deleted | Same | app deleted, and the ID |
| Over budget, or no budget at that company | Same | over budget for OpenAI, or no budget for OpenAI, and the ID |
| The company fails | Same | provider failed, and the ID |
| Database down | Same | Whatever the gateway sent. "database down, try again" comes with task 96 (Phase 2) |
| OpenAI marked down | The next question, as normal. Anthropic answered | |
| The company says nothing | Same as unavailable, after 75 seconds. In Phase 2 the gateway gives up sooner (tasks 71 and 72) | |
| `GATEWAY_KEY` is empty | The app doesn't start and says which setting is missing | |
| The answer contains code or odd characters | Shown as plain text, never run | |

## 9. Decisions that apply

A blank "Why" means none was recorded.

| Date | Decision | Why |
|---|---|---|
| 17 Dec | If the gateway or database is down, the app shows "AI is unavailable, try again" | |
| 20 Dec | Demo company: Veridian Insights, a pharma research company | |
| 20 Dec | Demo has 3 small real apps: survey chat, response summariser, market report writer | |
| 22 Dec | Survey chat (task 102) moves into Phase 1, built last, after task 66 | "if i have no apps by phase 1 then how will show the demo?" |
| 22 Dec | Each demo app's page calls the gateway through its own small server, which holds the gateway key | |
| 22 Dec | The survey opens with a fixed first question | |
| 22 Dec | Each request sends the whole survey so far | |
| 22 Dec | The survey ends after 5 answers, with "Thank you, that's all" and Start again | |
| 22 Dec | When the gateway refuses the app, the page says "AI is unavailable, try again", with the reason and request ID in small text below | |
| 22 Dec | The model is set in the app's own settings: `northwind-1` while building, `gpt-6-luna` for the demo | |
| 22 Dec | The app's small server is FastAPI, and it also serves the page | |
| 22 Dec | The page is one plain HTML page | |
| 22 Dec | The page has its own simple light look, not the dashboard's | |

**Small choices by the AI, not picked by me.** Any of them can change:

- The first question's words and the instructions to the AI
- Folder `demo/survey_chat/`, port 8101, and the names of the three settings
- 2,000 characters at most per answer, and giving up after 75 seconds (a bit more than the gateway's own 60 seconds in Phase 2)
- "Doctor survey" as the page's title, and "Question 2 of 5"

## 10. Tasks

#### 102. Survey chat

- **Build:** one page: I type a doctor's answer and the AI asks the next question, through the gateway. The page talks to its own small server, which holds the gateway key and calls the gateway (22 Dec).
- **Done when:** I type an answer and get a next question, and the request shows up in the dashboard under Survey chat.
- **From:** scope (demo)
- **Needs:** tasks 1–66, to add the app and see its requests in the dashboard. The page itself only needs the gateway and a key.

## 11. Testing

### Automated

A stand-in plays the gateway, so the tests cost nothing. They run with `./test.sh`.

| What | Test |
|---|---|
| The whole survey so far is sent, with the instructions, the model from the settings and the key | Server tests |
| The reply comes back as the next question | Server tests |
| Each gateway error gives the plain message, the reason and the ID | Server tests |
| The gateway can't be reached or stays silent: the plain message, no ID | Server tests |
| Empty, too long and too many answers are refused, and nothing is sent | Server tests |
| The key isn't in the page or in any answer | Server tests |
| A missing setting stops the app with a clear message | Server tests |

The page itself is checked by hand.

### By hand

First, in the dashboard: add the app "Survey chat" with a Northwind budget, create its key and copy it into `demo/survey_chat/.env`. The command to start the app is added here when it's built.

| Do | See |
|---|---|
| Open `http://127.0.0.1:8101` | The first question. No request in the dashboard yet |
| Answer it | A next question, and one request under Survey chat |
| Answer all 5 | "Thank you, that's all", and 4 requests in all |
| Open the page's source and look for `gw_` | Nothing found |
| Cancel the key, then answer | "AI is unavailable, try again", with "key cancelled" and an ID that's in the dashboard |
| Create a new key, put it in `.env`, restart the app, start a new survey | It works again |
| Stop the gateway, then answer | "AI is unavailable, try again", with no ID |
| Start the gateway and press **Try again** | The next question. The typed answer wasn't lost |
| Set `MODEL=gpt-6-luna` and restart (spends a little credit) | A real question that follows from the answer |
| Mark OpenAI down and answer | A real question, and Anthropic's part on the request's page |

## 12. What I have to do

**Decisions:** none left. Look through the AI's small choices in section 9.

**Keys and credits:** a gateway key for Survey chat, which I create in the dashboard. For the demo: both real keys and credits, already needed for tasks 25–27. The app needs an OpenAI and an Anthropic budget too, for the outage part.

**Checks:** the "By hand" table. Then practise the demo once with `gpt-6-luna`.

**Be ready to explain in review:**

- Why the page doesn't call the gateway itself: anyone could read the key in the page's code.
- Why the whole survey is sent each time: the AI only knows what's in the request.
- Why each request costs a bit more than the last: the survey so far gets longer.
- What the app would change to go back to OpenAI: only the address and the key.
