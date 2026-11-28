# Self-hosting

Fullscope runs on your machine and never calls out ([ADR-0008](adr/0008-local-only-no-outbound-calls.md)). You need [Docker](https://docs.docker.com/get-docker/) with Compose.

## Install

```sh
git clone https://github.com/juanmaaf/Fullscope.git
cd Fullscope
docker compose up --build -d
```

Open <http://localhost:8080>.

## First run

Fullscope asks you to create its one account. The form needs a one-time setup code, printed in the log so only someone with access to the host can claim the install. Each restart prints a new one; only the latest works:

```sh
docker compose logs fullscope | grep "setup code" | tail -n 1
```

## Forgotten password

Delete the account and its sessions; your financial data stays. Then open Fullscope and set it up again with the new setup code from the log.

```sh
docker compose exec fullscope python -m fullscope.auth.reset
```

## Update

Back up first, then:

```sh
git pull
docker compose up --build -d
```

Database migrations run when the container starts.

## Back up and restore

All data is one SQLite file in the `fullscope-data` volume.

To move your data to another install, or keep a readable copy, use **Export** in the app ([format](export-format.md)).

```sh
# Back up (safe while running)
docker compose exec fullscope python -c "import sqlite3; sqlite3.connect('/data/fullscope.db').backup(sqlite3.connect('/data/backup.db'))"
docker compose cp fullscope:/data/backup.db ./fullscope-backup.db

# Restore
docker compose stop
docker compose cp ./fullscope-backup.db fullscope:/data/fullscope.db
docker compose start
```

## Access from other devices

Fullscope listens on `127.0.0.1` only. To reach it from your phone or another computer, put a reverse proxy with TLS in front (for example Caddy), or use a private network such as a VPN. Don't publish it to the internet without TLS.

Behind a reverse proxy on the same host, add `FORWARDED_ALLOW_IPS: "*"` under `environment:` in `compose.yaml`. Uvicorn then trusts the proxy's `X-Forwarded-Proto`, sees HTTPS, and marks the sign-in cookie `Secure` ([Uvicorn docs](https://www.uvicorn.org/settings/#http)). It's safe because the port only listens on `127.0.0.1`.
