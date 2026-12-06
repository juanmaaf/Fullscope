# Contributing

Fullscope is maintained by one person. Issues are welcome; open one before a large PR. Never paste real financial data into issues, PRs or tests.

## Setup

Install [uv](https://docs.astral.sh/uv/), [pnpm](https://pnpm.io) and [prek](https://prek.j178.dev), then:

```sh
prek install   # secret scan and linters on each commit
```

Run the backend and frontend in two terminals: [backend/README.md](backend/README.md), [frontend/README.md](frontend/README.md). The app is then at <http://localhost:5173>.

## Rules

- Each architectural decision is an ADR in [docs/adr](docs/adr/).
- Money is integer minor units or `Decimal`, never `float` ([ADR-0004](docs/adr/0004-sqlite-money-as-integer-minor-units.md)).
- No outbound network calls without an ADR and an off-by-default setting ([ADR-0008](docs/adr/0008-local-only-no-outbound-calls.md)).
- UI changes follow [docs/design/design.md](docs/design/design.md) and pass its checklist.
- Interface text follows [docs/contributing/writing.md](docs/contributing/writing.md), in English and Spanish.
- CI must pass ([ADR-0007](docs/adr/0007-checks-prek-ci-dependabot-tests.md)).
