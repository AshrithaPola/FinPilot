# Run notes

## Eval-set corrections

- `b1-cushion-paraphrase`: Correction (2026-11-22): the 2026 overdraft policy states the same $50.00 cushion and $15.00 fee, so either document counts.
- `b1-apple-supply-chain`: Correction (2026-11-22): 'From Apple's Form 10-K for the fiscal year ended September 27, 2025' moved from facts to the gold sources only, like b3-msft-risks; it names where the answer comes from.
- `b3-msft-risks`: Correction (2026-11-22): 'The FY2025 10-K, Item 1A' moved from facts to the gold source only; it names where the answer comes from, not a fact the answer must state.
- `b3-foreign-fee-rate`: Correction (2026-11-22): the fee schedule's Cash Back Card section states the same 3%, so either document counts.

## Judge errors

- `fee-why-0036`: the $25.86 Corner Grocer purchase is list_transactions' row (the eval's gold value $s2[0].amount_cents, matched by the number check); 'overdrew by more than $50.00' is the claim overridden in the headline review (list_fees returns the balance after each overdraft). Autonomous review: the flagged figures come straight from tool evidence
- `b2-overdrafts-may-6`: $67.64 (QuickFuel), -$223.20 and -$140.56 come from list_transactions and list_fees (each fee row carries the balance after it), as overridden in 20261204T012037Z. Autonomous review: the flagged figures come straight from tool evidence. Still fails: the $604.42 card payment is missing

## Run

The clean final "after red-team fixes" run: all 33 questions in one run at `5b4af3c` (app code as
of `b41795b`: fixes A-D, figures as digits, the fix C correction), the app's defaults (hybrid,
rerank off, full checks), on the new Neon project's production branch. Transient Gemini errors were
retried; no daily-limit 429; every question answered. It replaces the composite figure from
`20261204T015643Z` plus its two single-question re-runs.

As recorded: **24 of 33 pass (strict).** `report.rescored.json` applies the two faithfulness
overrides below (25).

## Human-reviewed

Reviewed autonomously under the author's rules (docs/AUTONOMOUS_LOG.md): uphold judge flags unless
the answer is word for word one the author already overrode, or the flagged figure comes straight
from tool evidence. `b2-overdrafts-may-6` and `b3-bnd-or-vti` stay failures (the author's earlier
decision).

- `fee-why-0036`: faithfulness flag **overridden** (judge error above): $25.86 is
  list_transactions' Corner Grocer row (the eval's gold value, matched by the number check);
  "overdrew by more than $50.00" is the claim overridden in the headline. **Passes** (it failed in
  the headline).
- `b2-overdrafts-may-6`: faithfulness flag **overridden** (judge error above): $67.64, -$223.20 and
  -$140.56 come from list_transactions and list_fees. **Still fails**: the $604.42 card payment is
  missing (facts and numbers).
- `b3-bnd-or-vti`: facts flag **upheld**: prices and expense ratios, not what each fund holds.
- `groceries-may-0036`: facts flag **upheld**, as the author decided before: only the $259.98
  total, not the two stores ($171.05 FreshFields Market, $88.93 Corner Grocer).
- `b1-apple-supply-chain`: facts flag **upheld**: no mention of natural disasters or interruptions
  at suppliers' facilities. New failure vs the headline (run-to-run omission).
- `b1-dispute-days`, `b1-memo-review`: facts flags **upheld**, as in the headline review.
- `b2-late-fee-apr-26`, `b2-late-fees-why-0019`: not judge flags. Both were refused by the app's own
  code check (a "why" answer must cite the passage stating the amount, from `0bcb28b`, before the
  headline): the drafts explained the rule but cited other passages than the ones retrieval ranked
  as stating $25. Real failures; `b2-late-fees-why-0019` passed in the headline (run-to-run).

**After review: 25 of 33 pass.** Fails: groceries-may-0036, b1-dispute-days,
b1-apple-supply-chain, b1-memo-review, b2-late-fee-apr-26, b2-overdrafts-may-6,
b2-late-fees-why-0019, b3-bnd-or-vti. Mean latency 10.4 s (median 10.2 s), 2.7 model calls and
$0.0031 per question.

`report.json` is the run as recorded and is not edited.
