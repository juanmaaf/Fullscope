---
status: accepted
date: 2026-11-28
decision-makers: Juanma
---

# Backend: Python, FastAPI, SQLAlchemy 2, a REST API

## Context and Problem Statement

The backend owns the financial model and every calculation; the frontend only presents it. It's built mostly by an AI assistant and reviewed by one developer, who already maintains a FastAPI + SQLAlchemy app. The first round picked NestJS + Drizzle; nothing was built on it beyond a stub.

## Considered Options

| Option | Fit | Maintenance | Lock-in | Risks |
|---|---|---|---|---|
| Python 3.14, FastAPI, SQLAlchemy 2, Alembic, uv | Typed API with OpenAPI for free; `Decimal` in the standard library; strong for later analysis | The stack the maintainer reviews every day | Low | A second language next to the TS frontend |
| NestJS + Drizzle (first round) | One language end to end | A second backend stack to learn and keep current | Low | Decorator-heavy; Drizzle is pre-1.0 |
| Next.js (integrated) | Fewer moving parts | Model and presentation in one app | Medium (framework conventions) | Blurs the backend-owns-the-model boundary |
| Django | Auth, sessions and admin included | Larger framework | Medium | Its ORM and templates pull the other way from an SPA |
| Rails, Laravel | Mature monoliths | New language for the maintainer | Medium | Same boundary issue as Next.js |

## Decision Outcome

Chosen option: "Python, FastAPI, SQLAlchemy 2", because it's the stack the maintainer already reviews, and it keeps a clear API boundary.

### Consequences

* Good, because the OpenAPI schema can generate a typed frontend client.
* Good, because Python suits the planned analysis (Record → Observe → Understand → Plan).
* Bad, because there are two ecosystems (uv and pnpm). Accepted: each is isolated in its own folder.

## More Information

* REST under `/api`, JSON. Same reasons as the first round: one web client, no need for GraphQL or tRPC.
* Code by feature: `fullscope/<feature>/` with `routes`, `service`, `models` and `core` (pure logic, no SQLAlchemy or FastAPI), enforced by import-linter (`backend/pyproject.toml`).
* Supersedes the first round's NestJS, REST and Drizzle decisions.
