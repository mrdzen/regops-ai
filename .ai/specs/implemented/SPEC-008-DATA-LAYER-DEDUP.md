# SPEC-008: Data-Layer Dedup — One Copy of Shared Rules, No Behaviour Change

Status: Done
Date: 2026-12-10

Product spec: `.ai/specs/PRODUCT.md` §3.1 (data layer frozen as baseline A)

## TLDR

The SPEC-002 cleanup review found rules written more than once across the frozen data layer and the agent. They were
left alone there because data-layer changes are Ask First. This spec keeps one copy of each, with no change to any
answer. Proof: the offline replay of the seen case sets (pipeline and fake-model agent) is identical before and after.
Expected effect on eval outcomes: none; no E-numbered case may move.

## Decisions

- **Separate branch `refactor/data-layer-dedup`**, after SPEC-002 merged — user (2026-12-10).
- **Number SPEC-008**: a cleanup, not an MVP item, so it takes the next free number above the `PRODUCT.md` §9
  reservations — user (2026-12-10, plan approval). `PRODUCT.md` is not edited.
- **Data-layer files may be touched** for this spec only, with no behaviour change — user (2026-12-10).
- **New tag `baseline-a-v1.2`** on `main` after the merge, once the suite and the offline replay are green there;
  SPEC-004 measures strategy A at it, so A and C run from one code version — user (2026-12-10). `baseline-a-v1.1`
  and `baseline-a-v1` are not moved and stay historical freeze points (SPEC-002 refers to `v1.1`).

## Changes

| Was written | Now | Used by |
|-------------|-----|---------|
| Item 4.02 8-K test, 4 copies | `models.is_item_402` | `investigate.post_period_402`, `retrieve_evidence.candidate_documents` |
| Post-period 4.02 notices (period end ≤ filed ≤ as_of), 3 copies | `investigate.post_period_402` | `confirming_sources`, `decide` |
| Accessions that may confirm a correction, 2 copies | `investigate.confirming_sources` | `confirming_evidence`, agent `_confirming_sources` (prompt) |
| `case.get("base_case", case_id)`, 6 copies | `models.fetch_case_id` | `investigate`, `retrieve_evidence`, `agent/run.py`, `ToolContext` |
| Evidence id formula (baseline inline, agent `search.evidence_id`) | `retrieve_evidence.evidence_id` | baseline retrieval, agent tools |
| `Evidence` built from a block, 2 copies; text cap 1500 twice | `retrieve_evidence.block_evidence`, `BLOCK_CHARS` | baseline retrieval, agent `get_evidence` |
| Batch error record, 2 copies | `investigate.write_case_error` | `investigate.main`, `agent/run.main` |

The data layer no longer imports from `agent/` for any of these (the id formula moved down, not up).

Not changed: `business_combination_signal` (Item 5.06 is matched on comma-split items, a different rule), the batch
loops (different outputs), `_blocks`, the report `strategy` field, the checkpoint state.

## Acceptance

- Offline replay before and after, normalized only for timestamps, run ids and durations, is identical for
  `cases.json` and `spikes/001-sec-edgar/eval3/cases_eval3.json`: `src.investigate --all --mode offline --no-llm`
  (7 + 25 reports) and `src.agent.run --all --mode offline --model fake --no-checkpoint` (7 + 25 reports), and so
  are the CLI summary lines.
- New tests in `tests/test_decide_retrieval.py`: the 4.02 window boundaries (period end and as_of inclusive, 8-K/A,
  items list, non-8-K), the confirming sources, and literal baseline evidence id, section and locator strings for a
  primary and a non-primary document.
- Validation commands green: pytest (no skips), ruff, ruff format, mypy, harness.

## Changelog

- 2026-12-10: written and implemented in one change; replay identical (64 reports); tag `baseline-a-v1.2` after merge.
