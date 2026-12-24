# LLM Gateway

One place that all of a company's apps call instead of calling OpenAI or Anthropic directly. It controls who gets in, limits spending, switches to a backup when a provider fails, and shows what happened.

> **Status:** Phase 1 is built, and tested with the real OpenAI and Anthropic (23 Dec). A fake provider, Northwind AI, works without any key.

## Planned features

**Phase 1: it works and it's controlled**
- One endpoint for every app, with OpenAI and Anthropic behind it
- Provider keys stay on the server; each app gets its own gateway key
- Cost per request, and a budget per app that blocks when it runs out
- A log of every request
- A fake provider that fails on command, for testing
- Login with admin approval, admin and viewer roles, and an audit log
- A live map of the last hour and a usage page for the last 7 days, both in a small version

**Phase 2: it survives and explains itself**
- Early timeouts, retries, and switching to a backup provider
- Request and token limits per minute
- A step-by-step trace of each request
- Usage charts, a live map that moves by itself, and request search

## Database schema

[![Database schema: tables, keys and how they connect](notes/design/07-schema-diagram.svg)](notes/design/07-schema-diagram.svg)

What each column holds and why: [07-schema](notes/design/07-schema.md).

## Setup

Runs locally. Copy `.env.example` to `.env`, add your provider keys and make the key secret as the file says. `.env` is never committed.

With PostgreSQL running and the database named in `settings.yaml` created, make the tables and start the gateway:

```sh
cd backend
uv run alembic upgrade head
uv run python -m app.main
```

Then start the dashboard in a second terminal:

```sh
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 and sign up. The first person to sign up is the admin.

To try the pages with a lot of data, put `DUMMY_PASSWORD` in `.env` and add 1,000 dummy apps and 1,000 dummy people to the database named in `settings.yaml`, after your own sign-up:

```sh
cd backend
uv run python -m scripts.dummy_data add      # approved dummies log in with DUMMY_PASSWORD
uv run python -m scripts.dummy_data remove   # takes them out again; what the audit names stays, as deleted or removed
```

## Layout

| Path | What's in it |
|---|---|
| `backend/` | Python API, database migrations, tests |
| `frontend/` | Dashboard |
| `notes/` | Design, UI, tasks and logs ([index](notes/README.md)) |
| `settings.yaml` | Models and prices |
| `test.sh` | Runs every test |
