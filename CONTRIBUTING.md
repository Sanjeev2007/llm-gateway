# Contributing

Found a bug or have an idea? [Open an issue](https://github.com/Sanjeev2007/llm-gateway/issues). For a bigger change, do that before you write code.

## Make a change

1. [Set it up](README.md#set-it-up).
2. Make a branch from `main`.
3. Write the change and its tests. If it changes a table, add an Alembic migration.
4. Run `./test.sh`. It checks and tests the gateway, Survey chat and the dashboard, and never calls a real provider.
5. Open a pull request that says what changes, why, and how to try it. The same tests run there.

Never commit `.env` or a key.

## Code rules

**Write the least code that fully does the job, so that someone new understands it on the first read.**

### Only what's needed

- Nothing "for later": no unused setting, parameter, field or function.
- No class or layer until two real things need it, and no new library for a few lines.
- Check input once, where it comes in.
- Look for what already does it before you write it. One fact or rule lives in one place: a request's money in `budgets.py`, what admins set in `app_budgets.py`, error texts in `errors.py`.

### Easy to read

- A function does one thing and its name says what. At about 50 lines, see if a step has a name of its own.
- A comment says why, not what.

### Fast enough

- One query for a list, never one per row. Read only the columns the page shows.
- The database filters, sorts, adds up and limits.
- Never wait for a provider while a transaction or a lock is open.
- Nothing that blocks inside `async def`. Password hashing runs in a thread.
- No cache or index without a measurement that shows the need.

### Right when things go wrong

- What must be true together is saved in one transaction.
- "Check, then change" needs a lock or a database rule. Lock several rows always in the same order.
- One database session per request.
- Catch only the error you can handle, and never put a key in its text.

### Screens

- What can be worked out from other values isn't kept in state.
- `useEffect` is only for things outside React. An answer that comes too late is ignored.
- All calls to the gateway go through `src/api.ts`. A piece used on two pages goes in `src/shared/`.
- No `any`.

### Tests

- One behaviour per test, and the name says which. It must fail if the code is broken.
- Test what an app or a person would see, not the inner steps.
