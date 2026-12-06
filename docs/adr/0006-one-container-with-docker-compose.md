---
status: accepted
date: 2026-11-28
decision-makers: Juanma
---

# Deployment: one container with Docker Compose, migrations at startup

## Context and Problem Statement

Self-hosters must install, update and back up Fullscope with as little effort as possible, on one machine they control.

## Considered Options

| Option | Work for self-hosters | Maintenance | Risks |
|---|---|---|---|
| One image (API + built SPA), Docker Compose, SQLite volume | `docker compose up`; one volume to back up | One Dockerfile | None found |
| Three services: web, api, db (first round) | Three containers to update and keep in step | Three images | A DB major upgrade per user |
| Kubernetes | Far more than one host needs | High | Overkill |
| Native install | OS-specific steps | Per-distro docs | Not reproducible |

## Decision Outcome

Chosen option: "One image with Docker Compose", because it's the least a self-hoster can run.

### Consequences

* Good, because migrations run at container start (`alembic upgrade head`), so updating is `git pull && docker compose up --build -d`.
* Good, because the container runs as a non-root user and publishes on 127.0.0.1 only.
* Bad, because a failed migration stops startup. That's intended: back up first (docs/using/self-hosting.md).

## More Information

* Users build the image from source. A published image (GHCR) is a later decision.
* TLS and remote access are the user's reverse proxy's job, not ours.
