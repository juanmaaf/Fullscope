---
status: proposed
date: 2026-12-07
decision-makers: Juanma
---

# Budgets: monthly limits on expense categories or PGC parents, valid until changed

## Context and Problem Statement

The vision asks "did I stay within my budget?", and budgets are allowed only where they help the user understand the picture ([vision](../product/vision.md)). Expenses are postings to categories under PGC 6 parents ([ADR-0016](0016-chart-of-accounts-and-categories.md)), and the monthly income statement already totals them. To decide: what a limit is set on, for which period, whether unspent money carries over, and how spending is measured.

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks |
|---|---|---|---|---|---|
| A. A grid: a limit per category for every month, typed in each cell (GnuCash, [guide](https://code.gnucash.org/docs/C/gnucash-guide/budget_creation1.html)) | Any limit in any month | Fill a row per category every month, or copy forward | Low | None | Months without figures look like no budget |
| B. A monthly limit per expense category or per PGC 6 parent, valid from a month until changed; no rollover (Fava's `budget` directive, [help](https://fava.pythonanywhere.com/example-with-budgets/help/budgets); HomeBank's "same each month", [help](https://gethomebank.org/help/dlg-bud1.html)) | Set once, change when life changes; a parent covers a group of categories | Set a few limits once | Low: one table, totals over the statement's rows | None | A yearly bill (insurance) breaks the month it lands in |
| C. Envelope budgeting: every euro of income assigned to a category, balances roll over (Actual's default, [docs](https://actualbudget.org/docs/getting-started/envelope-budgeting)) | Strong spending control | Assign income every month | High: a second ledger of assigned money beside the journal | None | Makes budgeting the centre, while the vision says Fullscope is "not primarily a budgeting application" |
| D. As B, plus rollover of what's left or overspent (Firefly III's auto-budget "rollover", [docs](https://docs.firefly-iii.org/how-to/firefly-iii/finances/budgets/)) | Smooths uneven months | As B | Medium: a carried amount per month, changed by every late edit | None | Editing an old month moves every later month's figure |

No option makes an outbound call ([ADR-0008](0008-local-only-no-outbound-calls.md)).

## Decision Outcome

Recommended option: "B. Monthly limits on expense categories or PGC parents, valid until changed", because it is a few limits set once, and spending is the figure the income statement already shows, so every bar is traceable to its postings. Pending Juanma's decision.

### Consequences

* Good, because spending comes from the income statement's rows for that month: a parent's spending is its line, a category's is the sum of its rows within that line. Postings are net of refunds, in the base currency as [ADR-0021](0021-currency-translation-in-statements.md) translates them. One calculation, two views.
* Good, because a limit is integer minor units in the base currency ([ADR-0004](0004-sqlite-money-as-integer-minor-units.md)), dated by month: the limit for a month is the latest one set on or before it. Removing a limit from a month on is a dated entry too.
* Good, because a parent's limit and its categories' limits are separate bars over the same postings; nothing is counted twice in a total, because budgets show no grand total.
* Good, because the page shows each limit as a bar of spent against limit, with a pace marker for the current month (the day's share of the month); no rollover.
* Bad, because yearly or quarterly bills overshoot their month. Such a bill can sit in its own category with no limit.
* Bad, because cash spending lands in the month of the later wallet count, so the cash bar is only right in months with a count.
* Bad, because spending not yet categorised (flags, gaps; [ADR-0017](0017-cash-reconciliation-and-closing-a-month.md)) is missing from the bars until it is resolved.

## More Information

* Expense categories, PGC 6 parents and cash spending (629.EF, a wallet's spending from its cash count, [ADR-0017](0017-cash-reconciliation-and-closing-a-month.md)) take a limit. Income tax withheld (6300) and vehicle depreciation (681, [ADR-0022](0022-vehicle-depreciation-from-recorded-values.md)) don't: the user can't spend less of them in a month.
* A lost because it asks for a figure in every cell for what rarely changes. C lost because a second ledger of assigned money duplicates the journal and puts budgeting at the centre. D lost because rollover makes a month's figure depend on every earlier month.
* Revisit if yearly bills need a yearly limit (Fava supports yearly intervals), or if users ask for rollover.
