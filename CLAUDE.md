# Instructions for Claude Code

<!-- Fill in: what this project is, who uses it, and the main constraint. -->

## How you work in this repo
1. **Plan first.** Propose a plan (files, tables, tests, order) and wait for approval before writing code.
2. **Small pull requests.** A few hundred changed lines at most, one concern each. Irreversible migrations get their own pull request.
3. **Tests before you say done.** Formatter, linters, type checks and tests must be green. Never disable a test or lint rule without a decision record in `docs/adr/`.
4. **Say how you verified.** Every claim is either "verified in tests" or "verified on the running app". They are different claims; say which one.
5. **Never push to `main`.** Work on a branch, open a pull request, wait for review and merge.
6. **Ask when unsure.** If the docs and the code disagree, stop and ask.

## Stack and layout
<!-- Fill in. Default: Python 3.12 with uv; Supabase (Postgres) for data; local development uses the Supabase CLI, never the hosted project. -->

```
app/                  the code (split into modules listed in scripts/check_architecture.py)
scripts/              repo checks: rules, structure, the push guard
supabase/migrations/  numbered SQL migrations; never edit one that has been applied
docs/adr/             decision records
docs/rules/           rules other code depends on, each with its code and tests
private/              notes, real data, client material; never committed
```

## Rules
- **Empty-data tests.** Every guard and check gets a test on empty input. A check that passes on no data is the most dangerous kind.
- **Break it on purpose.** For a rule other code depends on, break it once and confirm a test fails.
- **Audit by trigger.** If the project has a database, every table gets the audit trigger; `audit_log` rejects updates and deletes.
- **Money.** Round at the display or export boundary, never in storage.
- **Secrets and privacy.** Never open, print or commit `.env` files or secrets. Never name clients in public work. Never invent metrics.
- **Ask first** before anything that costs money, sends messages or touches production.

## Debugging habits
- Before assuming an import bug, look for two code paths reading the same data that have silently diverged.
- Verify against the running app before claiming something is fixed.
