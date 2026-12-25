# Code rules: simple, readable, fast enough

> Written 22 Dec 2026 by AI from the sources at the bottom and a read of PR 2's code. For every agent that writes code here, **before and while** building, so that the code review finds little.
> My design files and the [decisions log](../log/02-decisions-log.md) win over this file. These rules never remove a check, an error message or a test that the design asks for.

## The idea

**Write the least code that fully does the task, so that someone who has never seen it understands it on the first read.**

A code review asks: does it do what it should, is it more complicated than it has to be, are the names and tests good, does it fit the rest? Most comments are about code that's hard to read or change, not about bugs. AI-written code has two known weak spots: it writes more than was asked, and it writes again what already exists. Rules 1 and 2 are for those.

## The rules

### 1. Only what the task needs

- Build the "Build" line and the design file's part for it. Nothing "for later": no unused setting, parameter, field, function or address.
- No class, base class or layer until two real things need it. A function is enough for most things.
- No new library if a few lines, or a library we already have, do it.
- Check input once, where it comes in. Don't check again for things that can't happen.
- Don't tidy up files the task doesn't touch. Report it instead.

### 2. Look before you write

- Search for something that already does it (Graphify, then `grep`). Use it, or extend it.
- One fact or rule lives in one place: money sums in `budgets.py` (a request's) and `app_budgets.py` (what admins set and see), error texts in `errors.py`, test settings in `tests/helpers.py`.
- Two pieces that only look alike may stay apart. The third copy becomes one function.

### 3. Easy to read

- A function does one thing and its name says what. If it no longer fits on one screen (about 50 lines), see if a step has a name of its own.
- Handle the refusals first and return. Then the normal path runs straight down, without deep nesting.
- Names use the project's words: app, key, request, part, budget month. No `data`, `info`, `handler2`, `process`.
- A comment says **why**, never what the line does. Give the reason itself, not only a question number like "(Q86)": a reviewer can't look that up.
- Follow the style of the files next to it. No clever one-liners.
- Delete dead code, commented-out code and debug prints.

### 4. Fast enough

- **One query for a list, not one per row.** Join, or load the related rows in one go.
- Read only the columns the page shows. A list never loads the full prompts and replies.
- Let the database filter, sort, add up and limit. Don't load all rows and do it in Python.
- Never wait for a company, or anything else outside, while a transaction or a lock is open.
- Inside `async def`, nothing that blocks: no `time.sleep`, no `requests`. Slow calculations such as password hashing run in a thread.
- One HTTP client per company, made at the start and closed at the end. Not a new one per request.
- No cache, index or background job "for speed" unless the design has it or a measurement shows the need.

### 5. Right when things go wrong or happen together

- What must be true together is saved in one transaction.
- "Check, then change" is safe only with a lock or a database rule. Two people can press at the same moment.
- Lock several rows always in the same order, or two requests can wait for each other for ever.
- One database session per request. Never share one between tasks that run at the same time.
- Catch only the error you can handle. Never swallow one silently, and never put a key in its text.

### 6. Screens (React)

- What can be worked out from other values is worked out while drawing. It isn't kept in its own state.
- `useEffect` is only for things outside React, such as loading data. A click is handled in the click. An answer that comes too late is ignored.
- All calls to the gateway go through `src/api.ts`.
- Use the ui-sdk part if there is one. A piece used on two pages goes in `src/shared/`.
- No `any`.

### 7. Tests

- One behaviour per test, and the name says which. It must fail if the code is broken.
- Test what an app or a person would see, not the inner steps.
- Use the shared helpers. Test code has to be simple too.
- Cover each "Done when" line and the ways it can go wrong. Not the same thing five times.

## Don't "simplify" these

They look like extra work, but were decided on purpose. The reasons are in the design files.

| What | Why it stays |
|---|---|
| `reserved_amount` and `carried_over_amount` are stored | Working them out on every request would be slow |
| A key is stored twice: encrypted, and as a fingerprint | Encrypted keys can't be looked up, so the fingerprint finds the key. It can't be turned back into it (120, 24 Dec) |
| One adapter per provider, on a shared base | Three providers need it: Northwind, OpenAI, Anthropic |
| The request is saved before the provider is called | A crash still leaves a record |
| Prices are copied onto the attempt | An old request keeps its old price |

## Check before you commit

Read your own diff from top to bottom, as if someone else wrote it.

- [ ] Can I delete a line, function, parameter or file, and it still does the task?
- [ ] Does something like this already exist in the project?
- [ ] Would a new reader understand each function without asking me?
- [ ] Does any query run inside a loop? Is anything slow inside a transaction?
- [ ] What happens if two of these run at once, or it stops halfway?
- [ ] Is every changed file needed for this task? No build files, no debug prints, no keys?
- [ ] Would each test fail if I broke the code?

Then report: the files changed, anything you left out on purpose, and anything you'd still question.

## Sources

- Google's code review guide: [what to look for](https://google.github.io/eng-practices/review/reviewer/looking-for.html), [the standard](https://google.github.io/eng-practices/review/reviewer/standard.html), [small changes](https://google.github.io/eng-practices/review/developer/small-cls.html)
- [PEP 8](https://peps.python.org/pep-0008/), Python's style guide. [Yagni](https://martinfowler.com/bliki/Yagni.html) ("you aren't gonna need it"), Martin Fowler
- [FastAPI: async](https://fastapi.tiangolo.com/async/). SQLAlchemy: [async sessions](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html), [loading related rows](https://docs.sqlalchemy.org/en/20/orm/queryguide/relationships.html). [PostgreSQL: locks](https://www.postgresql.org/docs/17/explicit-locking.html). [HTTPX: one client](https://www.python-httpx.org/async/). [React: you might not need an Effect](https://react.dev/learn/you-might-not-need-an-effect)
- AI-written code (summaries read, not the full papers): [Don't Over-Engineer It](https://arxiv.org/abs/2612.04613): agents write more than needed, and a short instruction cut the extra by 40% on average, much of it tests nobody asked for. [More Code, Less Reuse](https://arxiv.org/abs/2601.21276): agents often miss code they could reuse. [AI-Generated Smells](https://arxiv.org/abs/2605.02741): instructions alone didn't stop it, which is why there's also a check after each round

The "about 50 lines" and "third copy" limits are rules of thumb, not from a source.
