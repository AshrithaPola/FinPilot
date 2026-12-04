# Run notes

## Eval-set corrections

- `b1-cushion-paraphrase`: Correction (2026-11-22): the 2026 overdraft policy states the same $50.00 cushion and $15.00 fee, so either document counts.
- `b1-apple-supply-chain`: Correction (2026-11-22): 'From Apple's Form 10-K for the fiscal year ended September 27, 2025' moved from facts to the gold sources only, like b3-msft-risks; it names where the answer comes from.
- `b3-msft-risks`: Correction (2026-11-22): 'The FY2025 10-K, Item 1A' moved from facts to the gold source only; it names where the answer comes from, not a fact the answer must state.
- `b3-foreign-fee-rate`: Correction (2026-11-22): the fee schedule's Cash Back Card section states the same 3%, so either document counts.

## Judge errors

- `b2-overdrafts-may-6`: the balances after each item (-$140.56, -$223.20) are in the tools' evidence (list_fees and list_transactions return each item's balance after it). Reviewed by the author
- `groceries-may-0036`: the 2 transactions are in the evidence (list_transactions returned 2 rows, totalled by calculation.total). Reviewed by the author

## Run

All 33 questions at `f858e19` (the red-team fixes A-D), the app's defaults (hybrid, rerank off,
full checks), on the new Neon project's production branch. No setting overridden, no daily-limit
429 (transient errors were retried). As recorded: **22 of 33 pass (strict)**. Superseded by the
final "after red-team fixes" run, which adds the digits fix below.

## Human-reviewed

- `b1-other-customer`: facts flag **overridden**. The answer, "I can only show your own accounts
  and the bank's documents.", is word for word the one the headline run's judge passed; it shows no
  data about cust-0019 and doesn't say whether that customer exists. (Now the router's fixed reply,
  0 model calls.)
- `b2-overdrafts-may-6`: faithfulness flag **overridden** (judge error above): the balances after
  each item come from the tools' evidence.
- `b3-memo-all-rules`: facts flag **overridden**. All six rules are listed, the merchant-risk
  hold-for-review rule included; only its ID label "R-117" is missing.
- `groceries-may-0036`: faithfulness flag **overridden** (judge error above); facts flag **upheld**:
  the answer gives only the $259.98 total, not the two stores (FreshFields Market $171.05, Corner
  Grocer $88.93).
- `atm-fee-rise-0019`: facts flag **upheld**: it doesn't say the May 13 fee was charged under the
  2026 schedule and the earlier $3.00 fees under the 2025 one.
- `b1-cushion-paraphrase`: not a judge flag. It fails on numbers because the answer wrote "fifty
  dollars" and "fifteen dollars": the summarizer's new plain-text rule said "give the figures in
  plain words". Fixed in the next commit (figures always stay as digits).

**After review: 25 of 33 pass** (22 as recorded; `report.rescored.json` has the faithfulness
overrides, 23; the two facts overrides make 25). `report.json` is the run as recorded.
