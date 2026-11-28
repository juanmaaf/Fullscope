# Self-hosting

Fullscope runs on your machine and never calls out ([ADR-0008](adr/0008-local-only-no-outbound-calls.md)). You need [Docker](https://docs.docker.com/get-docker/) with Compose.

## Install

```sh
git clone https://github.com/juanmaaf/Fullscope.git
cd Fullscope
docker compose up --build -d
```

Open <http://localhost:8080>.

## Update

Back up first, then:

```sh
git pull
docker compose up --build -d
```

Database migrations run when the container starts.

## Back up and restore

All data is one SQLite file in the `fullscope-data` volume.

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
