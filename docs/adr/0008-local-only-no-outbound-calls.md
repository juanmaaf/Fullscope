---
status: accepted
date: 2026-11-28
decision-makers: Juanma
---

# Local only: no telemetry, no outbound calls, nothing hosted by us

## Context and Problem Statement

Fullscope holds a person's whole financial picture. Users must be able to trust that it never leaves their machine.

## Considered Options

| Option | Fit | Risks |
|---|---|---|
| No outbound calls by default; any future integration is opt-in, per feature, and documented | Matches "user-controlled" in the vision | Features like price feeds need explicit opt-in |
| Anonymous telemetry, opt-out | Usage insight | Breaks trust; needs a server we'd host |
| A hosted version | Easier onboarding | We'd hold users' financial data |

## Decision Outcome

Chosen option: "No outbound calls by default", because the product's promise is that the user's data stays with the user.

### Consequences

* Good, because Fullscope works offline and nobody runs a server for it but the user.
* Bad, because no update notifications; users follow releases on GitHub.
* No external fonts, CDNs, analytics or error trackers in the SPA; everything is bundled.

## More Information

* A feature that calls out (exchange rates, prices, bank sync) needs its own ADR, an off-by-default setting, and a line in docs/using/self-hosting.md.
* GitHub hosts only the code and CI, never user data.
