---
status: accepted
date: 2026-12-07
decision-makers: Juanma
---

# Balances with people: a person account each, and a split entry for shared bills

## Context and Problem Statement

People share bills, lend money and pay each other back, often by Bizum. [ADR-0016](0016-chart-of-accounts-and-categories.md) already fixes where it lives: 552 Balances with people, one two-way account per person, created by the user; positive means they owe you (an asset), negative means you owe them (a liability). Bizum rows always go to review ([ADR-0019](0019-importing-bank-and-broker-files.md)). To decide: how one bank row becomes my share plus theirs, how a repayment settles a balance, and how this fits the entry templates and imports.

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks |
|---|---|---|---|---|---|
| A. Person accounts with today's templates only: lending and repayments are transfers; a shared bill is two entries, the whole amount to the person, then my share as an expense paid from the person's account (Firefly III's "I am owed" liabilities, [docs](https://docs.firefly-iii.org/how-to/firefly-iii/finances/liabilities/)) | Correct figures, no new template | Two entries per shared bill, the second easy to forget | Low | None | A forgotten second entry leaves the whole bill as owed to me |
| B. Person accounts and a split template: as A, plus one entry paid from one account, my share to a category, the rest to one or more people (Beancount's receivable per person, [guide](https://beancount.github.io/docs/sharing_expenses_with_beancount/); YNAB's split transactions with Splitwise, [guide](https://support.ynab.com/en_us/splitwise-and-ynab-a-guide-H1GwOyuCq)) | One step for the common case; works on an imported row | Pick the people and their shares once per bill | Medium: the first template with a variable number of legs | None | Shares must add up to the total; an even split needs a rounding rule |
| C. Shared expenses kept apart, Splitwise-style: groups, who paid, shares, settle-up suggestions, posted to the journal from there | Handles group trips with many payers | Keep a second list of expenses | High: a second model beside the journal | None | Two places for one expense; the vision's single picture splits |
| D. No person accounts: a "Lent" category or a note on the entry | Nothing new | None | None | None | Loses who owes what; contradicts ADR-0016's 552 |

No option makes an outbound call ([ADR-0008](0008-local-only-no-outbound-calls.md)).

## Decision Outcome

Chosen option: "B. Person accounts and a split template", because a shared bill is one entry, in the manual form and in import review, and every other case (lending, repaying, someone paying for me) already fits the templates there are.

### Consequences

* Good, because a person is an account of a new type under 552, with a name and a currency, so it works in every template: a loan or a Bizum repayment is a transfer; a bill a friend paid for me is an expense paid from their account.
* Good, because the split entry posts the paying account −total, my category +my share and each person +their share. My share may be zero (I paid it all for them).
* Good, because only my share reaches the income statement and budgets ([ADR-0023](0023-budgets-monthly-limits-valid-until-changed.md)); the rest is a balance owed to me, in net worth by sign.
* Good, because an even split rounds each share once, half away from zero, and one leg takes the rest by subtraction ([ADR-0020](0020-rounding-computed-postings.md)): my share, or the last person's when I'm not in the split.
* Bad, because a split must stay in one currency: the paying account's, which every person's account in it must share. A split across currencies is refused, as a transfer across currencies is in import review.
* Bad, because a repayment by Bizum has no counterpart file to match: the user confirms it as a transfer to the person in review. Imports don't suggest a person; rules keep mapping text to categories only.

## More Information

* People are listed with the accounts, under "Balances with people", each showing "owes you" or "you owe", and its entries. 552 keeps its flagged role ([ADR-0016](0016-chart-of-accounts-and-categories.md)): a balance the user records ("Ana says it's 25") that doesn't match the entries is flagged.
* A gift is not a balance: it is an expense or income category.
* A lost because the second entry is easy to forget, and a forgotten one overstates what people owe. C lost because it keeps a second model of expenses beside the journal. D lost because it contradicts ADR-0016 and can't say who owes what.
* Revisit if users ask for group trips with several payers (C), or for splits across currencies.
