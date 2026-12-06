---
status: accepted
date: 2026-12-06
decision-makers: Juanma
---

# Rounding computed postings: round once, half away from zero, derive the rest by subtraction

## Context and Problem Statement

Most postings copy an exact amount from the user or a file. A few are computed: the cost removed by a redemption or switch ([ADR-0018](0018-investments-value-and-cost-per-fund.md)), and the legs that follow from it. A computed amount can have more digits than the currency's minor units, yet every entry must sum to zero per currency ([ADR-0015](0015-financial-model-hidden-double-entry-journal.md)) in integer minor units ([ADR-0004](0004-sqlite-money-as-integer-minor-units.md)). Where and how is it rounded? Today net worth converts exactly and rounds once per account, half away from zero (`backend/fullscope/networth/core.py`).

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks |
|---|---|---|---|---|---|
| A. Round each computed amount once, half away from zero; derive dependent legs by subtraction | Every entry sums to zero by construction; same mode as net worth today | None | Low: one function | None | Which leg is derived must be fixed per template |
| B. Round every leg on its own; post the residual to a rounding account | Each leg rounded the same way | None | Medium: a system account, residual entries | None | Cent residuals appear in statements and need explaining |
| C. As A, with half to even (banker's rounding) | Unbiased over many roundings | None | Low | None | Two modes in one app: net worth rounds half away from zero |
| D. Store sub-minor units, round only for display | No rounding in the journal | None | High: changes the storage rule | None | Breaks ADR-0004 |

No option makes an outbound call ([ADR-0008](0008-local-only-no-outbound-calls.md)).

## Decision Outcome

Chosen option: "A. Round each computed amount once, half away from zero", because entries then balance by construction, with no residual account, and the rounding mode matches the one net worth already uses.

### Consequences

* Good, because no entry can be off by a cent, and no rounding line appears in any statement.
* Good, because one rounding function serves the journal and net worth.
* Bad, because a long run of proportional removals can drift by cents from the broker's cost; ADR-0018's cost check catches it.
* **Exact inputs** (amounts typed by the user or read from a file) are never rounded. An input with more decimals than the currency has is rejected, naming the field or file row, as balance entry already does (`backend/fullscope/balances/core.py`).
* **Other cases need no rounding:** interest and its withholding arrive as separate rows, so both are exact inputs; a cross-currency entry's legs come from the files or the user, and any conversion is [#113](https://github.com/juanmaaf/Fullscope/issues/113)'s.
* **A computed amount** is calculated with `Decimal` and rounded once to the currency's minor units, half away from zero, before any cap: ADR-0018's cap at the current cost applies to the rounded figure.
* **Dependent legs** are derived by subtraction from exact or already-rounded amounts. A redemption's realised gain is proceeds − cost removed; a switch's carried gain is amount − cost moved.
* Every template names its one computed amount and its derived legs; the test cases for each are agreed before code.
* Translating into the base currency for statements is [#113](https://github.com/juanmaaf/Fullscope/issues/113); today's net worth rule stays.

## More Information

* B lost because residuals add lines that explain nothing to the user. C lost because two rounding modes in one app would surprise users comparing figures. D lost because it breaks ADR-0004.
* Python's `decimal` module provides `ROUND_HALF_UP`, which rounds half away from zero ([docs](https://docs.python.org/3/library/decimal.html#rounding-modes)).
* Revisit if a computation needs more than one rounded amount per entry.
