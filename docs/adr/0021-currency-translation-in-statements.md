---
status: accepted
date: 2026-12-06
decision-makers: Juanma
---

# Currency translation in statements: balances at the date's rate, flows at their own date's rate, differences in equity

## Context and Problem Statement

[ADR-0010](0010-currencies-base-currency-with-user-entered-rates.md) totals net worth in one base currency, converting each balance with the latest user-entered rate on or before the date. The journal ([ADR-0015](0015-financial-model-hidden-double-entry-journal.md)) adds statements built from postings, and cross-currency entries post to one exchange account per currency, whose code [ADR-0016](0016-chart-of-accounts-and-categories.md) leaves to this ADR. Which rate translates a posting, and where does the difference go when rates move while the user holds foreign money? Net worth must stay equal to today's figure for every date.

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks |
|---|---|---|---|---|---|
| A. Balances at the rate on or before the statement date; each posting at the rate on or before its own date; the difference is an equity line, Exchange differences | Net worth unchanged; income and expenses at what they were worth when they happened; savings exclude currency moves, as unrealised gains do | None | Medium: a per-account difference to compute | None | Needs a rate on or before each foreign posting's date |
| B. As A, with the difference in the income statement (PGC 668/768) | The PGC's treatment for companies' own foreign-currency items | None | Medium | None | Currency moves change "savings this year", which should answer "did I live within my means?" |
| C. Every posting in a period at the period's closing rate | One rate per period | None | Low | None | A January expense at December's rate misstates it |
| D. No translation: statements per currency | No rates for statements | None | Low | None | No single income statement; net worth already translates |

No option makes an outbound call ([ADR-0008](0008-local-only-no-outbound-calls.md)).

## Decision Outcome

Chosen option: "A. Balances at the date's rate, flows at their own date's rate, differences in equity", because it keeps net worth exactly as today, values each income and expense when it happened, and keeps currency moves out of savings, as ADR-0015 does for market moves.

### Consequences

* Good, because the balance sheet and net worth use today's rule unchanged.
* Good, because each exchange difference is traceable to one asset or liability account: closing balance × closing rate − opening balance × opening rate − each posting and computed adjustment × its own rate.
* Bad, because a foreign posting with no rate on or before its date leaves the statement incomplete, as ADR-0010 already does for net worth.
* **Balance sheet:** each asset and liability account's balance at the latest rate on or before the statement date, rounded once per account, half away from zero (today's rule, [ADR-0020](0020-rounding-computed-postings.md)).
* **Postings,** in every statement, at the latest rate on or before their own date, rounded once each the same way. Within one entry, the last leg in each currency is derived by subtraction, so the translated entry still sums to zero.
* **Computed adjustments** (ADR-0015's gaps) on a foreign account are translated like postings, at the rate on or before the later balance's date, and keep their own counter-account: a USD fund's market gain stays in unrealised gains, a USD wallet's gap stays cash spending.
* **Exchange differences** is an equity account (135, Diferencias de conversión in the PGC), shown in the changes-in-net-worth statement next to unrealised gains. It holds only the per-account differences above, computed for asset and liability accounts.
* **Exchange accounts:** one sub-account of 135 per currency used in a cross-currency entry, the base currency included. Each currency's leg posts against its own sub-account, so every currency sums to zero. These sub-accounts are equity: their postings are translated at their own date's rate and never revalued.
* **Example:** opening net worth 900.00 EUR in a bank. A transfer converts it to 1,000.00 USD at 0.90 EUR per USD: bank −900.00 EUR against 135.EUR +900.00 EUR, and USD account +1,000.00 USD against 135.USD −1,000.00 USD, which translates to −900.00 EUR. At 1.00 on the statement date, net worth is 1,000.00 EUR. Equity is opening 900.00 + exchange difference 100.00 (1,000.00 × 1.00 − 1,000.00 × 0.90) = 1,000.00.
* Base-currency postings are never translated. A missing rate is named, never guessed.

## More Information

* B lost because currency moves would change savings, which ADR-0015 keeps for living within one's means. C lost because it misdates flows. D lost because net worth already needs one currency.
* Translation differences in equity follow how the PGC treats a foreign operation's statements, rather than its own foreign-currency items (unverified against the PGC text).
* Revisit if users want realised exchange gains in the income statement; that would move part of 135 there on conversion, as ADR-0015 does for realised gains.
