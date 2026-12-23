# Changelog

Notable changes for people running Fullscope. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions: [ADR-0014](docs/adr/0014-releases-as-semver-git-tags.md).

## [Unreleased]

### Added

- Settings: choose the language (browser, English, Spanish) and the theme (system, light, dark). The choice is kept in this browser only (#206).
- Funds and pension plans: three new kinds of entry. A redemption and a fund switch work out the gain from the fund's cost, and Set cost records what you paid for a fund you already had. Their accounts take an ISIN and units, for reference ([ADR-0018](docs/adr/0018-investments-value-and-cost-per-fund.md), #203).
- Funds page: value, cost and unrealised gain of each fund and pension plan, with totals in your base currency (#203).

### Changed

- Export files are now [format](docs/using/export-format.md) version 6: a fund's ISIN and units, the fund behind each unrealised gain, and the rows of imported fund operations. Exports from earlier versions still import (#203, #204).

### Fixed

- A liability with balances or entries can now become a Person account, and a person you owe can become a liability; recorded balances change sign and net worth stays the same (#211).
- Importing an HTML bank file with an invalid or very large `colspan` is refused with a message, instead of failing or using up the memory (#204).
- Importing an HTML bank file no longer drops a row with a missing end tag, and refuses a file cut in the middle of a row (#204).

## [0.6.0] - 2026-12-08

### Added

- Import MyInvestor's cash account, exported from inversis.com; the import form asks which bank the file is from (#178).
- Import Revolut's account statement (CSV in English); a fee comes in as its own row (#179).
- An import offers the file's balance on an earlier day where you recorded another, such as one typed as the day's opening; undo puts yours back (#180).
- Budgets: a monthly limit on an expense line, cash spending or a category, from a month until changed, with what you spent against it and a pace marker this month (#181).
- Export and import keep your budget limits ([format](docs/using/export-format.md) version 4). Exports from earlier versions still import (#189).
- Balances with people: an account of type Person for each friend you lend to or owe, listed apart with "owes you" or "you owe". Its balance is signed, and net worth counts it as an asset or a liability by its sign ([ADR-0024](docs/adr/0024-balances-with-people-person-accounts-and-split-entries.md), #182).
- Split a payment with people: a new Split kind in the entry form and on a money-out row in import review. Set my share and each person's share, or split evenly in the form; my share can be 0 (#182).

### Fixed

- Equal transfers between the same two accounts, such as several top-ups of the same amount, now pair in date order on import instead of counting twice. Confirming a row that matches more than one as a new transfer asks first (#196).

## [0.5.0] - 2026-12-07

### Added

- Income statement: one month at a time, what came in, what went out and what you saved, by the lines your categories sit on. Open a line to see the entries behind it. Foreign amounts use the rate on their own date; one with no rate yet is left out and named.
- Wallet, a new account type for the cash you carry. Count it now and then: the difference from the money that came in is cash spending, not a gap to explain, and it never blocks closing a month. A bank account used for cash until now can become a wallet by editing its type.
- Vehicle, a new account type ([ADR-0022](docs/adr/0022-vehicle-depreciation-from-recorded-values.md)). Record its value now and then: each fall is depreciation, an expense on the income statement. A car recorded as Other asset can become a vehicle by editing its type; net worth doesn't change.
- Month close page: the next month to close, the gaps that block it grouped by account with their totals, and reopening. The overview keeps one line with what's closed and how many gaps wait.

### Changed

- The account type "Cash" is now called "Bank account". Only the name changed.
- Adding an adjustment for a gap starts on the category you used last time on that account.
- Settings → Categories shows two tables, Expenses and Income.

## [0.4.0] - 2026-12-07

### Added

- Imports: upload a CaixaBank detailed period export (.xls) to an account. Rows already imported are skipped, and each day is checked against the file's running balance. Review each row, choose its kind of entry and category, then confirm it; skip the ones you don't want. Record the file's closing balance, or undo the whole import. IBAN and card numbers are masked to their last four digits, and the file isn't kept.
- Imports suggest a category for each row and say why: one of your rules, a built-in one (NOMINA, COMISION, INTERESES, IBI), or the same choice as last time for that bank text. Bizum rows are left for you to choose. When you pick a category yourself, you can turn it into a rule in one click.
- Imports match transfers between your own accounts: an outflow and an inflow of the same amount, 0 to 4 days apart, are suggested as one transfer, or a row is linked to a transfer already in the journal, so nothing counts twice. When a row matches more than one, or nothing yet, "Pair with" lists the candidates at any date. Undoing an import keeps a transfer that the other account's import still uses. A transfer that arrives on a later day becomes two entries through "Money in transit", which net worth shows as its own line until the money arrives; deleting either half, or undoing either import, removes both.
- Settings → Rules: the text a bank row must contain to get a category, in order (the first match wins). Add, edit, reorder or delete them. Merging a category moves its rules; deleting one deletes them.
- Gaps to explain: when a bank, card or loan balance changes by more or less than the entries between two balances, the account's page shows the dates and the amount. Import the missing file, or add an adjustment against Unexplained changes or a category; the journal lists it as one. The overview counts the gaps and links to their accounts.
- Monthly close: on the overview, close a finished month once its gaps are explained, or reopen it. A change dated in a closed month asks before it's saved: entries, balances, imports, category merges and moves, and deleting or retyping an account.
- Export and import keep your imports, rules and the closed month ([format](docs/using/export-format.md) version 3). After a restore, a bank file you already imported adds no rows again. Exports from earlier versions still import.

## [0.3.0] - 2026-12-06

### Added

- Entries: record an expense, income, refund or transfer from the overview or an account's page. Net worth adds the entries dated after each account's latest balance; a transfer between currencies asks for both amounts.
- Journal: every entry, newest first, filtered by account and dates. Opening one shows each line with its PGC code, debit and credit, with Edit and Delete. An account's page links to its entries.
- Settings → Categories: 24 default income and expense categories, each on a line of the income statement. Rename, add, hide, move to another line, merge or delete them.
- Export and import include categories and entries ([format](docs/using/export-format.md) version 2). Exports from earlier versions still import.

### Changed

- Net worth is now worked out from a double-entry journal kept behind the scenes ([ADR-0015](docs/adr/0015-financial-model-hidden-double-entry-journal.md)). Upgrading creates it and the default categories at startup; every figure you had stays the same. Nothing to do.
- The documentation is grouped by reader, starting at [docs/README.md](docs/README.md).

## [0.2.0] - 2026-12-05

### Added

- Pages with navigation: Overview, Accounts, each account's page, Exchange rates and Settings, each at its own URL.
- The interface in English and Spanish, following the browser's language.
- Amounts, percentages and dates in the interface language's format. Amounts and rates are typed with its decimal separator (`1234,56` in Spanish).
- A new look: the Observatory palette, the IBM Plex Sans font, a logo and favicon, and a dark theme when the system prefers it.
- Overview: the net worth chart has date and amount axes; hovering over it or moving through it with the keyboard shows each date's figure.
- Accounts: each account shows its latest balance and its date. Adding an account opens its page, ready for the first balance.
- Account page: a balance dated in the future is marked "Not counted yet".
- Exchange rates: rates grouped by currency, what a rate means, and the currencies your accounts use that still have no rate.
- Settings: the base currency, and what export and import do. On a new install, the base currency prompt points to Settings for restoring a backup.

### Changed

- Updates come from release tags, not `main`. **To switch:** follow [Move from `main` to releases](docs/using/self-hosting.md#move-from-main-to-releases).
- Edit and Delete for an account are on its page, no longer in the accounts list.
- Allocation lists every account under its type, and liabilities show in their own colour.

## [0.1.0] - 2026-12-05

### Added

- Project skeleton: one container with the API and the web app, SQLite storage.
- Sign-in with one local account. **After upgrading:** open Fullscope and create the account with the setup code from `docker compose logs fullscope` ([self-hosting](docs/using/self-hosting.md#first-run)).
- Accounts: assets and liabilities, each with a type and a currency.
- Balances: record an account's balance on any date.
- Base currency, chosen once, and dated exchange rates you enter.
- Net worth: today's figure with the records behind each line, and a chart over time.
- Allocation: assets and liabilities by account type, with shares.
- Export all data to one JSON file, and import it into an empty install ([format](docs/using/export-format.md)).

[Unreleased]: https://github.com/juanmaaf/Fullscope/compare/v0.6.0...HEAD
[0.6.0]: https://github.com/juanmaaf/Fullscope/releases/tag/v0.6.0
[0.5.0]: https://github.com/juanmaaf/Fullscope/releases/tag/v0.5.0
[0.4.0]: https://github.com/juanmaaf/Fullscope/releases/tag/v0.4.0
[0.3.0]: https://github.com/juanmaaf/Fullscope/releases/tag/v0.3.0
[0.2.0]: https://github.com/juanmaaf/Fullscope/releases/tag/v0.2.0
[0.1.0]: https://github.com/juanmaaf/Fullscope/releases/tag/v0.1.0
