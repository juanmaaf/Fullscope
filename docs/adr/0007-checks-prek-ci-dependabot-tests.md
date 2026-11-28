---
status: accepted
date: 2026-11-28
decision-makers: Juanma
---

# Checks: prek at commit, the same in CI, Dependabot, tests

## Context and Problem Statement

Most code is AI-written and one person reviews it. Mistakes must be caught by machines before review.

## Considered Options

| Option | Fit | Maintenance | Risks |
|---|---|---|---|
| prek hooks on staged files, the same checks in GitHub Actions, Dependabot grouped with a cooldown, pytest + Vitest | Fast local feedback, CI as the gate | Same setup as the maintainer's other project | None found |
| CI only | Simpler | Slower feedback | Secrets reach a commit before CI sees them |
| Renovate | More flexible | One more config language | Overkill for two ecosystems |

## Decision Outcome

Chosen option: "prek, the same checks in CI, Dependabot, pytest + Vitest", because secrets are caught before commit and CI repeats everything.

### Consequences

* Good, because every PR runs: Betterleaks, zizmor, pip-audit, pnpm audit, ruff, pyright (strict), import-linter, pytest (warnings are errors), ESLint (no warnings), tsc, Vitest, and a container smoke test.
* Good, because tests use real SQLite, the production engine.
* Bad, because GitHub Free has no branch protection on private repos: review and CI discipline are the gate.

## More Information

* Workflow: `.github/workflows/ci.yml`. Dependabot: `.github/dependabot.yml` (app weekly, infra monthly, majors in their own PR, 7-day cooldown).
* Money calculations are written tests first; no coverage gate.
