---
status: accepted
date: 2026-12-06
decision-makers: Juanma
---

# Cash, reconciliation and closing a month: counts as balances, flags resolved by the user, soft close

## Context and Problem Statement

[ADR-0015](0015-financial-model-hidden-double-entry-journal.md) already decides two things. A gap on a wallet becomes cash spending. A gap on a bank, broker-cash or loan account that its postings don't explain is flagged. What is left: how a cash count is recorded, how the user resolves a flag, and what closing a month does. Decided in [#89](https://github.com/juanmaaf/Fullscope/issues/89): a closed month gets a soft lock.

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks |
|---|---|---|---|---|---|
| A. Flags only, no close | Uses ADR-0015 as is; nothing new to store | None | Low | None | Nothing marks a month as checked; old months change silently |
| B. Flags resolved by the user, soft close (edits to a closed month need a confirmation) | Each check is the bank file's balance; a closed month warns before it changes | None | Low: one close date, one adjustment template | None | A warning can be clicked through |
| C. Cleared rows, then reconcile and lock (Actual, [docs](https://actualbudget.org/docs/accounts/reconciliation)) | Works without a file balance | None | Medium: a cleared flag on every posting, a reconcile screen | None | Repeats what the file's running balance already checks |
| D. Hard close: closed months refuse edits until reopened | Strongest protection | None | Low | None | A late refund or a bank correction needs a reopen first |

No option makes an outbound call ([ADR-0008](0008-local-only-no-outbound-calls.md)).

## Decision Outcome

Chosen option: "B. Flags resolved by the user, soft close", because the bank file's running balance already checks every row, so the only new state is one close date, and a soft lock protects checked months without blocking a late correction.

### Consequences

* Good, because a month is reconciled when its accounts have no flags, with no per-row state.
* Good, because every correction is an entry the user made, so it stays traceable.
* Bad, because a soft lock relies on the user reading the warning.
* **A cash count is a balance record on the wallet** (570, [ADR-0016](0016-chart-of-accounts-and-categories.md)). Balances are already one per account and date, so a second count on the same day replaces the first. ADR-0015 turns the gap into cash spending: a shortfall adds to it, a surplus reduces it.
* **A flag is resolved by the user**, in one of two ways: add the missing entries (usually by importing the missing file), or record an explicit adjustment entry for the difference against an account the user picks, Unexplained changes by default. The adjustment is stored, dated and shown as one; nothing is booked automatically.
* **Closing a month** stores one date: "closed through" the month's last day. Closing is refused while any flagged gap begins on or before that date, even if it ends after it.
* **After closing**, creating, editing or deleting an entry or balance whose old or new date is on or before the close date needs an explicit confirmation from the API and a warning in the UI. So does merging categories or changing a category's parent when that moves postings dated in a closed month. Reopening moves the date back.
* Withdrawals and deposits are transfers between 572 and 570 and don't touch the income statement.

## More Information

* A lost because nothing marks a month as checked. C lost because cleared flags repeat the file's running-balance check. D lost because a hard lock turns every late correction into reopen, edit, close.
* A bank's value date doesn't affect reconciliation: balances and entries use the operation date (ADR-0015); importing is [#101](https://github.com/juanmaaf/Fullscope/issues/101).
* Revisit if users reconcile accounts with no file (no running balance); cleared rows (C) would then help.
