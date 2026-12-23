# Export format

**Export** in Fullscope saves all your financial data, imports and settings to one JSON file. **Import** loads such a file into an empty Fullscope (no accounts, rates or base currency), for example after a fresh install. The file never contains your username, password or sessions.

```json
{
  "format": "fullscope",
  "version": 6,
  "exported_at": "2026-11-28T20:00:00Z",
  "base_currency": "EUR",
  "accounts": [
    {
      "name": "Savings",
      "type": "cash",
      "currency": "EUR",
      "balances": [{ "date": "2026-01-31", "amount": "1234.56" }],
      "isin": null,
      "units": null
    }
  ],
  "rates": [{ "currency": "USD", "date": "2026-01-01", "rate": "0.92" }],
  "categories": [
    { "default_key": "groceries", "name": "Food", "parent_code": "602", "hidden": false },
    { "default_key": null, "name": "Pets", "parent_code": "629", "hidden": false }
  ],
  "entries": [
    {
      "date": "2026-02-03",
      "template": "expense",
      "note": "Market",
      "postings": [
        { "account": null, "system_code": null, "category": { "default_key": "groceries", "name": null }, "fund": null, "currency": "EUR", "amount": "12.34" },
        { "account": "Savings", "system_code": null, "category": null, "fund": null, "currency": "EUR", "amount": "-12.34" }
      ]
    }
  ],
  "imports": [
    {
      "account": "Savings",
      "source": "caixabank",
      "first_date": "2026-02-01",
      "last_date": "2026-02-03",
      "balance_misses": [],
      "closing_balance": "1222.22",
      "balance_date": null,
      "created_at": "2026-02-04T09:00:00Z",
      "rows": [
        { "date": "2026-02-03", "value_date": "2026-02-03", "label": "MARKET", "extra": "", "amount": "-12.34", "balance": "1222.22", "entry": 0, "linked": false, "skipped": false, "conflict_with": null, "repeat": 0 }
      ],
      "balance_offers": [],
      "fund_rows": []
    },
    {
      "account": "Savings",
      "source": "inversis_funds",
      "first_date": "2026-03-02",
      "last_date": "2026-03-02",
      "balance_misses": [],
      "closing_balance": null,
      "balance_date": null,
      "created_at": "2026-03-05T09:00:00Z",
      "rows": [],
      "balance_offers": [],
      "fund_rows": [
        { "operation_date": "2026-03-02", "settlement_date": "2026-03-04", "order_number": "123456789", "market": "FONDOS EXTRANJEROS", "kind": "SUSCRIPCION", "isin": "IE00B0000001", "fund": "WORLD INDEX FUND", "units": "12.3456789", "currency": "EUR", "price": "24.30000000", "amount": "300.00", "skipped": false, "entries": [] }
      ]
    }
  ],
  "rules": [{ "text": "MARKET", "category": { "default_key": "groceries", "name": null } }],
  "closed_through": "2026-01-31",
  "budget_limits": [{ "category": { "default_key": "groceries", "name": null }, "line": null, "month": "2026-01", "amount": "300.00" }]
}
```

| Field | Meaning |
|---|---|
| `format`, `version` | Always `"fullscope"`; `6` for this layout. A newer version is refused, never guessed. |
| `exported_at` | When the file was made (UTC). Ignored on import. |
| `base_currency` | ISO 4217 code totals are shown in, or `null` ([ADR-0010](../adr/0010-currencies-base-currency-with-user-entered-rates.md)). |
| `accounts[].type` | `cash`, `wallet`, `investment`, `property`, `vehicle`, `pension`, `other_asset` (assets); `loan`, `mortgage`, `credit_card`, `other_liability` (liabilities); `person` (by sign, ADR-0024). |
| `accounts[].currency` | ISO 4217 code. |
| `accounts[].isin`, `accounts[].units` | A fund's ISIN (12 characters, such as `IE00B0000001`) and the units held (a decimal string), or `null`. Shown only, never used in a figure ([ADR-0018](../adr/0018-investments-value-and-cost-per-fund.md)). |
| `balances[].amount` | A decimal **string**, never a number, with at most the currency's decimals. Liabilities are the amount owed; a person's is negative when you owe them. |
| `rates[].rate` | 1 unit of `currency` = `rate` units of the base currency, from `date` on. A decimal string. |
| `categories[]` | Every category. A default has its `default_key` and a `name` only if renamed; your own have a `name` and no key. `parent_code` is the income statement line ([ADR-0016](../adr/0016-chart-of-accounts-and-categories.md)). |
| `entries[]` | Every entry, by date, then the order added. `template` is the form that edits it: `expense`, `income`, `refund`, `transfer`, `split` (a bill paid from one account: your share to a category, the rest to person accounts) or `adjustment` (settles a gap between two balances, against `117` Unexplained changes or a category); for funds and pension plans, `redemption` (to an account or a fee category, its gain from the fund's `133` to `7632` Realised gains), `switch` (to a fund of the same kind, its gain carried between the two funds' `133`) or `set_cost` (the fund's cost, against `117`); `transit_out` and `transit_in` are the two halves of a transfer that arrives on a later day, through money in transit (`572.TR`). |
| `entries[].transit_of` | Only on the later half of money in transit: the position in `entries` (from 0) of its earlier half. Each half needs the other. |
| `imports[]` | Every imported bank file, oldest first: the `account` it went to (by name), its `source`, its period, the dates whose running balance didn't add up (`balance_misses`), its `closing_balance`, and `balance_date`, the date of the account's balance it recorded, if any. The file itself isn't kept. |
| `imports[].rows[]` | The rows it brought, oldest first, with the bank's text masked as at upload. `entry` is the position in `entries` (from 0) of the entry the row made or was linked to (`linked`: a transfer the other account's row made); `skipped` rows were left out; `conflict_with` is `[import, row]`, the positions of an earlier row it looked like; `repeat` counts the identical rows before it in its file, so each stays told apart. |
| `imports[].balance_offers[]` | Earlier days where your recorded balance (`recorded`) differed from the file's (`file`), and your answer: `status` is `open`, `accepted` (the balance became the file's; undo puts `recorded` back) or `declined`. Optional: missing means none. |
| `imports[].fund_rows[]` | The rows of a fund operations file, in the file's order; only an import whose `source` is `inversis_funds` has them, and it has no `rows` ([ADR-0025](../adr/0025-importing-fund-operations.md)). `order_number` identifies the row and can't repeat in the export. `kind` is the operation type as the file writes it. `units` and `price` are never used in a figure. `entries` lists the entries the row made or was linked to: `entry` is the position in `entries` (from 0), `linked` as in `rows[]`. |
| `rules[]` | Category rules in order, the first match wins: the `text` a row must contain, and its `category` as in postings. |
| `closed_through` | The last day of the last closed month, or `null`. |
| `budget_limits[]` | Budget limits by target, then month ([ADR-0023](../adr/0023-budgets-monthly-limits-valid-until-changed.md)): a `category` as in postings, or a `line` (a PGC 6 line code or `629.EF`, cash spending), the `month` (`YYYY-MM`) it applies from, and the `amount` in the base currency, or `null` where it was removed. |
| `postings[]` | One side of an entry ([ADR-0015](../adr/0015-financial-model-hidden-double-entry-journal.md)): exactly one of `account` (by name), `system_code` (such as `135.USD`) or `category` (by `default_key` or by `name`). `amount` is a decimal string: positive is a debit, negative a credit. A `133` posting (unrealised gains) names its fund or pension plan in `fund`, by name; every other posting has `fund: null`. |

On import, the file's categories replace the ones Fullscope has: a default missing from the file was deleted or merged, so it is deleted again; one in the file comes back even if it was deleted here. Rules, budget limits and the closed month are replaced too, even by an older file that has none.

Import checks everything with the same rules as the app and writes nothing if any item is wrong; the error names the item (for example `entries.3.postings.1: …`). Each entry must balance and match its template.

## Earlier versions

Files with `"version": 5`, from development versions before 0.7.0, have no `fund_rows`. Files from Fullscope 0.6.0 have `"version": 4` and no `isin`, `units` or `fund`. Files from 0.4.0 and 0.5.0 have `"version": 3` and no `budget_limits`. Files from 0.3.0 have `"version": 2` and no `imports`, `rules` or `closed_through`. Files from 0.2.0 and earlier have `"version": 1`, and no `categories` or `entries` either; the default categories stay as they are. All still import.
