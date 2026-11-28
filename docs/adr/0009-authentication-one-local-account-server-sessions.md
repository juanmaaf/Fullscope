---
status: proposed
date: 2026-11-28
decision-makers: Juanma
---

# Authentication: one local account, server-side sessions

## Context and Problem Statement

Fullscope listens on localhost by default, but users may expose it through a reverse proxy. Its data is sensitive, so it needs its own sign-in, without any external identity provider.

## Considered Options

| Option | Fit | Maintenance | Risks |
|---|---|---|---|
| One local account (created on first run), Argon2id password hash, server-side session in an `HttpOnly`, `SameSite=Strict` cookie | Simple; sessions revocable; no tokens in JS | Small, ours | We own login rate limiting |
| JWT bearer tokens | Suits many clients | Revocation and storage problems in browsers | Tokens in JS storage (OWASP advises against) |
| No auth; rely on the reverse proxy | Least code | None | One misconfigured proxy exposes everything |

## Decision Outcome

Recommended option: "One local account, server-side sessions", because it's the simplest safe model for one browser client and keeps the first round's choice. Pending Juanma's decision.

### Consequences

* Good, because sessions are rows in SQLite and can be revoked at once.
* Bad, because multi-user households need more later (several accounts). Out of V1.

## More Information

* Carries the first round's session-based decision; adds the one-account and Argon2id details.
* API tokens for scripts are a later, separate decision.
* [OWASP Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).
