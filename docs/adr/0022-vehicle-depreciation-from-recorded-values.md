---
status: proposed
date: 2026-12-07
decision-makers: Juanma
---

# Vehicle depreciation: a vehicle's recorded values, their fall as an expense

## Context and Problem Statement

A car is an "Other asset" today (219, a valuation account). A fall in its value goes to equity 133, like a fund's, so the income statement ([#163](https://github.com/juanmaaf/Fullscope/issues/163)) never shows what the car costs. The PGC has 218 for vehicles and 681 for depreciation, and [ADR-0016](0016-chart-of-accounts-and-categories.md) already lists 218. To decide: where the value comes from, what a rise does, and how an existing car moves to the new type.

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks |
|---|---|---|---|---|---|
| A. As today: changes go to 133 | No expense: the statement misses the car's cost | None | None | None | Fails #164's goal |
| B. Vehicle type on 218; the value the user records, as today; each fall between two values is depreciation (681), a rise lowers it | One rule, like a wallet's cash spending (#160), but from the first value on; computed on read, nothing stored | Record the car's value now and then | Low: a variant of the gaps code without its first-posting skip | None | Depreciation is as good as the values recorded |
| C. As B, but a rise goes to 133 and only falls to 681 | Keeps a rare rise (a classic car) out of expenses | Same as B | Low, plus a split by sign | None | A fall after a rise counts in full as depreciation; the statement's figures depend on order |
| D. Schedule: purchase price, residual value and useful life, straight-line, monthly 681 | The textbook method; no values to record | Enter three figures per car | Medium: a schedule to store, edit and end on sale | None | Value comes from the schedule, not from the market; recorded values would disagree |
| E. Manual: a depreciation entry template the user posts (GnuCash's way, [guide](https://www.gnucash.org/docs/v5/C/gnucash-guide/chapter_dep.html)) | Full control | An entry per period | Low | None | Easy to forget; the gap still lands in 133 when forgotten |

No option makes an outbound call ([ADR-0008](0008-local-only-no-outbound-calls.md)).

What B and C change in accepted ADRs (superseded for 218 only):

* [ADR-0015](0015-financial-model-hidden-double-entry-journal.md): vehicles leave the valuation row (133) for a new depreciation row, and its second row ("no posting yet: unexplained changes") doesn't apply to them. A car usually has no entries, so that row would swallow every fall. For a vehicle, the first value is opening net worth and every later change is depreciation.
* [ADR-0016](0016-chart-of-accounts-and-categories.md): 218 gets the role "Depreciation" instead of "Valuation", and 681 Vehicle depreciation joins the system accounts ADR-0015 posts to on its own, never an editable category.

In both, depreciation is dated on the later value (as [ADR-0021](0021-currency-translation-in-statements.md) dates computed adjustments), so a period between two values counts in the later value's month.

## Decision Outcome

Recommended option: "B. Vehicle type on 218, recorded values, falls as depreciation", because it keeps today's way of recording a car, reuses the wallet's computed-on-read rule, and makes the statement show what the car cost with no schedule to maintain. Pending Juanma's decision.

### Consequences

* Good, because net worth never changes: depreciation is derived from the same balances.
* Good, because an "Other asset" car becomes a vehicle by editing its type, and its past falls turn into depreciation; editing it back restores 133.
* Good, because the statement gets a "Vehicle depreciation" line (681) with the periods behind it.
* Bad, because a car valued once a year shows a year's depreciation in a single month.
* Bad, because a rise (rare) lowers depreciation instead of showing as a gain.

## More Information

* A lost because it doesn't answer #164. C lost because splitting by sign makes a fall after a rise depend on order, for a case most users never have. D lost because it stores a schedule and computes a value that disagrees with what the user records; it could come later as a way to fill in values. E lost because a forgotten entry silently moves the cost back to equity.
* A sale is outside this decision: today it is a transfer from the vehicle and a last value of zero; the difference from the sale price would count as depreciation.
* Revisit if users ask for a schedule (D) or for gains on classic cars (C).
