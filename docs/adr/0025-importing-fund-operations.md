---
status: accepted
date: 2026-12-23
decision-makers: Juanma
---

# Importing fund operations: order number as identity, their own staging table, switches grouped only when unambiguous

Partly superseded: [ADR-0026](0026-matching-fund-buys-and-switches.md) replaces the **Grouping** rule and the buy part of the **Dates** rule.

## Context and Problem Statement

The Inversis funds operations file ([#204](https://github.com/juanmaaf/Fullscope/issues/204)) lists buys and switch legs. [ADR-0019](0019-importing-bank-and-broker-files.md) covers cash files: rows with a running balance and no movement ID. These rows have an order number, a fund, units and a price, and no balance. [ADR-0018](0018-investments-value-and-cost-per-fund.md) defines a switch from one fund to one other, but the file lists each leg on its own row, and one sale may go into several funds. To decide: where the rows are staged, what identifies them, how legs become switches, how cost is shared, and which date an entry takes.

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks |
|---|---|---|---|---|---|
| A. A `fund_row` table for the file's columns, and a link table from rows to entries | Every column has a place; one row can link to several entries | None: a migration that only adds tables | Medium: undo and export cover two kinds of row | None | An entry can be linked from both kinds of row, so undo must check both |
| B. Add nullable columns to `import_row` | One table | None: a migration of existing rows | Medium: every cash query must leave out fund rows | None | Cash matching or balance checks could read a fund row; one entry per row is not enough |
| C. No staging: match the file and create the entries at once | Least code | None | Low | None | Guesses reach the statements, which ADR-0019 rejected |

No option makes an outbound call ([ADR-0008](0008-local-only-no-outbound-calls.md)).

## Decision Outcome

Chosen option: "A. A `fund_row` table and a link table", because fund rows never mix with cash rows, and one row can link to several entries.

### Consequences

* Good, because existing tables, rows and figures don't change.
* Good, because a suggestion appears only when the file allows a single reading.
* Bad, because legs without a clear partner are left to the user.
* Bad, because editing or deleting one entry of a split switch recomputes or reopens only that one, so its cost shares can then be off by a cent.
* **Identity:** the order number, unique across every fund operations import, whatever the account: a switch never touches cash, so the same file under another account must add nothing. Same number and same content: already imported. Same number and other content: listed as changed, not inserted. A number repeated in one file: the file is refused.
* **Two families, never mixed in a suggestion:** `REEMB.POR TRASPASO I` with `SUSCR.POR TRASPASO I`, and `BAJA IIC SWITCH` with `ALTA IIC SWITCH`.
* **Grouping:** a group is suggested only when it is the only possible one, its funds differ, and the total out equals the total in to the cent. First, one leg out and one leg in on the same operation or settlement date. Otherwise, all the family's remaining legs on one operation date, if one side has a single leg. Nothing searches for combinations that happen to add up.
* **One entry per pair of funds:** one leg out and several in are one switch per destination; several out and one in are one switch per source. The user splits several-to-several into groups by hand.
* **Cost shares:** the cost removed from the sold fund is computed and rounded once ([ADR-0020](0020-rounding-computed-postings.md)), then shared by amount among the legs in, in order-number order: round the running total and take differences. The shares always add up to the cost removed, and none is negative.
* **A leg without a partner** stays open. The user can pick the other fund, skip it or wait for another file. It never becomes a buy, income or a gain on its own.
* **Dates:** a switch takes the operation date of its leg out, for both funds. A buy takes its cash row's date, or the settlement date if there is none, so the cash balance still adds up. For buys this is an exception to [ADR-0015](0015-financial-model-hidden-double-entry-journal.md)'s operation date.

## More Information

* B lost because every cash query would need to leave fund rows out, and a row there links to one entry only. C lost because ADR-0019 already rejected unconfirmed entries.
* Not verified: what the `ALTA IIC SWITCH` legs without a `BAJA IIC SWITCH` are (one sale into several funds, or a sale outside the file's dates), whether order numbers stay the same between two exports, and whether the two sides of a switch match to the cent. Counts from a real file are checked before the matching is built.
* Revisit the grouping rule if real files leave most legs without a suggestion.
