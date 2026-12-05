---
status: accepted
date: 2026-11-28
decision-makers: Juanma
---

# Currencies: one base currency, rates entered by the user

## Context and Problem Statement

v0.1.0 gives each account its own ISO 4217 currency, and net worth adds accounts up. With accounts in more than one currency, Fullscope needs a currency to total in and exchange rates to convert with. [ADR-0008](0008-local-only-no-outbound-calls.md) forbids fetching rates by default, and every figure must be traceable to its records, rates included.

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks | Outbound call |
|---|---|---|---|---|---|---|
| One currency per install; every account uses it | Simplest; no conversion | None | None | Adding currencies later is additive | Users with a foreign account can't use Fullscope | No |
| Base currency, dated rates the user enters | Same "latest on or before the date" rule as balances; every conversion traceable to a rate the user typed | Enter a rate per foreign currency; it applies until a newer one | A rates table and a form | None | A missing rate must be shown, not guessed | No |
| Base currency, rates fetched from a provider | No rates to type | Opt in, maybe an API key | Provider client; provider changes or shuts down | Provider's API and terms | Leaks which currencies the user holds | Yes, needs its own ADR |
| No conversion: totals per currency | No rates at all | None | Low | None | No single net worth figure; allocation across currencies meaningless | No |

## Decision Outcome

Chosen option: "Base currency, dated rates the user enters", because it gives one net worth for users with accounts in several currencies, stays local, and reuses the balance rule users already learn.

### Consequences

* Good, because a fetched source can be added later as a second, opt-in way to fill the same rates table.
* Good, because a figure can show the rate and date it used.
* Bad, because users type rates, and a converted figure is only as current as the latest rate entered.
* Every total across accounts (net worth, allocation) on a date converts each foreign balance with the latest rate on or before that date. With no such rate, the account is left out and the figure is marked incomplete, naming the missing rate.
* Rates are stored exactly (decimal text, never `REAL`) and applied with `Decimal`; the rounding rule is fixed with the first calculation (#10).
* The base currency is chosen once, on first use. Changing it later is out of v0.1.0.

## More Information

* One currency lost because a user with a single foreign account couldn't use Fullscope, and v0.1.0 already gives accounts a currency (#7). Fetched rates lost for v0.1.0 only: they need an outbound call (ADR-0008). Per-currency totals lost because net worth is the product's core figure.
* Comparable apps: [Actual Budget](https://actualbudget.org/docs/budgeting/multi-currency) has no multi-currency support; [Wealthfolio](https://wealthfolio.app/docs/concepts/market-data-and-fx/) uses a base currency with fetched rates, where manual rates take precedence.
* Revisit when users ask for fetched rates.
