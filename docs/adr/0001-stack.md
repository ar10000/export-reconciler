# ADR 0001: Plain Python, standard library only

- Date: 2026-12-08
- Status: accepted

## Context
The tool reads three CSV exports of a few thousand rows, matches them and writes a report.
The point of the project is that every step can be read and checked, and that money is never
rounded or reinterpreted by a library default.

## Decision
Python 3.12 with the standard library only: `csv`, `decimal`, `zoneinfo`, `argparse`.
No database, no dataframe library.

## Consequences
Every parse, match and sum is visible in a few hundred lines. Amounts stay `Decimal` end to
end. Files of millions of rows would need a different approach; that is out of scope.

## Options considered
- pandas: fast and familiar, but floats by default and silent type guessing on read.
- A database (SQLite or Postgres): useful for history across months; not needed for one run.
