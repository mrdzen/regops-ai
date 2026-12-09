# ERRATUM-001: eval3 aggregate counts

Date: 2026-12-09. Spec: `.ai/specs/implementation/SPEC-001-DATA-LAYER.md` (phase 3). Product spec: `PRODUCT.md` §0.2.

## What was published

`spikes/001-sec-edgar/FINDINGS.md`, `spikes/001-sec-edgar/eval3/EVAL3_FINDINGS.md`, ADR-001 and the earlier
`AGENTS.md` headline say: **"12 of 15 real net-income corrections confirmed with the exact delta"**.

## What the score artifact says

Recomputed with `uv run python scripts/eval3_erratum.py` from `spikes/001-sec-edgar/eval3/score.json` (read-only):

| Measure | Count |
|---|---|
| Cases | 25 |
| Correct / safe miss / wrong | 18 / 7 / 0 |
| Expected `confirmed_correction` | 14 |
| Confirmed (correct under the eval3 methodology) | 11 / 14 |
| Confirmed with the exact delta | 10 / 14 |
| Confirmed within the ±$1 tolerance only | E43 (75,858 vs 75,857) |
| Expected confirmation, not confirmed (safe misses) | E34, E36, E45 |
| Expected `no_correction_found` / `insufficient_evidence` | 9 / 2 |

## Correct statement

eval3 (25 unseen cases, frozen code, blind golden answers): **18 correct, 7 safe misses, 0 wrong; 11 of 14 expected
confirmations found, 10 of them with the exact delta.** The "15" and "12" in the findings text cannot be traced to
`score.json`; quote the figures above.

## What is not changed

The frozen records (`FINDINGS.md`, `eval3/`) and the accepted ADR-001 are not edited; this erratum supersedes their
aggregate counts. The eval3 result is a seen result for any later code: the SPEC-001 changes are measured only by the
SPEC-004 evaluation on new cases.
