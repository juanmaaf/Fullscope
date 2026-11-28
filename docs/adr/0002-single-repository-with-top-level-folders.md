---
status: accepted
date: 2026-11-28
decision-makers: Juanma
---

# Single repository with top-level folders per component

## Context and Problem Statement

Fullscope has a backend, a frontend, packaging and docs, maintained by one person. Where does each live?

## Considered Options

| Option | Fit | Maintenance | Risks |
|---|---|---|---|
| One repo, top-level `backend/`, `frontend/`, `docs/` | One PR changes API and UI together | Each folder keeps its own tooling (uv, pnpm) | None found |
| One repo, JS workspace (`apps/api`, `apps/web`) | Made sense with two TypeScript apps | A workspace for one JS package is overhead | None now that the backend is Python |
| Separate repos | Independent releases | Cross-repo PRs, version pinning | Drift between API and UI |

## Decision Outcome

Chosen option: "One repo, top-level folders", because one PR can change both sides and each folder uses its own ecosystem's tools.

### Consequences

* Good, because the root stays small: `Dockerfile`, `compose.yaml`, project docs.
* Bad, because CI runs every check on every PR. Fine while the repo is small; filter by folder when it gets slow.

## More Information

* Layout: `backend/`, `frontend/`, `docs/`, `.github/`. Nothing component-specific at the root except the image build.
* The repo holds only the product: maintainer tooling and notes stay local.
