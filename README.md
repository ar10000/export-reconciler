# export-reconciler

Reconciles a month of online payments across three exports (CRM, payment processor, bank
statement) and explains every difference to the cent.

**Status: in progress.** Strict loading of the three exports is done; matching, the bridge
between totals and the report come next. All data in this repo is synthetic.

## Run the checks

```bash
uv sync --all-groups
uv run ruff check . && uv run ruff format --check . && uv run mypy \
  && uv run python scripts/check_rules.py && uv run python scripts/check_architecture.py \
  && uv run pytest -q
```
