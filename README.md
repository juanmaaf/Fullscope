<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/design/logo-dark.png" />
    <img src="docs/design/logo-light.png" alt="Fullscope" width="276" height="72" />
  </picture>
</h1>

The open-source net worth observatory: a full-picture view of your financial life, on your own machine.

You provide the financial facts; Fullscope builds the picture: what you own and owe, your net worth, and how it changes over time. It never moves money, and it never sends your data anywhere ([vision](docs/product/vision.md)).

Status: early development. The latest release, v0.6.0, records accounts, balances and entries, imports bank files, shows a monthly income statement, and tracks budgets and balances with people ([CHANGELOG](CHANGELOG.md)).

## What it does

- [Accounts and balances](docs/using/guide.md#accounts): everything you own or owe, in any currency, and what each held on a date.
- [Entries](docs/using/guide.md#entries) and the [journal](docs/using/guide.md#journal): expenses, income, refunds and transfers, kept as double-entry bookkeeping behind the scenes.
- [Net worth and allocation](docs/using/guide.md#net-worth-and-allocation): today's figure, its history and its split by type, each traceable to its records.
- [Categories](docs/using/guide.md#categories) on the Spanish chart of accounts (PGC).
- [Exchange rates](docs/using/guide.md#exchange-rates) you enter, never fetched.
- [Export and restore](docs/using/guide.md#export-and-restore) of all your data as one JSON file.
- [Bank imports with rules](docs/using/guide.md#imports-and-rules), [gaps to explain](docs/using/guide.md#gaps-to-explain) and the [monthly close](docs/using/guide.md#monthly-close).
- The [income statement](docs/using/guide.md#income-statement), with [wallets](docs/using/guide.md#wallet) for cash and [vehicles](docs/using/guide.md#vehicle) that depreciate.
- [Budgets](docs/using/guide.md#budgets) per expense line, and [balances with people](docs/using/guide.md#balances-with-people) with split payments.

The full tour and the terms it uses: [How Fullscope works](docs/using/guide.md).

## Run it

```sh
git clone https://github.com/juanmaaf/Fullscope.git
cd Fullscope
git checkout "$(git tag --list 'v*' --sort=-version:refname | head -n 1)"
docker compose up --build -d
```

Open <http://localhost:8080>. Updates, backups and remote access: [docs/using/self-hosting.md](docs/using/self-hosting.md).

## How it is built

One container serves both the web app and its API, and keeps your data in one SQLite file. It makes no outbound calls ([ADR-0008](docs/adr/0008-local-only-no-outbound-calls.md)).

```mermaid
flowchart LR
  browser["Your browser"] -- "http://localhost:8080" --> api
  subgraph container["Fullscope container (non-root)"]
    api["FastAPI (uvicorn)"] -- "/" --> spa["React web app<br/>(built files)"]
    api -- "/api" --> db[("SQLite file")]
  end
  db --- volume[["Docker volume<br/>fullscope-data"]]
```

- The port listens on 127.0.0.1 only; other devices need a reverse proxy ([self-hosting](docs/using/self-hosting.md#access-from-other-devices)).
- Database migrations run each time the container starts ([ADR-0006](docs/adr/0006-one-container-with-docker-compose.md)).
- Money is stored as whole minor units, such as cents, never as floating point ([ADR-0004](docs/adr/0004-sqlite-money-as-integer-minor-units.md)).

## Where to look

- [docs/product/vision.md](docs/product/vision.md): what Fullscope is and isn't.
- [docs](docs/README.md): all documentation, by reader.
- [docs/adr](docs/adr/): every architectural decision.
- [CONTRIBUTING.md](CONTRIBUTING.md): development setup.
- [SECURITY.md](SECURITY.md): reporting a vulnerability.

## Licence

[AGPL-3.0](LICENSE).
