# Self-hosting

Fullscope runs on your machine and never calls out ([ADR-0008](../adr/0008-local-only-no-outbound-calls.md)). You need [Docker](https://docs.docker.com/get-docker/) with Compose.

## Install

Install the latest release, a `v*` git tag ([releases](https://github.com/juanmaaf/Fullscope/releases), [ADR-0014](../adr/0014-releases-as-semver-git-tags.md)):

```sh
git clone https://github.com/juanmaaf/Fullscope.git
cd Fullscope
git checkout "$(git tag --list 'v*' --sort=-version:refname | head -n 1)"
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

1. Read the new version's section in [CHANGELOG.md](../../CHANGELOG.md) for steps you must take.
2. [Back up](#back-up-and-restore).
3. Check out the latest release and rebuild:

   ```sh
   git fetch --tags
   git checkout "$(git tag --list 'v*' --sort=-version:refname | head -n 1)"
   docker compose up --build -d
   ```

Database migrations run when the container starts. `git describe --tags` shows the version you run.

## Move from `main` to releases

Installs from before `v0.1.0` track the `main` branch. Move to a release only once one is at or after your commit: an older one may lack a database migration you already have, and the container then stops at startup.

1. Fetch the tags and check that the latest release contains your commit:

   ```sh
   git fetch --tags
   git merge-base --is-ancestor HEAD "$(git tag --list 'v*' --sort=-version:refname | head -n 1)" && echo "ready"
   ```

2. If it prints `ready`, follow [Update](#update). If not, keep updating with `git pull && docker compose up --build -d` until the next release.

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
