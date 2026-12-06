---
status: proposed
date: 2026-12-06
decision-makers: Juanma
---

# Chart of accounts: fixed PGC system accounts, editable categories under PGC parents

## Context and Problem Statement

The journal ([ADR-0015](0015-financial-model-hidden-double-entry-journal.md)) posts to accounts, and every statement line is a filter over them. Which accounts and categories does Fullscope ship, how do they map to Spain's Plan General de Contabilidad (PGC), and what can the user change without breaking a statement? Decided in [#89](https://github.com/juanmaaf/Fullscope/issues/89): PGC-inspired default categories (groups 6 and 7), editable; PGC codes shown when viewing an entry, optional elsewhere; pension plans on their own long-term line.

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks |
|---|---|---|---|---|---|
| a. Free category tree, no codes (Actual: categories in groups, [docs](https://actualbudget.org/docs/budgeting/categories/)) | Easy to edit; no PGC, so no income statement lines to derive | None | Low | None | A category can't say which statement line it feeds |
| b. Fixed PGC-coded chart, no user categories | Statements always correct | None | Low | None | Users must pick PGC accounts ("629") instead of "Groceries"; fails "plain labels first" |
| c. Fixed system accounts (groups 1–5) with PGC codes, plus editable categories, each under a PGC 6/7 parent | Plain names for the user; the parent decides the statement line | None | Medium: a seed list, translations, merge | None | The default list needs care; a wrong parent puts a category on the wrong line |
| d. Fully editable account tree with types (GnuCash, [reports](https://code.gnucash.org/docs/C/gnucash-guide/rpt_standardrpts.html)) | Maximum freedom | None | High: every statement must handle any tree | None | Editing the tree can break statements and the roles ADR-0015 relies on; GnuCash's Spanish templates carry no PGC codes ([research](../research/2026-12-what-fullscope-should-be.md)) |

No option makes an outbound call ([ADR-0008](0008-local-only-no-outbound-calls.md)).

## Decision Outcome

Recommended option: "c. Fixed system accounts plus editable categories under PGC parents", because it gives users plain category names while every statement line stays a fixed filter over PGC codes, so no edit can break a statement. Pending Juanma's decision.

### Consequences

* Good, because statements, roles and the upgrade test depend only on the fixed system accounts.
* Good, because users rename, add, hide and merge categories freely.
* Bad, because the default categories and their parents must be chosen carefully once.
* **System accounts** are fixed: code (PGC where one fits; codes marked "plan" below are chosen in the implementation plan), kind (asset, liability, equity, income, expense), statement line and role. Their names are translated in the frontend ([ADR-0011](0011-frontend-i18n-with-react-i18next.md)); users can't rename or delete them. Names follow the PGC 2025 edition with a household meaning, which the PGC allows because its chart is not binding ([RD 1514/2007](https://www.boe.es/buscar/act.php?id=BOE-A-2007-19884)).
* **The user's own accounts** (each bank, fund, home, loan, person) sit under one system account, which sets their role for ADR-0015's adjustments. Upgrading maps today's types without changing any figure:

  | Today's type | System account | Role |
  |---|---|---|
  | `cash` | 572 Bank and broker cash | Flagged when gaps don't add up |
  | (new) | 570 Wallet | Wallet (cash spending) |
  | `investment` | 250 Funds, shares and ETFs | Valuation |
  | `pension` | Pension plans (25x, plan), its own long-term line | Valuation |
  | `property` | 211 Home | Valuation |
  | (new) | 218 Vehicles | Valuation |
  | `other_asset` | 219 Other assets | Valuation |
  | `loan`, `mortgage` | 170 Mortgage and loans | Flagged |
  | `credit_card` | 520.TC Credit cards, a sub-account of 520 | Flagged |
  | `other_liability` | 521 Other debts | Flagged |
  | (new) | 552 Balances with people, two-way | Flagged |

  The user can move an account to another system account of the same kind.
* **Equity accounts** are system only: 102 Opening net worth, 120 Accumulated savings, 129 Savings this year, 133 Unrealised gains, and a new Unexplained changes account (1xx, plan).
* **Accounts that ADR-0015 posts to on its own** are system accounts, never editable categories, so no edit can break an adjustment: Cash spending (629.EF), Realised gains (7632), and one exchange account per currency (code in the currency-translation ADR).
* **Categories** are one level deep: each sits under one PGC 6 or 7 parent, which decides its income statement line. About 20 defaults ship (groceries, housing, utilities, transport, salary, interest…); the list and parents are agreed in the implementation plan. A default keeps its translated name until the user renames it; then the user's text is stored.
* **Editing:** rename, add, hide (hidden from pickers, still in statements), change parent (its postings move line with it), merge (re-points every posting to the target, then deletes; the confirmation shows how many postings move). Deleting a category with postings is refused; merging is the way out, as in Actual.
* **Balances with people (552):** one account per person, created by the user, no defaults. It is the only two-way account: positive means they owe you (an asset), negative means you owe them (a liability), and the balance sheet places it by sign. Moving accounts in or out of 552 is not allowed.
* **PGC codes** show in "view entry" and, with a setting, next to names elsewhere.
* Codes decided here: net salary posts to 705 and income tax withheld to 6300; the treatment is [ADR-0015](0015-financial-model-hidden-double-entry-journal.md)'s. Refunds credit the original category, not a separate one.

## More Information

* a lost because a category without a PGC parent can't feed a statement line. b lost because users would categorise by PGC code. d lost because a free tree lets one edit break a statement or an ADR-0015 role.
* Splitting loans into long term (170) and next 12 months (520) needs repayment data; it waits until the balance sheet ships.
* Mapping categories to COICOP 2018 groups is left out: the group names couldn't be verified.
* Revisit if users need nested categories; a second level would still sit under one PGC parent.
