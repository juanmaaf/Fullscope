---
status: accepted
date: 2026-12-06
decision-makers: Juanma
---

# Importing bank and broker files: a profile per source, staged rows confirmed by the user

## Context and Problem Statement

How does Fullscope import bank and broker files, recognise rows it already has and the user's own transfers, and suggest categories? Decided in [#89](https://github.com/juanmaaf/Fullscope/issues/89): a monthly file import, reviewed before saving, with rules suggesting categories. First sources: CaixaBank (Excel, CSV), MyInvestor cash (Excel) and the broker's positions file, Revolut (CSV). No bank connections ([ADR-0008](0008-local-only-no-outbound-calls.md)). The files carry no movement IDs but do carry a running balance, and they differ in header row, row order and number format ([research](../product/research/2026-12-what-fullscope-should-be.md)).

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks |
|---|---|---|---|---|---|
| A. A parser profile per source; rows land in staging and become entries only when the user confirms | Each source's quirks handled in tested code; nothing unconfirmed reaches the statements | None | Medium: one small profile per source, a staging table | None | A bank that changes its layout breaks its profile until a release fixes it |
| B. A profile per source; rows become entries at once, marked "to review" (Firefly III, Actual) | Fewer tables | None | Low | None | Unconfirmed guesses show in statements; undoing a bad import deletes entries |
| C. Generic column mapping chosen by the user for each file | No code per source | The user maps columns and formats | Low | None | A wrong number format turns 1,004.19 into 1.00419; no account or header detection |
| D. Third-party importers (Beancount importers, ofxstatement plugins, Wealthfolio add-ons) | Reuses parsers (beancount-caixabank; myinvestor-importer-addon, a Wealthfolio add-on) | None | High: small third-party projects we can't fix | The framework's model | Staging, identity and transfer matching are still ours to build |

No option makes an outbound call.

## Decision Outcome

Chosen option: "A. A parser profile per source, staged rows confirmed by the user", because every first source needs its own header, order and number rules, and staging keeps guesses out of the statements until the user confirms them.

### Consequences

* Good, because a re-imported or overlapping file adds nothing, and every entry keeps the raw bank text it came from.
* Good, because each file's running balance checks the import before anything is saved.
* Bad, because each new bank needs code and fixtures.
* **Parsing:** [python-calamine](https://pypi.org/project/python-calamine/) (MIT; `.xls`, `.xlsx`, `.ods`; 0.10.0 has Python 3.14 wheels) reads spreadsheets; the standard library reads CSV (`utf-8-sig`, then `cp1252`). Whether calamine returns CaixaBank date cells as dates is untested; `xlrd` + `openpyxl` are the fallback. PDF is out.
* **A profile** per source is data plus a few small functions: how to find the header row (scan for known headers, not a fixed offset), row order, number and date format, the accounting date (operation date, [ADR-0015](0015-financial-model-hidden-double-entry-journal.md)), state filter (Revolut), and how the account is recognised. Amounts become `Decimal` through the profile's own rule; a numeric cell becomes `Decimal(str(x))` with an exactness check, so no float is stored ([ADR-0004](0004-sqlite-money-as-integer-minor-units.md)).
* **Staging:** an import batch holds its rows with the raw text (masked, see Privacy), which never changes afterwards, the parsed fields; its suggestion is worked out when shown (see Suggestions). Confirming a row turns it into an entry. Undo removes a batch's entries and balance records, with ADR-0017's confirmation in a closed month.
* **Identity:** a hash of the normalised (account, date, value date, label, extra text, amount, running balance), plus a counter for identical rows within one file. A second pass looks for (account, date, amount, label) matches in the overlap and shows conflicts instead of inserting. Nothing is deleted on a guess.
* **Balance check:** per day, the previous closing balance plus the day's amounts must equal one of that day's balances; a miss is shown on the batch. Confirming anyway is allowed; the gap is then flagged as in ADR-0015 and resolved as in [ADR-0017](0017-cash-reconciliation-and-closing-a-month.md). The file's last balance becomes a balance record; if the user already entered a different balance for that account and date, the import shows the conflict and the user chooses.
* **Own transfers:** an outflow on own account A pairs with an inflow on own account B of the same amount, dated 0 to 4 calendar days later (an estimate that covers a weekend and a holiday); a transfer label or the account holder's name as beneficiary is extra evidence. One to one, nearest date first, ties to the user. An unmatched leg waits for the next import instead of becoming income or expense; the user can pair it or categorise it by hand at any time.
* **Suggestions,** in this order, each shown with its source: the user's text rules (first match wins, visible order), then built-in label rules in code, then "same as last time", then none. The user's rules come first so they can override a built-in one ([#136](https://github.com/juanmaaf/Fullscope/issues/136)). Suggestions are worked out when the rows are read, not stored, so a new or changed rule applies to rows still in review. Rules are offered from corrections, never created silently; a manual choice beats a rule. Bizum rows always need review. No machine learning.
* **Investments:** broker rows map to [ADR-0018](0018-investments-value-and-cost-per-fund.md)'s templates; the positions file gives each fund's value as a balance record. Fund names map to accounts through aliases the user confirms once.
* **Privacy:** the uploaded file is discarded after parsing. IBAN and card numbers are masked to their last four digits before anything is stored or hashed, raw text included. The holder's name is stored once, as transfer-matching evidence. Errors name the row and column, never the content. Logs carry no row data. Test fixtures are generated fake files.

## More Information

* B lost because unconfirmed guesses would reach the statements. C lost because one wrong number format corrupts amounts silently. D lost because the existing importers are small projects tied to another model, and staging, identity and matching would still be ours.
* The positions file's columns, the CaixaBank CSV encoding and Bizum labels are checked against real exports when the importer is built; no real file or value is committed.
* Revisit the 0–4 day transfer window with real lags, and C as a fallback for unsupported banks (spreadsheet import, later).
