# What Fullscope should be: research, December 2026

This is the evidence behind Fullscope's direction after v0.2.0 ([vision](../vision.md)) and behind the decisions that follow from it. All sources were checked on 2026-12-05. "Unverified" marks claims that rest on search snippets or that no source confirmed.

## Positioning

Fullscope is a household's accounts, kept for you. Once a month you import your bank and broker files. Fullscope suggests a category for each movement, matches your own transfers, and asks you to confirm. It then shows four things:
- where your money came from and went (an income statement);
- what you own and owe (a balance sheet);
- why your net worth changed (savings versus market);
- how your cash moved.

Debits and credits stay hidden until you ask. Every figure opens to the entries behind it. Fullscope runs on your machine and makes no outbound calls.

It is modelled on Spain's chart of accounts, the Plan General de Contabilidad (PGC), adapted to a household. It is built for people who already keep their finances in a spreadsheet, Spain first.

## The market

| Group | Examples | What they do well | Where they fall short for this user |
|---|---|---|---|
| Budgeting apps with bank sync | Monarch ($99.99/yr), YNAB ($109/yr), Copilot, Lunch Money ([treasury.sh](https://treasury.sh/compare/monarch-vs-copilot); [wellkeptwallet](https://wellkeptwallet.com/ynab-alternatives/)) | Budgets, categorisation, mobile | Cloud, subscription, sync breaks; no accounting statements |
| Net worth trackers | Kubera ($250/yr, [usetweed](https://usetweed.com/blog/kubera-review/)), Finary (up to €349.99/yr, [noun-partners](https://www.noun-partners.com/analyses/avis-finary)) | Net worth across institutions | Cloud; no income statement |
| Spanish aggregators | Fintonic, bank-native aggregation (BBVA, CaixaBank) ([BBVA](https://www.bbva.es/personas/banca-online/agregador-cuentas-bancarias.html); [HelpMyCash](https://www.helpmycash.com/blog/que-entidades-bancarias-cuentan-con-agregador-financiero/)) | Free | Bank apps add other banks' accounts only; Fintonic pushes loans ([Rankia](https://www.rankia.com/blog/mejores-creditos-y-prestamos/6892686-fintonic-prestamos-opiniones)) and lacks property and net worth (unverified snippet) |
| Open-source budgeting | Actual (30.7k stars), Firefly III (25.4k) | Self-hosted, rules, budgets | No PGC-style statements; Firefly shows the accounting and cannot value a house ([Firefly docs](https://github.com/firefly-iii/docs/blob/main/docs/docs/explanation/more-information/what-its-not.md)) |
| Open-source net worth and portfolio | Sure (Maybe fork, 19.2k), Ghostfolio, Wealthfolio | Dashboards, investments | Heavy stacks, outbound price feeds by default, no statements |
| Double-entry tools | GnuCash, KMyMoney, Beancount + Fava, hledger | Real statements, integrity | Debits and credits always visible; desktop or plain text; steep learning |

Star counts come from the GitHub API on 2026-12-05; prices from third-party reviews (August–November 2026).

### The gap is real but narrow

No open-source tool combines hidden double entry, the four statements and a friendly monthly import and review.

| Closest tool | Shares | Falls short |
|---|---|---|
| GnuCash | Double entry; balance sheet, income statement, cash flow and equity statement ([reports](https://code.gnucash.org/docs/C/gnucash-guide/rpt_standardrpts.html)) | Desktop; debit and credit always visible; its es_ES templates carry no PGC codes, and Spanish users have been told to build a PGC tree by hand ([2014](https://lists.gnucash.org/pipermail/gnucash-es/2014-September/000332.html), [2024](https://www.mail-archive.com/gnucash-user@gnucash.org/msg39544.html)) |
| Firefly III | Web, double entry, rules, budgets | Users see asset, expense and revenue accounts; imported own transfers arrive as deposits ([report](https://baerentsen.space/automating_firefly_iii_budgeting/)) |
| Sure, Actual | Friendly, transfer matching, rules | Single entry; no balance sheet, income statement or equity statement ([Actual reports](https://actualbudget.org/docs/reports/)) |
| HomeBank | The same budget model: a limit per category, actual vs planned ([docs](https://gethomebank.org/help/dlg-bud1.html)) | Desktop, single entry |

No published household adaptation of the PGC was found. Spanish "contabilidad familiar" guides are budgeting guides.

### What failed elsewhere

- **Upkeep, not the model, makes people quit.** In 1,586 one- and two-star app reviews, the top causes were broken sync (21%), confusing workflows (20%) and bugs or data loss (18%) ([CashJot](https://www.cashjot.com/blog/why-budgeting-apps-fail); the author sells a competing tracker).
- **Vendors close and users lose history.** Mint closed in 2024 ([NerdWallet](https://www.nerdwallet.com/finance/news/mint-app-closing-what-it-means-how-to-pick-a-new-budget-service)), and Hiro gave users three weeks to export ([TechCrunch](https://techcrunch.com/2026/04/13/openai-has-bought-ai-personal-finance-startup-hiro/)).
- **Maybe Finance** archived its repository on 2025-07-24 ([release](https://github.com/maybe-finance/maybe/releases/tag/v0.6.0)). It named bank data providers its "single biggest challenge", and cache tables for its net worth chart cost it "data consistency".
- **Free bank sync disappeared.** GoCardless Bank Account Data stopped accepting new accounts in July 2025 ([Actual docs](https://actualbudget.org/docs/advanced/bank-sync/gocardless/)).
- **Totals go wrong silently.** Double-counted cash and unsubtracted liabilities recur in Ghostfolio and Firefly III ([ghostfolio#6171](https://github.com/ghostfolio/ghostfolio/pull/6171); [firefly#13283](https://github.com/firefly-iii/firefly-iii/issues/13283)).

## Who it is for

- **People who keep a monthly finance spreadsheet.** There is no dominant Spanish template: keepers build their own, with income and expenses, investments (contributions vs value) and a net worth history ([Rankia](https://www.rankia.com/foros/bolsa/temas/5230415-hoja-excel-app-para-controlar-cartera?page=1)). They value that every cell is editable, and fear lock-in.
- **Spain's self-directed savers are growing.** MyInvestor passed one million clients in 2026 ([Funds Society](https://www.fundssociety.com/es/noticias/negocio/myinvestor-supera-el-millon-de-clientes/)). Indexa Capital had about 150,000 ([Forbes España](https://forbes.es/economia/906959/indexa-capital-supera-los-5-000-millones-de-euros-gestionados-y-alcanza-los-150-000-clientes/)).
- **Plain labels first.** In the Banco de España's 2021 survey, adults answered 53% of three basic questions correctly on average, and did worse on calculations and charts ([ECF 2021](https://www.bde.es/f/webbe/SES/Secciones/Publicaciones/Competencias_financieras/EncuestaCompetencias_2021_Ing.pdf)). PGC names come second.
- **Home and mortgage dominate Spanish balance sheets.** 72.1% of households owned their main residence at the end of 2022 ([ESADE EcPol](https://www.esade.edu/ecpol/es/publications/la-tenencia-de-vivienda-y-deuda-hipotecaria-de-las-familias-espanolas-en-los-ultimos-veinte-anos/)).
- **Unsized.** No source measures how many people keep such a spreadsheet, or how long a monthly update takes.

## A personal PGC

### Accounts and categories

The PGC's chart is not binding ([RD 1514/2007](https://www.boe.es/buscar/act.php?id=BOE-A-2007-19884)), so accounts can keep their number with a household meaning. Names follow the 2025 edition, which includes the RD 1/2021 changes ([Auren PGC 2025](https://auren.com/es/wp-content/uploads/2026/02/PGC-doble-pag.pdf)).

| Code | Household meaning |
|---|---|
| 102, 120, 129 | Opening net worth, accumulated savings, savings this year |
| 133 | Unrealised gains: funds (value − contributions) and revalued property |
| 170 / 520 | Mortgage and loans, long term / next 12 months |
| 211, 218 | Home, vehicles |
| 250 | Funds and other investments, one sub-account per fund |
| 552 | Balances with people: split bills, money lent or owed |
| 570, 572 | Wallet (cash), bank and broker cash accounts |
| 6xx, 7xx | Expense and income categories |

About 20 default categories (groceries, housing, utilities, transport, salary, interest…) each sit under a PGC 6 or 7 parent. The parent decides the income statement line, so users can rename, add, merge or hide categories without breaking a statement.

### Rules the journal follows

- **Hidden double entry.** Every event is a fixed template of two to four postings in integer cents that sum to zero. The user fills one form or confirms one imported row. A "view entry" shows the debe/haber.
- **One date per entry:** the operation date. The bank's value date is kept for reconciliation.
- **Unrealised gains go to equity (133),** not to the income statement. Savings then answer "did I live within my means?", and the change in net worth splits into savings and market. This matches the national accounts split between saving (B.101) and holding gains (B.103) ([ESA 2010 glossary](https://ec.europa.eu/eurostat/esa2010/glossary)). A realised gain moves to the income statement on redemption.
- **Mortgage principal moves money between accounts.** Only the interest is an expense.
- **Statements are filters over postings.** A balance sheet line sums account balances on a date. An income statement line sums postings to 6/7 accounts over a period. The changes-in-net-worth statement sums every movement on the equity accounts: savings this year, unrealised gains, opening entries and unexplained changes. Cash flow classifies postings on 570/572 by their entry template.
- **Four invariants become golden tests:**
  - debits equal credits in every entry;
  - opening net worth plus the changes equals closing net worth;
  - opening cash plus the cash flow equals closing cash;
  - balance sheet net worth equals the sum of the equity accounts.

### Existing data migrates without rewriting it

Each stored balance becomes an end-of-day assertion. The gap between two assertions becomes an adjustment computed on read, as in Beancount's `balance` and `pad` ([syntax](https://beancount.github.io/docs/beancount_language_syntax/)):

| Between two balances | Adjustment goes to |
|---|---|
| First balance of an account | Opening net worth |
| No entries in between (history before imports) | An "unexplained changes" equity line |
| A fund or property with a new value | Unrealised gains (133) |
| The wallet's monthly count | Cash spending |
| A bank account with entries that don't add up | Nothing: flagged for the user |

The database migration only adds tables. The upgrade test requires the old and new net worth to be the same integer for every account and date. People who never import keep a working net worth tracker.

## Data in

**Files, not bank connections.** Bank sync is the main complaint about competitors, and the free EU tier closed in 2025. The remaining free option for individuals has drawbacks:
- Enable Banking forbids commercial use and shared keys ([terms](https://enablebanking.com/terms)).
- It needs an HTTPS redirect, which conflicts with Fullscope's 127.0.0.1 default.
- Consent lapses in "90 days at most" in practice ([Actual docs](https://actualbudget.org/docs/advanced/bank-sync/enable-banking)).
- PSD2 covers payment accounts only, not funds or pensions.

Spanish retail banks mostly export PDF or Excel, not Norma 43 (business only) or OFX ([sincomisiones.org](https://sincomisiones.org/bancos/extracto-bancario)).

**The first sources are CaixaBank, MyInvestor and Revolut.** They are widely used in Spain, and their layouts were checked against sample exports and open-source parsers ([beancount-caixabank](https://github.com/rogiia/beancount-caixabank); [myinvestor-importer-addon](https://github.com/blastik/myinvestor-importer-addon)).

| | CaixaBank Excel | MyInvestor cash Excel | Revolut CSV |
|---|---|---|---|
| Header | Row 3, after the account and "Importes expresados en euros" | Row 10, after a holder block | Row 1 |
| Columns | `Fecha, Fecha valor, Movimiento, Más datos, Importe, Saldo` | `Fecha Operación, Fecha Valor, Movimiento, Importe, Saldo` | `Type, Product, Started Date, Completed Date, Description, Amount, Fee, Currency, State, Balance` |
| Order | Newest first | Oldest first | Unverified |
| Amounts | Numeric cells | Text such as `1,004.19€` | Signed, dot decimal; separate `Fee` |
| Running balance | Yes | Yes | Yes |
| Filter | None | None | `State = COMPLETED` only |

Design rules that follow:
- **One parser profile per source:** header row, row order, number format, date format and state filter. The three files differ in exactly these places. Amounts become `Decimal`, never float ([ADR-0004](../../adr/0004-sqlite-money-as-integer-minor-units.md)).
- **No movement IDs exist.** A row's identity is a hash of account, dates, text, amount and running balance, plus a counter for identical rows. Re-importing an overlapping month adds nothing.
- **The running balance checks each import.** The previous day's balance plus the day's movements must equal that day's balance. The file's last balance becomes an end-of-day assertion, so a clean import reconciles itself.
- **Own transfers are matched across sources:** bank → broker, card → Revolut top-up, cash machine → wallet. The match is the same amount within a few days, an inference; no source gives the lag. An unmatched leg waits for the next import instead of becoming income or expense.
- **Bizum always goes to review.** It can be a split bill, a gift or a purchase.
- **Interest and its withholding** arrive as two rows and become one entry: gross income, tax withheld, net to the bank.
- **Funds appear by name, not ISIN, in the cash file.** Names vary between screens, so each fund keeps stored aliases.
- **Fund values come from the broker's positions export, not from typing.** MyInvestor's portfolio file (through Inversis) lists one row per fund with ISIN, units, average cost, cost of purchase, market price and its date, market value, and unrealised gain. It also has total rows to skip, and a balance type that marks funds in the middle of a switch. Each import gives a dated value per fund, so it books the revaluation to 133 and checks the contributions recorded from the cash file against the broker's cost.
- **Privacy:**
  - Keep only the last four IBAN or card digits.
  - Keep the raw movement text locally, because rules and traceability need it.
  - Discard the uploaded file by default.
  - Never log row contents.
  - Test fixtures are generated fake files.

**Python libraries:** python-calamine (MIT) for `.xls` and `.xlsx`, and the standard `csv` module. Everything is AGPL-compatible. PDF parsing is out: it needs a parser per broker ([Portfolio Performance](https://help.portfolio-performance.info/en/reference/file/import/pdf-import/)).

## The monthly session

| Step | User | Fullscope |
|---|---|---|
| Import | Drops the month's files | Parses, deduplicates, checks balances, previews; one undoable batch |
| Transfers | Confirms ambiguous pairs | Pairs own transfers and cash withdrawals |
| Review | Works down the "to review" list by keyboard | Suggests a category with its reason |
| Values | Imports the broker's positions file; types the home's value when it changes | Books unrealised gains per fund; flags cost that doesn't match recorded contributions |
| Cash count | Types what is in the wallet | Books the difference as cash spending |
| Reconcile | Nothing, if every account shows zero difference | Compares the books with each file's last balance |
| Close | Closes the month | Soft lock: later edits show a warning |
| Read | Looks at the month | Income statement, budget bars, net worth change split into savings and market |

How these steps should work:
- **Suggestions follow a fixed order and show their source:** a rule, then "same as last time", then nothing. No machine learning, no cloud AI. Tiller records which process categorised each row ([AutoCat](https://help.tiller.com/en/articles/3792984-autocat-for-google-sheets)).
- **Rules are offered from corrections, never created silently, and a manual edit beats a rule.** Rules overwriting manual edits is a recurring complaint ([Finary community](https://community.finary.com/t/live-smart-rules-regles-de-categorisation/10401?page=3)). Actual keeps the raw imported text for rules to match ([rules](https://actualbudget.org/docs/budgeting/rules/)).
- **Bulk-confirm only rows a rule explains** ([Monarch](https://www.monarch.com/blog/transaction-review)).
- **Use a native table with optional single-key shortcuts, not an ARIA grid** ([Roselli](https://adrianroselli.com/2020/07/aria-grid-as-an-anti-pattern.html)).
- **Budgets:** a bar per category that has a limit, with a pace marker and no rollover ([Monarch](https://help.monarch.com/hc/en-us/articles/360048883631-Understanding-Your-Budget-in-Monarch), unverified snippet).
- **Spreadsheet keepers on day one need four things:**
  - a balance-history import with column mapping;
  - their own category names mapped to Fullscope's;
  - an optional transaction CSV;
  - an export to CSV or Excel as an exit.

## Roadmap

| Version | Scope |
|---|---|
| v0.3.0 | Ledger core: hidden entries, PGC accounts, default categories, manual entry, journal, export v2; net worth unchanged |
| v0.4.0 | CaixaBank import, review, rules, transfer matching, reconciliation |
| v0.5.0 | Monthly income statement, wallet and cash count, budgets, balances with people |
| Later | MyInvestor cash and positions, and Revolut; changes in net worth; spreadsheet import; balance sheet and cash flow; year close |

Import comes second so the monthly session can replace typing as early as possible.

Left out on purpose:
- bank sync and price feeds;
- units, lots and envelopes;
- budget rollover;
- AI categorisation;
- multi-user households;
- scraping and shared API keys.

Each one adds outbound calls, secrets or upkeep, and the evidence above shows those are what users complain about.

## Decisions to record

Each needs an ADR before code:
- **Financial model:** hidden double entry, balances as end-of-day assertions, adjustments derived on read.
- **Chart of accounts and categories.**
- **Imports:** parser profiles, staging, deduplication, transfer matching, privacy.
- **Cash and reconciliation.**
- **Rules and suggestions.**
- **Investments:** value plus contributions per fund, values imported from the broker's positions file (units and ISIN kept as reference data), the broker's average cost for redemptions, fund switches.
- **Taxes on income.**

ADR-0004 (rounding per posting) and ADR-0010 (currency translation in statements) need amendments.

## Unverified

- CaixaBank's CSV encoding, and how Bizum is labelled.
- What the `@ <number>` after MyInvestor fund names means.
- How Revolut shows reversals, and its time zone.
- The lag between a transfer out and its arrival.
- The PGC rule on revaluing property.
- The 19% withholding on bank interest.
- Whether IRPF uses FIFO per unit for fund redemptions, which matters only if Fullscope ever reports realised gains for tax.
- The COICOP 2018 group names the default categories could map to.
- The status of Modelo 720 for tax year 2025, for a possible year-end view of foreign assets.
