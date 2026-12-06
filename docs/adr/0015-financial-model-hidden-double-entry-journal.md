---
status: accepted
date: 2026-12-05
decision-makers: Juanma
---

# Financial model: a hidden double-entry journal, with balances as checkpoints

## Context and Problem Statement

Fullscope now records every income and expense and derives four statements: balance sheet, income statement, changes in net worth and cash flow ([vision](../product/vision.md), [research](../product/research/2026-12-what-fullscope-should-be.md)). Today it stores only dated balances, and net worth on a date is each account's latest balance on or before it ([ADR-0004](0004-sqlite-money-as-integer-minor-units.md), [ADR-0010](0010-currencies-base-currency-with-user-entered-rates.md)). How should Fullscope store movements so that it can derive the statements, and so that upgrading leaves every past net worth figure unchanged?

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks |
|---|---|---|---|---|---|
| A. Balances plus optional flows that never change a balance | Explains contributions vs market change; no income statement or cash flow | None | Low: one table | None | Can't deliver the decided statements |
| B. Hidden double-entry journal: entries whose postings sum to zero; balances become end-of-day checkpoints; gaps between them become adjustments computed on read | All four statements from one source; integrity check built in; how GnuCash, Firefly III and Beancount work | None: the migration only adds tables | Medium: entries, postings, adjustment rules | None: standard model, exportable | Adjustments must reproduce today's net worth exactly; needs golden tests |
| C. Single-entry transactions with categories and transfer pairs | Income statement and budgets; how Actual and Sure work | None | Medium | None | No equity statement or cash flow without rebuilding postings; a balance and its transactions can disagree with no rule to settle it |
| D. A plain-text ledger file (Beancount, hledger) as storage | Proven model; tools exist | A second store next to SQLite | High: parse and write a text format from the API | The ledger tool's syntax | Two sources of truth; concurrent edits; slow queries for the UI |

No option makes an outbound call ([ADR-0008](0008-local-only-no-outbound-calls.md)).

## Decision Outcome

Chosen option: "B. Hidden double-entry journal", because it is the only option that derives all four statements from one source while keeping every existing balance as a check, so upgrading adds tables and changes no figure.

### Consequences

* Good, because every statement line is a filter over postings, and every figure opens to the entries behind it (vision: explainable).
* Good, because a stored balance stays the user's statement of what an account held, and a bank file's running balance checks the import.
* Bad, because the model is more complex than balances alone, and the net worth code moves onto the journal.
* An **entry** has one date (the operation date; a bank's value date is kept as metadata), a template (payroll, card purchase, transfer, fund switch, revaluation, cash count…) and two or more **postings** in integer minor units. Postings in each currency sum to zero. An entry across currencies (a EUR → USD transfer, a USD fund bought from EUR) also posts to an exchange account per currency, as GnuCash's trading accounts do ([GnuCash](https://www.gnucash.org/docs/v5/C/gnucash-guide/currency_trading_accts.html)), so each currency still sums to zero exactly; the currency-translation ADR settles the rate and how exchange gains show before such entries ship.
* A **balance** record means the account's balance at the end of its date: every posting dated that day counts before it. Today's rule, "the latest balance on or before a date", includes that day's balance, so it already means this.
* Between two balances, the difference not explained by postings becomes an **adjustment computed on read, never stored**. The first matching row wins:

  | Case | Adjustment against |
  |---|---|
  | First balance of an account | Opening net worth |
  | The account has no posting yet on or before the later balance (history before its first entry) | Unexplained changes, an equity line |
  | Wallet: physical cash only, a role set by the chart ([#100](https://github.com/juanmaaf/Fullscope/issues/100)) | Cash spending |
  | Valuation account (fund, pension, property, vehicle) | Unrealised gains (equity) |
  | Any other account (bank, broker cash, loan) whose postings don't add up | None: flagged for the user ([#102](https://github.com/juanmaaf/Fullscope/issues/102)) |

* Unrealised gains go to equity and move to the income statement when realised; salary is booked net; withholdings are an expense. These were decided in [#89](https://github.com/juanmaaf/Fullscope/issues/89); the accounts that carry them are the chart decision ([#100](https://github.com/juanmaaf/Fullscope/issues/100)).
* The upgrade test before any merge: for every account, every balance date, and the days between and after, the journal's net worth equals today's `networth` result to the integer.
* Users who never record a movement keep a working net worth tracker; their history shows as opening and unexplained changes.
* The export format moves to version 2 (entries and postings); importing version 1 still works.
* Rounding per posting (round once, derive the last leg by subtraction) and currency translation in statements extend ADR-0004 and ADR-0010; each gets its own ADR with its tests before code.
* Money calculations: test cases are agreed before code.

## More Information

* A lost because it can't produce an income statement, which is now the core. C lost because it needs a second model for the equity statement and the cash flow. D lost because a text file next to SQLite is a second source of truth.
* Checkpoints with derived gaps follow Beancount's `balance` and `pad` ([syntax](https://beancount.github.io/docs/beancount_language_syntax/)), with two changes: the gap is computed when read rather than written into the journal, and its counter-account depends on the account's role. Storing the gaps would create a second source of truth: Maybe Finance's balance cache cost it "data consistency" ([v0.6.0 notes](https://github.com/maybe-finance/maybe/releases/tag/v0.6.0)), and Sure "cannot distinguish a sync-created waypoint from a genuine user reconciliation" ([balance anchors](https://github.com/we-promise/sure/blob/main/docs/hosting/balance-anchors.md)).
* Comparable apps: [GnuCash](https://code.gnucash.org/docs/C/gnucash-guide/rpt_standardrpts.html) and [Firefly III](https://docs.firefly-iii.org/) use double entry and show it to the user; [Actual](https://actualbudget.org/docs/reports/) uses single entry and has no balance sheet or income statement.
* The flag and gains rows apply from an account's first posting, not only to gaps that contain postings. On a bank account a forgotten import is flagged; on a valuation account a forgotten contribution counts as gains until the positions file's cost check ([#103](https://github.com/juanmaaf/Fullscope/issues/103)) shows the mismatch. Users who record movements only now and then get flags; that cost is accepted.
* Revisit if derived adjustments prove too slow for long histories. Caching them would need its own ADR and an invalidation rule.
