# Rules for coding agents

1. **Read first:** [README.md](README.md) for what the gateway does, [docs/database.md](docs/database.md) for the tables, and the code rules in [CONTRIBUTING.md](CONTRIBUTING.md) before writing code.
2. **Scope.** Build only what was asked. List other ideas instead of building them. If something isn't settled, ask.
3. **Tests.** Write tests for every change, run `./test.sh` and fix what fails. Never weaken a test to make it pass.
4. **Git.** Code goes on a branch and through a pull request to `main`, never straight to `main`. Merge only when the owner says so. No force pushing. One commit per change, with a message that says what it does.
5. **Safety.** Never commit `.env` or print a key. Don't call a real provider, send a real email or change a database that isn't a test database, unless the owner says so.
6. **Files.** A new file goes in the folder that fits, with a name in the style of its neighbours. Update the links when one moves.
7. **Docs.** When behaviour, setup or a table changes, update the README or `docs/` in the same pull request.
