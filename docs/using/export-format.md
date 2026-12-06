# Export format

**Export** in Fullscope saves all your financial data to one JSON file. **Import** loads such a file into an empty Fullscope (no accounts, rates or base currency), for example after a fresh install. The file never contains your username, password or sessions.

```json
{
  "format": "fullscope",
  "version": 1,
  "exported_at": "2026-11-28T20:00:00Z",
  "base_currency": "EUR",
  "accounts": [
    {
      "name": "Savings",
      "type": "cash",
      "currency": "EUR",
      "balances": [{ "date": "2026-01-31", "amount": "1234.56" }]
    }
  ],
  "rates": [{ "currency": "USD", "date": "2026-01-01", "rate": "0.92" }]
}
```

| Field | Meaning |
|---|---|
| `format`, `version` | Always `"fullscope"`; `1` for this layout. A newer version is refused, never guessed. |
| `exported_at` | When the file was made (UTC). Ignored on import. |
| `base_currency` | ISO 4217 code totals are shown in, or `null` ([ADR-0010](../adr/0010-currencies-base-currency-with-user-entered-rates.md)). |
| `accounts[].type` | `cash`, `investment`, `property`, `pension`, `other_asset` (assets); `loan`, `mortgage`, `credit_card`, `other_liability` (liabilities). |
| `accounts[].currency` | ISO 4217 code. |
| `balances[].amount` | A decimal **string**, never a number, with at most the currency's decimals. Liabilities are the amount owed. |
| `rates[].rate` | 1 unit of `currency` = `rate` units of the base currency, from `date` on. A decimal string. |

Import checks everything with the same rules as the app and writes nothing if any item is wrong; the error names the item (for example `accounts.0 (Savings).balances.2: …`).
