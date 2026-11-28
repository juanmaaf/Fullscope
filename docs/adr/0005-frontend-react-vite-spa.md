---
status: accepted
date: 2026-11-28
decision-makers: Juanma
---

# Frontend: React + Vite SPA, TypeScript, Tailwind CSS v4

## Context and Problem Statement

The UI is interactive and chart-heavy, and talks only to the API. The backend serves the built files, so the frontend must be static.

## Considered Options

| Option | Fit | Maintenance | Risks |
|---|---|---|---|
| React + Vite SPA, TypeScript, pnpm, Tailwind v4 | Static build the backend can serve; largest chart ecosystem | The maintainer's daily stack | None found |
| Server-rendered templates (Jinja + htmx) | No JS build | Weak for interactive charts | Rewrites later |
| Svelte / Vue SPA | Same shape as React | New framework to review | Smaller ecosystem |

## Decision Outcome

Chosen option: "React + Vite SPA", because it builds to static files and matches what the maintainer already reviews.

### Consequences

* Good, because development uses Vite with `/api` proxied to the backend; production is one origin, so no CORS.
* Bad, because there's a JS toolchain. Contained in `frontend/`.

## More Information

* pnpm with install scripts off and a 1-day minimum release age (`frontend/pnpm-workspace.yaml`).
* A typed API client from the OpenAPI schema and a router come with the first feature that needs them.
