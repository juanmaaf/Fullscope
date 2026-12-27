# Architecture Decision Records

[MADR 4.0.0](https://adr.github.io/madr/), minimal template plus front matter and More Information ([adr-template.md](adr-template.md)). Why: [ADR-0001](0001-record-architecture-decisions-in-madr.md).

- One file per decision, `NNNN-short-title.md`, never renumbered.
- Drafted as `proposed` with a recommendation; the maintainer decides, then it's `accepted` or `rejected`.
- An accepted ADR isn't changed; a new ADR supersedes it. Wording edits are fine.
- Short: real options compared in one table, then the recommendation.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-record-architecture-decisions-in-madr.md) | Record architecture decisions in MADR | accepted |
| [0002](0002-single-repository-with-top-level-folders.md) | Single repository with top-level folders per component | accepted |
| [0003](0003-backend-python-fastapi-sqlalchemy.md) | Backend: Python, FastAPI, SQLAlchemy 2, a REST API | accepted |
| [0004](0004-sqlite-money-as-integer-minor-units.md) | Database: SQLite, money as integer minor units | accepted |
| [0005](0005-frontend-react-vite-spa.md) | Frontend: React + Vite SPA, TypeScript, Tailwind CSS v4 | accepted |
| [0006](0006-one-container-with-docker-compose.md) | Deployment: one container with Docker Compose, migrations at startup | accepted |
| [0007](0007-checks-prek-ci-dependabot-tests.md) | Checks: prek at commit, the same in CI, Dependabot, tests | accepted |
| [0008](0008-local-only-no-outbound-calls.md) | Local only: no telemetry, no outbound calls, nothing hosted by us | accepted |
| [0009](0009-authentication-one-local-account-server-sessions.md) | Authentication: one local account, server-side sessions | accepted |
| [0010](0010-currencies-base-currency-with-user-entered-rates.md) | Currencies: one base currency, rates entered by the user | accepted |
| [0011](0011-frontend-i18n-with-react-i18next.md) | Frontend i18n: react-i18next with bundled translations | accepted |
| [0012](0012-frontend-routing-with-react-router.md) | Frontend routing: React Router in declarative mode | accepted |
| [0013](0013-charts-with-recharts.md) | Charts: Recharts for the net worth chart, HTML bars for allocation | accepted |
| [0014](0014-releases-as-semver-git-tags.md) | Releases: SemVer git tags that self-hosters build from | accepted |
| [0015](0015-financial-model-hidden-double-entry-journal.md) | Financial model: a hidden double-entry journal, with balances as checkpoints | accepted |
| [0016](0016-chart-of-accounts-and-categories.md) | Chart of accounts: fixed PGC system accounts, editable categories under PGC parents | accepted |
| [0017](0017-cash-reconciliation-and-closing-a-month.md) | Cash, reconciliation and closing a month: counts as balances, flags resolved by the user, soft close | accepted |
| [0018](0018-investments-value-and-cost-per-fund.md) | Investments: value and cost per fund, values from the broker's positions file | accepted |
| [0019](0019-importing-bank-and-broker-files.md) | Importing bank and broker files: a profile per source, staged rows confirmed by the user | accepted |
| [0020](0020-rounding-computed-postings.md) | Rounding computed postings: round once, half away from zero, derive the rest by subtraction | accepted |
| [0021](0021-currency-translation-in-statements.md) | Currency translation in statements: balances at the date's rate, flows at their own date's rate, differences in equity | accepted |
| [0022](0022-vehicle-depreciation-from-recorded-values.md) | Vehicle depreciation: a vehicle's recorded values, their fall as an expense | accepted |
| [0023](0023-budgets-monthly-limits-valid-until-changed.md) | Budgets: monthly limits on expense categories or PGC parents, valid until changed | accepted |
| [0024](0024-balances-with-people-person-accounts-and-split-entries.md) | Balances with people: a person account each, and a split entry for shared bills | accepted |
| [0025](0025-importing-fund-operations.md) | Importing fund operations: order number as identity, their own staging table, switches grouped only when unambiguous | accepted, partly superseded by [0026](0026-matching-fund-buys-and-switches.md) |
| [0026](0026-matching-fund-buys-and-switches.md) | Matching fund buys and switches: exact dates for buys, legs in added up per fund for switches | accepted |
