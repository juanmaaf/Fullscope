---
status: accepted
date: 2026-12-06
decision-makers: Juanma
---

# Investments: value and cost per fund, values from the broker's positions file

## Context and Problem Statement

How are funds and pension plans recorded and valued, and what happens on a redemption or a switch? Decided in [#89](https://github.com/juanmaaf/Fullscope/issues/89): value plus contributions per fund, no price feeds ([ADR-0008](0008-local-only-no-outbound-calls.md)), values from the broker's positions file (per fund: ISIN, units, average cost, price and its date, market value). Unrealised gains go to equity (133) and move to the income statement when realised ([ADR-0015](0015-financial-model-hidden-double-entry-journal.md)). Spanish fund switches (traspasos) defer tax and never touch cash ([CNMV](https://cnmv.es/DocPortal/Publicaciones/Fichas/FICHA_FI_05.PDF)).

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks |
|---|---|---|---|---|---|
| A. Value and cost per fund; units and ISIN as reference data | Matches the positions file and the spreadsheets users keep (contributions against value) | None | Low: one account per fund, three templates | None | Realised gains are estimates, not tax figures |
| B. Units × price (holdings, as Ghostfolio and Portfolio Performance do) | Exact values between files | None | Medium: every movement needs units and a price | None | Bank and broker cash files carry no units, so most movements can't be recorded |
| C. Lots with FIFO (Beancount, GnuCash) | Tax-exact realised gains | None | High: lot matching, every purchase's units and price | None | Heavy for a household; needs the full purchase history |
| D. Value only (today) | Simple | None | None | None | Can't split growth into contributions and market, which #89 requires |

No option makes an outbound call.

## Decision Outcome

Chosen option: "A. Value and cost per fund", because it needs only what the user's files contain, and splits each fund's change into contributions and market as decided in #89.

### Consequences

* Good, because every fund shows value, cost and unrealised gain, each traceable to entries.
* Good, because the broker's cost in each positions file checks Fullscope's cost.
* Bad, because realised gains are estimates, labelled "estimated, not a tax figure"; Spanish tax uses FIFO per unit (unverified).
* **One account per fund or pension plan**, under 250 or the pension line ([ADR-0016](0016-chart-of-accounts-and-categories.md)), with the valuation role. The ISIN and the latest units are stored on the account as reference data and never enter a calculation.
* **Unrealised gains (133) have one sub-account per fund.** A fund's cost is its balance minus its 133 sub-account, so value, cost and gain are all read from postings.
* **Values** are balance records: each positions file row gives the fund's market value, dated with that row's price date. The gap to the previous value goes to the fund's 133 sub-account (ADR-0015).
* **Subscription:** cash account → fund, for the amount paid. Cost rises by that amount.
* **Cost removed** by a redemption or switch out = cost × amount / book value just before it (the latest value plus postings since), never more than the current cost. A movement marked as the whole holding removes all the cost.
* **Redemption:** fund → cash account, for the proceeds; and the realised gain (proceeds − cost removed) moves from the fund's 133 sub-account to Realised gains (7632).
* **Switch:** fund A → fund B, for the amount switched; and the gain carried (amount − cost moved) moves from A's 133 sub-account to B's. No cash and no income statement effect.
* **Fees:** a fee inside the price is part of the value. A fee taken by redeeming units is a redemption whose proceeds go to the Bank fees category. A fee charged in cash is the Bank fees category.
* **Cost check:** when a positions file gives the broker's cost for a fund and it differs from Fullscope's, the fund is flagged. Accepting the broker's figure posts the difference between the fund's 133 sub-account and Unexplained changes; net worth doesn't change.
* Proportional cost needs the rounding rule of the rounding-per-posting ADR (extending [ADR-0004](0004-sqlite-money-as-integer-minor-units.md)); funds in another currency need the currency-translation ADR (extending [ADR-0010](0010-currencies-base-currency-with-user-entered-rates.md)). Both come before the code.

## More Information

* B lost because the user's bank and broker cash files carry no units. C lost because lots need every purchase's units and price, and household tax figures are out of scope. D lost because it can't show contributions against market change.
* Positions file columns come from the owner's export of 2026-12-05; whether the broker's cost is the tax cost after switches is unverified. The parser is [#101](https://github.com/juanmaaf/Fullscope/issues/101).
* Revisit if Fullscope ever reports realised gains for tax; that needs lots (C).
