---
status: accepted
date: 2026-11-28
decision-makers: Juanma
---

# Database: SQLite, money as integer minor units

## Context and Problem Statement

Each install serves one person or household on their own machine. The data is relational (accounts, valuations, movements, history) and money must be exact. The first round picked PostgreSQL and rejected SQLite only because it has no decimal type, which makes float errors easy.

## Considered Options

| Option | Fit | Work for self-hosters | Risks |
|---|---|---|---|
| SQLite, money as integer minor units | Relational, foreign keys, window functions (≥ 3.25); one user means no write contention | None: a file in a volume; backup is a copy | Discipline: no `REAL` for money (tested) |
| PostgreSQL | Exact `NUMERIC`, best analytics | A second container to run, upgrade (major versions need dump/restore) and back up | Upgrade pain falls on every user |
| MySQL / MariaDB | Exact `DECIMAL` | Same as PostgreSQL | Same, weaker analytics |

## Decision Outcome

Chosen option: "SQLite, money as integer minor units", because storing integers removes the precision argument, and every self-hoster gets one container and a one-file backup.

### Consequences

* Good, because install, backup and restore are trivial.
* Good, because tests run on the same engine as production, with no service to start.
* Bad, because SQLite's `ALTER TABLE` is limited: Alembic uses batch mode (copies the table). Fine at personal-finance sizes.
* Bad, because there's no horizontal scaling. Not a goal (one host, one household).

## More Information

* Money: an integer of the currency's minor units plus an ISO 4217 code; `Decimal` or integer arithmetic in Python, never `float`. The rounding rule is decided and tested with the first calculation.
* `PRAGMA foreign_keys = ON` and WAL on every connection (`backend/fullscope/db.py`).
* Revisit if Fullscope ever serves many users per install.
* Supersedes the first round's PostgreSQL decision.
