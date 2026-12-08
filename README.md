# export-reconciler

**Three exports that should agree, and don't: this explains every euro of the gap, to the cent.**

## The problem

A small organisation takes payments online. At month end, three systems give three numbers:

| | September |
|---|---:|
| The CRM says payments received | €65,904.05 |
| The payment processor says charges | €65,838.38 |
| The bank received | €58,277.69 |

Someone spends a day in spreadsheets finding out why. Usually they find most of it, call the
rest "timing", and move on. Then the same problem comes back next month.

## What I built

A command-line tool that reads the three exports and builds two bridges, from the CRM's total
to the processor's and from the processor's to the bank's. Every step has a named reason and a
reference you can look up:

```
CRM payments, 2026-09                          65,904.05
  In the CRM, not in the processor         2      -30.67
  In the processor, not in the CRM         2      +45.00
  Amount differs                           2      -20.00
  Recorded twice in the CRM                1     -100.00
  Next or previous month in Lisbon time    1      +40.00
Processor charges in its export                65,838.38
Unexplained                                         0.00
```

The second bridge goes from the processor's net (€64,499.26, after €1,239.12 of fees and a
€100 refund) to the bank, through payments not paid out yet, a payout missing from the
statement, a payout that arrived €15 short and a bank fee. Full output:
[`docs/sample-output/report.md`](docs/sample-output/report.md) and
[`exceptions.csv`](docs/sample-output/exceptions.csv), one row per difference to work through.

**If even one cent is unexplained, the run fails** (exit code 1) and the report says not to book
the month.

The details that make this hard in real life, and how the tool handles them:

- **Three formats.** The CRM writes `1.234,56` and `30/09/2026`; the processor writes `1234.56`
  and UTC timestamps; the bank writes `1.234,56` and `2026-09-30`. Each file declares its format,
  and anything that doesn't fit is refused. A file in the wrong format fails loudly instead of
  being read as an amount a thousand times off.
- **Timezones.** The processor's export is cut in UTC; the organisation's month is Lisbon time.
  A payment at 23:40 UTC on 30 September belongs to October's books.
- **Fees, refunds and batches.** The CRM records gross amounts. The processor deducts fees and
  pays out in batches, so the bank sees one line for dozens of payments.
- **Bad input is refused, not half-loaded.** Empty files, missing columns, blank amounts, other
  currencies, timestamps without a timezone, or a row whose net isn't gross minus fee: the run
  stops and lists every problem by file and line.
- **Exact money.** Amounts stay exact decimals from file to report; rounding happens only on display.

## Result

On a synthetic month of about 1,000 payments with 12 errors planted on purpose, the tool finds all
12 and flags nothing else, and both bridges close to the cent. The tests check this for three
different seeds, plus every refusal case above.

The rules the code depends on are written down in [`docs/rules/`](docs/rules/), each linked to
its code and its tests; CI fails if a rule loses either.

## Run it

You need [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
uv sync --all-groups
uv run python -m app.cli reconcile --month 2026-09 --data data/sample --out out
# or make a new synthetic month with its answer key (planted.json):
uv run python -m app.cli generate --out data/other --seed 42
```

Checks, as CI runs them:

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy \
  && uv run python scripts/check_rules.py && uv run python scripts/check_architecture.py \
  && uv run pytest -q
```

## How it's built

Plain Python, standard library only (`csv`, `decimal`, `zoneinfo`), so every step is visible
([why](docs/adr/0001-stack.md)). Strict types (`mypy --strict`), 128 tests, CI on every pull
request, and secret scanning.

```
app/load.py        strict loading of the three exports
app/reconcile.py   matching and the two bridges
app/report.py      report.md and exceptions.csv
app/synthetic.py   synthetic month with planted errors and an answer key
```

## Limits

One currency (EUR; others are refused, not converted). Payouts are matched by reference, not by
fuzzy amount or date. Payouts that mix this month's and last month's payments would show as a
payout amount difference. All data in this repo is synthetic.
