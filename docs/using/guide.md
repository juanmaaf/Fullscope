# How Fullscope works

What each part of Fullscope does, in the order you meet it, and the terms it uses. Install it first: [self-hosting](self-hosting.md). How it's built: the diagram in the [README](../../README.md#how-it-is-built).

## Accounts

An account is anything you own or owe, in one currency.

| Type | Side |
|---|---|
| `cash` (a bank account), `wallet` (physical cash), `investment`, `property`, `vehicle`, `pension`, `other_asset` | Asset: what you own |
| `loan`, `mortgage`, `credit_card`, `other_liability` | Liability: what you owe |
| `person` | By sign: an asset while they owe you, a liability while you owe them |

Accounts lists each one with its latest balance. An account's page holds its balances and links to its entries.

## Balances

A balance is what an account held, or what you owed on it, at the end of a day. Record one from the account's page whenever you check your bank or a statement. A liability's balance is the amount owed, as a positive number.

## Wallet

A wallet is the cash you carry. Count it now and then and save the count as its balance; you don't record each coffee.

- What the counts went down by, plus the money that came in between, is cash spending. Fullscope works it out; a wallet never shows gaps to explain.
- A withdrawal from the bank is a transfer to the wallet, so it isn't spending.
- Cash you receive, such as a gift, is an income entry on the wallet; otherwise the next count reads it as less spending.
- A bank account used for cash until now can become a wallet: edit its type. Its gaps turn into cash spending.

## Vehicle

Record a vehicle's value now and then, as a balance ([ADR-0022](../adr/0022-vehicle-depreciation-from-recorded-values.md)).

- What the value fell between two values is depreciation, an expense on the income statement; a rise lowers it.
- Buying or selling it is a transfer with your bank, followed by a value (zero once sold), so only the fall counts.
- A car recorded as Other asset until now can become a vehicle: edit its type. Its past falls turn into depreciation.

## Balances with people

Add an account of type Person for each friend or relative you lend to or owe ([ADR-0024](../adr/0024-balances-with-people-person-accounts-and-split-entries.md)). Accounts lists them apart, each with "owes you" or "you owe".

- Its balance is signed: positive, they owe you; negative, with a minus sign, you owe them. Net worth counts it on that side.
- Lending or paying back, by Bizum or in cash, is a transfer between the person and your bank or wallet. In an import's review, choose Transfer and the person as the other account.
- A bill they paid for you is an expense paid from their account: you now owe it.
- A balance you record that doesn't match the entries ("Ana says it's 20") shows as a gap to explain.

## Funds and pension plans

Add an account of type Investment or Pension for each fund, and record its value now and then, as a balance ([ADR-0018](../adr/0018-investments-value-and-cost-per-fund.md)). Its ISIN and units are for reference only.

- **Buying** is a transfer from your bank to the fund: its cost rises by that amount.
- **Set cost** records what you paid for what you still hold, for a fund you had before using Fullscope.
- **Redemption** moves money from the fund to an account, or to a bank fees category when units were sold to pay a fee. The gain goes to the income statement: an estimate, not a tax figure.
- **Fund switch** moves money to another fund of the same type. The cost and the gain go along, with nothing on the income statement.
- Redemptions and switches need a value or a purchase dated on an earlier day, and stay in the fund's currency. Say when it's all of the fund: its whole cost goes. Editing one asks again.

The Funds page shows what each fund is worth today, its cost and its unrealised gain (value minus cost), with totals in your base currency.

- Open the fund's name for its recorded values, or its entries for what is behind the cost.
- A fund with no entries has a cost equal to its value, so no gain: use Set cost.
- A fund in another currency counts in the totals at the latest rate. With none, it's left out and its currency named.

## Entries

An entry records money moving on a date: an expense, an income, a refund or a transfer between your accounts. Add one from the overview or an account's page.

- An expense or income has a category; a refund goes back to an expense category.
- A transfer between two currencies asks for the amount sent and the amount received.
- An entry on the same day as a balance is already inside that balance.

## Net worth and allocation

The overview answers what you own and owe, and how that changed.

- **Net worth on a date:** each account's latest balance on or before that date, plus the entries dated after that balance, up to the date. Assets minus liabilities.
- **Over time:** the chart recalculates net worth on every date a balance, an entry or a rate starts to apply.
- **Allocation:** the same figures grouped by account type, as shares of assets and of liabilities.
- **How it's calculated:** one line per account, with the balance, the entries and the rate behind each figure.

## Exchange rates

Totals are shown in one base currency, chosen on first use; it can't be changed later. For any other currency, enter dated rates under Exchange rates: a date uses the latest rate on or before it. Fullscope never fetches rates ([ADR-0010](../adr/0010-currencies-base-currency-with-user-entered-rates.md)). Without a rate, the figure says which currency is missing.

## Journal

The journal lists every entry, newest first, filtered by account and dates. Opening one shows its postings: each account or category it touched, with its code, debit and credit. Edit and delete from there.

## Categories

Settings → Categories holds the names for your income and expenses: 24 defaults to start with. Each sits on a line of the income statement. Rename, add, hide, move to another line, merge or delete them.

They follow the Spanish chart of accounts, the Plan General de Contabilidad (PGC), because Fullscope is built for Spain first and its statements use the lines a Spanish accountant would read ([ADR-0016](../adr/0016-chart-of-accounts-and-categories.md)).

## Imports and rules

Imports turn a bank file into entries ([ADR-0019](../adr/0019-importing-bank-and-broker-files.md)). It reads:

* CaixaBank: the detailed period export (`.xls`).
* MyInvestor's cash account: on inversis.com, Cuentas > Corriente > Movimientos, exported to Excel (`.xls`). Fund purchases come in as money out; confirm each as a transfer to the fund's account.
* Revolut: the account statement as a CSV in English, from the app or the web. Only completed movements are read; a fee becomes its own row, suggested as Bank fees.

1. Under Imports, choose the account, the bank and the file. Rows imported before are skipped; the file itself isn't kept.
2. Review each row: its kind of entry and category are suggested, with the reason. Confirm or skip it.
3. Record the file's closing balance as the account's balance on its last day.

- **Balances on earlier days:** where you recorded a balance on a day of the file and the file ends that day at another, review offers the file's. Balances are end of day, so this fixes one typed as the day's opening.

- **Rules:** Settings → Rules sets the text a bank row must contain to get a category. The first matching rule wins.
- **Own transfers:** an outflow and an inflow of the same amount between your accounts, 0 to 4 days apart, are suggested as one transfer, so nothing counts twice. Equal transfers in a row (the same amount between the same two accounts, several times) are paired in date order.
- **Money in transit:** when the two days differ, the transfer becomes two entries through "Money in transit", which net worth shows as its own line until the money arrives.
- **Undo:** undoing an import deletes the entries and the balance it created, and puts back a balance of yours it replaced on an earlier day, unless you changed it since.

## Gaps to explain

When an account's balance changes by more or less than the entries between two balances, its page shows the dates and the amount missing. Bank, card and debt accounts are checked; investments and property aren't, since their value changes on its own ([ADR-0015](../adr/0015-financial-model-hidden-double-entry-journal.md)). Settle a gap in one of two ways:

- import the file with the missing movements;
- add an adjustment: an entry for the missing amount, against Unexplained changes or a category you pick.

Nothing is adjusted for you. The overview counts the gaps; the Month close page lists them by account.

## Monthly close

Once a month's gaps are explained, close it on the Month close page ([ADR-0017](../adr/0017-cash-reconciliation-and-closing-a-month.md)). The page groups the gaps by account; its close button stays disabled while any starts on or before the month's last day.

- Anything dated in a closed month asks before it's saved: entries, balances, imports, category merges and moves, and deleting or retyping an account.
- Reopen the last closed month, or every month, from the same page. Exchange rates aren't locked.

## Income statement

Income statement shows one month: what came in, what went out and what you saved, by the lines your categories sit on, plus lines Fullscope works out, such as cash spending. Open a line to see the entries behind it.

- Transfers between your accounts, adjustments to Unexplained changes and changes in an investment's value don't count.
- A wallet's cash spending and a vehicle's depreciation count in the month of the later count or value.
- Each foreign amount uses the rate on its own date; one with no rate yet is left out and named.

## Budgets

Budgets shows each monthly limit against what you spent that month, as the income statement counts it ([ADR-0023](../adr/0023-budgets-monthly-limits-valid-until-changed.md)). Open a bar to see the entries behind it.

- Set a limit on an expense line, on cash spending or on an expense category. It holds every month until you change or remove it.
- The current month shows a pace marker: the share of the limit the days so far allow.
- Refunds lower what you spent. Nothing carries over to the next month.
- A yearly bill overshoots its month: give it its own category with no limit.
- Merging a category deletes its limits; hiding it keeps them.

## Export and restore

Settings → Export saves all your data to one JSON file, imports, rules and the closed month included. Import loads such a file into an empty Fullscope. Format: [export format](export-format.md).

## Terms

| Term | Meaning |
|---|---|
| Balance | What an account held, or what you owed on it, at the end of a day. |
| Entry | Money moving on a date: an expense, income, refund, transfer or adjustment. |
| Posting | One side of an entry: the amount it adds to or takes from one account or category. An entry's postings add up to zero. |
| Journal | The list of every entry with its postings. Fullscope keeps it as double-entry bookkeeping without asking you to ([ADR-0015](../adr/0015-financial-model-hidden-double-entry-journal.md)). |
| PGC code | The number of a line in the Spanish chart of accounts, such as `572` for bank cash or `629` for other services. |
| Unexplained changes | Code `117`: where an adjustment goes when you can't say what caused a gap. |
| Gap | A change between two balances that the entries in between don't explain. Shown as a flag until settled. |
| Adjustment | An entry you add to settle a gap. |
| Money in transit | Code `572.TR`: a transfer that left one of your accounts and hasn't reached the other yet. |
