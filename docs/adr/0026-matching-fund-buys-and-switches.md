---
status: accepted
date: 2026-12-27
decision-makers: Juanma
---

# Matching fund buys and switches: exact dates for buys, legs in added up per fund for switches

## Context and Problem Statement

[ADR-0025](0025-importing-fund-operations.md) set how switch legs are grouped before a real file had been checked. The counts are now in [#204](https://github.com/juanmaaf/Fullscope/issues/204): a sale arrives as many legs into one fund, sometimes on a later day, and in one family the two totals differ slightly. ADR-0025's rules would suggest neither of the file's two switches. The 4-day window planned for buys misses one whose cash row is 5 days away; in the 17 it matched, the cash row carries the buy's own two dates. To decide: which buys and switches the import suggests, and which date a buy takes.

This ADR replaces only ADR-0025's **Grouping** rule and the buy part of its **Dates** rule, and the 4-day window for matching buys planned in #204. The rest of ADR-0025 stands.

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks |
|---|---|---|---|---|---|
| A. Exact dates for buys; legs in added up per fund and day, with one rule per switch family | Suggests both switches in the file | None | Low: one sum, two rules | None | The limits (10 days, 1%) come from one file |
| B. Keep ADR-0025's rules; the user groups the rest by hand | Suggests neither switch | None | None | None | Up to 20 legs to group by hand for one switch |
| C. Match by total only, within a wide tolerance, for both families | Suggests both switches | None | Low: one rule | None | Unrelated sales and legs of similar size match, or tie |

No option makes an outbound call ([ADR-0008](0008-local-only-no-outbound-calls.md)).

## Decision Outcome

Chosen option: "A. Exact dates for buys; legs in added up per fund and day", because it fits the real file and each limit is only as wide as its family needs.

### Consequences

* Good, because many legs become one switch entry to confirm.
* Good, because buys follow [ADR-0015](0015-financial-model-hidden-double-entry-journal.md)'s operation date again, with no exception.
* Bad, because 10 days is a guess: too long causes ties, too short leaves switches to the user.
* Bad, because accepting 1% leaves the new fund's book value slightly off until its next value is recorded.
* Bad, because a `TRASPASO` entry takes the sale's date for both funds, and the units can arrive up to 10 days later. A value of the new fund recorded in between doesn't include them, so it shows a loss, and net worth is too low, until its next value.
* **Buys:** a buy matches a cash row with the same amount out, dated on the buy's operation date, with the settlement date as its value date. The fund name only breaks ties. The entry takes the operation date, with or without a cash row.
* **`TRASPASO` family:** the legs in are added up per fund and operation date. The total is paired with a sale of exactly that amount, from another fund, 0 to 10 days earlier.
* **`SWITCH` family:** the legs in are added up the same way, and paired with a sale from another fund on the same operation date. The totals may differ by up to 1% of the sale. The entry uses the sale's amount and the review shows the difference, which becomes part of the new fund's unrealised gain at its next value.
* **One entry per pair of funds:** legs added up into one fund need no cost shares.
* **Only a single possible reading is suggested.** Ties stay with the user, and nothing searches for combinations that happen to add up.
* **One sale into several funds, and several sales into one fund,** are not suggested: a suggestion pairs one sale with one fund's total. The user groups them by hand, with ADR-0025's switch per destination (and its cost shares) or per source.

## More Information

* B lost because it leaves both of the file's switches to the user. C lost because the `TRASPASO` totals match to the cent, so a tolerance there only adds wrong matches.
* The evidence is one file with two switches. A longer export is checked before the switch matching is built.
* Not verified: whether order numbers stay the same between two exports.
* 2026-12-28: a buy also matches a transfer typed by hand, without a cash row, as decided in [#204](https://github.com/juanmaaf/Fullscope/issues/204#issuecomment-8132659848).
* Revisit the 10 days and the 1% if real files give ties or leave switches without a suggestion.
