---
status: proposed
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

Recommended option: "A. Value and cost per fund", because it needs only what the user's files contain, and splits each fund's change into contributions and market as decided in #89. Pending Juanma's decision.

### Consequences

* Good, because every fund shows value, cost and unrealised gain, each traceable to entries.
* Good, because the broker's cost in each positions file checks Fullscope's cost.
* Bad, because realised gains are estimates, labelled "estimated, not a tax figure"; Spanish tax uses FIFO per unit (unverified).
* **One account per fund or pension plan**, under 250 or the pension line ([ADR-0016](0016-chart-of-accounts-and-categories.md)), with the valuation role. The ISIN and the latest units are stored on the account as reference data and never enter a calculation.
* **Cost** is what the user paid in and hasn't taken out: subscriptions add to it, redemptions and switches out remove part of it. The account's value is its latest balance; value minus cost is the unrealised gain in 133.
* **Values** are balance records: each positions file row gives the fund's market value, dated with the file's price date. The gap to the previous value goes to 133 (ADR-0015).
* **Subscription:** cash account → fund, for the amount paid. It adds that amount to cost.
* **Redemption:** fund → cash account, for the proceeds. The cost removed is the broker's average cost × the units redeemed when a positions file gives both; otherwise cost × proceeds / value before the redemption. Realised gain = proceeds − cost removed, moved from 133 to Realised gains (7632).
* **Switch:** fund A → fund B, for the amount switched, with no cash and no income statement effect. The cost moved follows the same rule as a redemption; the gain stays in 133.
* **Cost check:** when a positions file gives the broker's cost for a fund and it differs from Fullscope's, the fund is flagged. Accepting the broker's figure posts a correction between cost and 133; net worth doesn't change.
* Proportional cost needs the rounding rule of the rounding-per-posting ADR (extending [ADR-0004](0004-sqlite-money-as-integer-minor-units.md)); funds in another currency need the currency-translation ADR (extending [ADR-0010](0010-currencies-base-currency-with-user-entered-rates.md)). Both come before the code.
* Fund fees inside the price are part of the value; a fee charged separately is the Bank fees category.

## More Information

* B lost because the user's bank and broker cash files carry no units. C lost because lots need every purchase's units and price, and household tax figures are out of scope. D lost because it can't show contributions against market change.
* Positions file columns come from the owner's export of 2026-12-05; whether the broker's average cost is the tax cost after switches is unverified. The parser is [#101](https://github.com/juanmaaf/Fullscope/issues/101).
* Revisit if Fullscope ever reports realised gains for tax; that needs lots (C).
