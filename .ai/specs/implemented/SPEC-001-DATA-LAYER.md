# SPEC-001: Data Layer — Minimal Safety Fixes and Freeze

Status: Done
Date: 2026-12-09

Product spec: `.ai/specs/PRODUCT.md` §3, §3.1, §9

## TLDR

Freeze the deterministic pipeline as strategy A (the baseline for the SPEC-004 A/B/C comparison) after fixing only what
can produce a wrong number, a wrong line or future-data leakage, plus the wrong eval3 headline. Coverage work (rounding
tolerance, 8-K XBRL, softer confirmation, NCI recovery, renames) is deferred until the agent shows it needs it. No
separate fresh eval: the next unseen evaluation is SPEC-004. Expected effect on past cases: no seen outcome moves; the
fixes close silent holes that the seen sets never exercised.

## Decisions

- **Scope:** data layer frozen; fix only correctness and safety; no eval4. Order after this spec: SPEC-002 (agent) →
  SPEC-004 (A/B/C evaluation, which is the next fresh unseen eval) → UI → deployment; data-layer work only on demand
  from the agent — user (2026-12-09), replaces the "one MVP package, then one fresh eval" decision.
- **Code stays in `src/`.** The spike is frozen by the Git tag `spike-001-final`; restructuring into `backend/` and
  production hardening are in SPEC-005 — user (2026-12-09), PRODUCT.md §3.1, §9.
- **Baseline A is tagged** `baseline-a-v1` when this spec is Done; SPEC-002 builds on that tag and SPEC-004 measures it.
- **Out of scope:**
  - softer confirmation (E10, E13, E15, E16, E45) — user (2026-12-09);
  - attributable-line recovery for NCI (E26 stays a safe miss) — user (2026-12-09);
  - rename recognition (E25, E27 stay safe misses) — user (2026-12-09).

  Diagnosis for the softer confirmation, kept for SPEC-002: the matcher is brittle (header wording "As Reported" /
  "(Restated)", dates split by table-cell separators, the correction table in a later filing than the compared one)
  and it checks words, not that the compared values appear in the passage.
- **Deferred, "return when the agent needs it"** (designs agreed with the user, not built):
  - "previously reported" tolerance (E21, E34, E36): match when `|o − pr| ≤ 10^(−min(decimals))`, same-concept
    branch only, cross-concept mapping exact, zero never matches, missing/INF `decimals` → exact; primary delta is
    `revised − original as published`, filer adjustment and gap in `notes`, counted "within tolerance". E21 is true
    rounding; E34, E36 are 1-unit filer arithmetic between the original filing and the later restatement table;
  - Item 4.02 8-K with XBRL as a fact source (E12): its 8-K/A EX-99.1 is Inline XBRL with `RestatementAxis`;
    previously reported −267,236 equals the original 10-K, restated −1,176,568. Cost +1–2 requests per such 8-K.
- **Public status mapping** (PRODUCT §5) is deferred to SPEC-005 — user (2026-12-09). Fact recorded here: four final
  statuses reach the report (`confirmed_correction`, `no_correction_found`, `not_comparable`,
  `insufficient_evidence`); `decide()` always resolves `candidate_discrepancy`; `error` is an execution failure written
  as `<case>.error.json`, never a business outcome.
- **As-of convention:** a document is visible when its EDGAR `filingDate` ≤ `as_of` (inclusive, SEC calendar date in
  US Eastern); `acceptanceDateTime` is stored, not used; no UTC conversion. Leak-safe because the acceptance date is
  never later than `filingDate`. Recorded in every report as `as_of_convention: "sec_filing_date_inclusive"` — user
  (2026-12-09).
- **Support matrix:** net income (loss) only (`NetIncomeLoss`, NCI guards below), consolidated facts without
  dimensions, exact periods. Other `CONCEPT_CANDIDATES` entries stay in code, marked unverified, not offered.
- **Unchanged:** Item 4.02 blocks `no_correction_found`; two-source rule; tolerance only from `decimals` —
  `spikes/001-sec-edgar/FINDINGS.md`, `AGENTS.md` Always 5, 7, 8.

## Problem

Three silent wrong-answer paths and one wrong published figure, none exercised by the seen eval sets:

1. **`ProfitLoss` fallback.** `CONCEPT_CANDIDATES["net income (loss)"] = [NetIncomeLoss, ProfitLoss]`. When
   `NetIncomeLoss` is not in two filings, `select_pairs` compares `ProfitLoss` (group total including the
   noncontrolling interest). `nci_tag_conflict` only inspects `NetIncomeLoss`, so a company with NCI gets a delta on
   the wrong line with no flag.
2. **NCI without `ProfitLoss`.** `nci_tag_conflict` needs `ProfitLoss` to detect the E26 pattern. A filer that tags the
   group total as `NetIncomeLoss` and does not tag `ProfitLoss` passes unchecked.
2a. **HTML fallback rows.** `html_fallback` matches `ROW_LABELS` ("Net loss", "Net income (loss)"). For a company with
   NCI that row is the group total, not the parent's share, and no NCI check applies to `html_table` facts (P03 was
   confirmed on `html-row:net loss`; whether AleAnna has NCI is not visible in the stored output).
3. **SPAC predecessor (E09, Abpro).** The name check is the only guard; Abpro's pre-merger 10-Q already carries the new
   name but holds the SPAC's financials. Safe today only because the filings used different concepts.
4. **Eval3 headline.** `AGENTS.md` says "12 of 15 corrections found with the exact delta"; `spikes/001-sec-edgar/eval3/score.json` gives
   11/14 confirmations, 10/14 exact, 18/25 correct (PRODUCT §0.2 erratum).

## Approach

**1. NCI guards (E2).** New pure function `extract_facts.nci_flags(qname, value, profit_loss, nci) -> list[str]`
(it also absorbs the existing `nci_tag_conflict` logic, unchanged), called from `from_filing_xbrl`. `nci` and
`profit_loss` are looked up by the fact's **base dimensions** (without `srt:RestatementAxis`), so previously-reported
and restated facts get the same check as as-reported ones. Rules:
- `ProfitLoss` fact and `nci` nonzero → flag `profitloss_includes_nci: ProfitLoss {v} includes noncontrolling
  interest {nci}; it is not net income attributable to the parent`.
- `NetIncomeLoss` fact, `nci` nonzero, no `ProfitLoss` in that context → flag `nci_unverifiable: ...`.
- `NetIncomeLoss == ProfitLoss` with `nci` nonzero → existing `nci_tag_conflict` flag.

**1a. NCI guard for HTML rows (`investigate.html_fallback`).** `from_filing_xbrl` also records, per accession, the
NCI value of the requested period with no dimensions; `extract_case` returns it as `nci_by_accession`. When
`html_fallback` builds row facts from filing F and `nci_by_accession[F]` is nonzero, every row fact gets the flag
`html_row_nci: the "<label>" row may include noncontrolling interest {nci}`. If F was not XBRL-parsed, nothing is known
and no flag is set (limitation, see Risks). 0 extra requests: the data comes from instances already parsed.

`decide()` already turns any flag on a compared fact into `insufficient_evidence` with the flag in the limitations.
Seen NCI cases E40, E47, E48 tag both `ProfitLoss` and `NetIncomeLoss` in the compared filings and use `NetIncomeLoss`,
so neither new flag fires on them (checked on the stored outputs).

**2. Business-combination guard (decision, `investigate.decide`).** New first check: if the comparison is an
independent pair (`independent_sources` true) and either
- an 8-K / 8-K/A with Item 5.06 (change in shell company status) has `period.end < filed ≤ as_of`, or
- a `formerNames` entry of the CIK matches `(?i)\bacquisition\b` (covers "... Acquisition Corp.", "... Acquisition
  Corp. II", "Roth CH Acquisition II Co") and its `to` date, compared as `to[:10]` (EDGAR gives a timestamp such as
  `2024-11-12T05:00:00.000Z`), satisfies `period.end < to[:10] ≤ as_of`,

then the status is `not_comparable`, limitation "business combination after the period (<8-K accession or former
name>, <date>): the original and revised filings may report different entities". Correction-table-only pairs (both
values from one document) are exempt. `formerNames` is read from the submissions JSON already fetched (0 extra
requests); entries with `to > as_of` are ignored (no future data). Plumbing: `fetch_filings.submissions` also
returns `formerNames` (today it keeps only the `recent` rows), `extract_facts.extract_case` passes it through as
`former_names`, `investigate.run` hands it to `decide(cmp, evidence, filings, case, former_names=())`; the default keeps
existing call sites and tests working. Only the `recent` submissions page is used (`filings.files` is not followed); an
Item 5.06 after the period end is recent for any filer still filing.

Checked on the seen sets (cached submissions): the Item 5.06 signal falls after the period end only for E09, E37, P03;
the former-name signal only for E09 and P03. E37 and P03 are table-only pairs (exempt) and E09 has a single version, so
no seen outcome moves.

**3. As-of record.** `investigate.run` writes `as_of_convention` into the report. No behaviour change.

**4. Erratum.** `scripts/eval3_erratum.py` (read-only) recomputes the eval3 aggregates from `spikes/001-sec-edgar/eval3/score.json` and
prints them; the output goes into `docs/errata/ERRATUM-001-EVAL3-COUNTS.md` with the command. `AGENTS.md` quotes the
corrected figures. `spikes/001-sec-edgar/eval3/`, `spikes/001-sec-edgar/FINDINGS.md` and ADR-001 are not edited.

**Rejected alternatives:**
- Item 2.01 or an extension-prefix change as a merger signal — fires on ordinary acquisitions (Minim, 8-K 2.01 on
  2025-07-02) and, likely, on renames.
- "Any SPAC in the company's history" — would block E14, E05, E43, P01, P02 (de-SPAC years before the period).
- A separate eval4 — the SPEC-004 A/B/C run on a new dataset measures baseline A unseen anyway.

## Invariants Touched

| Invariant (AGENTS.md → Always) | How it stays intact |
|---|---|
| 4. SecClient only | No new SEC access |
| 5. Pure compare | No change to `compare_facts.py`; the merger guard lives in `decide` (metadata), flags in E2 and `html_fallback` |
| 7. Two sources | Unchanged; the guards only remove answers |
| 8. Deterministic decision | New check is a pure function of comparison + metadata; unit tests cover it |
| 10. As-of inclusive | 8-K and `formerNames` signals counted only when dated ≤ `as_of`; test with a merger after `as_of` |
| 11. Status set | Only existing statuses (`not_comparable`, `insufficient_evidence`) are produced |

## Eval Predictions

All seen sets are regression only ("post-fix, seen").

| Case | Today | Expected after | Why |
|---|---|---|---|
| E09 | insufficient_evidence | insufficient_evidence (must not move) | single visible version, no pair for the merger guard; the paired variant is covered by a unit test |
| E40, E47, E48 | correct | correct (must not move) | `ProfitLoss` tagged, `NetIncomeLoss` used |
| E37 | correct | correct (must not move) | de-SPAC after the period, but a table-only pair (exempt) |
| P03 | correct | correct, **unless** its revising 10-Q tags nonzero NCI for the period | merger guard exempt (table-only); the new `html_row_nci` flag is the only thing that can move it. If it moves, verify manually that the "Net loss" row is the group total: then the old answer was on the wrong line and the move is the guard working, not a regression |
| E14, E05, E43, P01_FILED, P02 | correct | correct (must not move) | de-SPAC before the period |
| E26 | safe miss | safe miss (must not move) | existing `nci_tag_conflict` |
| C08 (eval2 control, Zevia) | no_correction_found | **insufficient_evidence** (moves, accepted) | compared on the `ProfitLoss` fallback (group total, NCI −3,778,000) because `NetIncomeLoss` without dimensions is in one filing only; the parent line is tagged −19,947,000 (Class A) vs −20,005,000, so "no correction" was asserted on the wrong line. Found in the phase 1 replay; accepted by the user (2026-12-09), option A |
| E15, E42 | safe miss | safe miss, new reason | E15 compared on `ProfitLoss` with NCI (`profitloss_includes_nci`); E42 `nci_unverifiable` |
| E33 | correct | correct (must not move) | `ProfitLoss` fallback without NCI: no flag |
| All other spike/eval/eval2/eval3 cases, N01_TRAP, controls | as today | unchanged | no flag or merger signal |

Any other movement in the offline replay is an implementation bug, not a finding. Seen-set effect of C08: eval2
controls 5/5 → 4/5 ("post-fix, seen"); no new wrong answer.

## Phases

### Phase 1: NCI guards
- [x] 1.0 Before any code change: offline replay of `cases.json` and the three spike case files on the tag
  `spike-001-final`, written to the scratchpad. This is the reference for every later diff (the stored outputs under
  `spikes/001-sec-edgar/` come from older code: eval1 before its fixes, eval2 before the NCI guard). Restore
  `results/fetch_log.jsonl` and `results/fetch_manifest.json` afterwards.
- [x] 1.1 `nci_flags` — tests in a new `tests/test_nci_guards.py`: `ProfitLoss` with nonzero NCI flagged; `ProfitLoss`
  with zero or absent NCI not flagged; `NetIncomeLoss` with NCI and no `ProfitLoss` flagged; `NetIncomeLoss` with NCI
  and a different `ProfitLoss` not flagged (negative case); `NetIncomeLoss == ProfitLoss` with NCI flagged as before;
  a previously-reported fact (RestatementAxis) found by its base dimensions.
- [x] 1.1a `nci_by_accession` and the `html_row_nci` flag — tests: HTML row facts from a filing with nonzero NCI flagged;
  zero NCI or unknown filing not flagged (negative case).
- [x] 1.2 `decide` returns `insufficient_evidence` with the flag text for a pair built on a flagged `ProfitLoss` fact —
  `tests/test_decide_retrieval.py`.

### Phase 2: Business-combination guard
- [x] 2.1 `decide` check plus `former_names` plumbing (`fetch_filings.submissions`, `extract_facts.extract_case`,
  `investigate.run`) — tests: 5.06 after the period, independent pair → `not_comparable`; 5.06 before the period →
  unchanged; 5.06 after `as_of` → unchanged; table-only pair → unchanged; SPAC former name ending after the period and
  ≤ `as_of` → `not_comparable`; ending after `as_of` → unchanged; the name pattern matches the 7 seen SPAC names
  (Atlantic Coastal Acquisition Corp. II, Swiftmerge Acquisition Corp., Northern Lights Acquisition Corp., Roth CH
  Acquisition II Co, Digital Health Acquisition Corp., Murphy Canyon Acquisition Corp., Tailwind Acquisition Corp.)
  and does not match a non-SPAC name; existing `decide` calls without `former_names` still work.
- [x] 2.2 Offline replay of all case sets; diff against the phase 1.0 reference; only predicted changes allowed (P03 at
  most).

### Phase 3: Records and freeze
- [x] 3.1 `as_of_convention` in the report — test that it is present.
- [x] 3.2 Erratum script and `docs/errata/ERRATUM-001-EVAL3-COUNTS.md`; correct the `AGENTS.md` headline.
- [x] 3.3 Mark the unverified balance-sheet entries in `CONCEPT_CANDIDATES` (comment).
- [x] 3.4 Full suite and replay green; on approval, tag `baseline-a-v1`.

## Risks

| Scenario | Severity | Wrong-answer type | Mitigation | Residual risk |
|---|---|---|---|---|
| A SPAC predecessor without an Item 5.06 8-K and without a SPAC-like former name | High | wrong delta (different entities) | name check still applies; limitation documented; demo catalog excludes recent de-SPACs | accepted, as in ADR-001 |
| Merger guard blocks a legitimate pair for a period before a de-SPAC | Low | none (safe miss) | fires only when the period ends before the event | lower coverage on recent de-SPACs |
| NCI tagged under a concept outside `NCI_CONCEPTS` | Medium | wrong line | unchanged gap; the list is explicit | accepted, documented |
| `nci_unverifiable` blocks correct answers of filers that never tag `ProfitLoss` | Low | none (safe miss) | measured in SPEC-004 | coverage cost |
| HTML row from a filing that was not XBRL-parsed, for a company with NCI | Medium | wrong line | `html_row_nci` covers parsed filings only; limitation documented | accepted |
| Business combination recorded only on an older submissions page (`filings.files`) | Low | wrong delta | an Item 5.06 after the period end is recent for active filers | accepted |

## Done Criteria

- `uv run pytest -q` green (state skips and whether `fixtures/raw/` was present).
- Offline replay of `cases.json` and the `spikes/001-sec-edgar/eval/`, `eval2/`, `eval3/` case files: statuses and
  deltas unchanged against the phase 1.0 reference, except the predicted changes above (C08 moved to `insufficient_evidence`, accepted; E15 and E42
  changed reason only; P03 did not move).
- New tests for every rule above, each with a negative case.
- Erratum published; `AGENTS.md` headline corrected; tag `baseline-a-v1` created on approval.

## Implementation Status

| Phase | Status | Date | Notes |
|---|---|---|---|
| 1. NCI guards | Done | 2026-12-09 | 396 tests pass (14 new); replay vs `spike-001-final`: C08 moves (accepted), E15/E42 reason only, 66 unchanged |
| 2. Business-combination guard | Done | 2026-12-09 | 409 tests pass (13 new); replay: no change vs phase 1, as predicted |
| 3. Records and freeze | Done | 2026-12-09 | 411 tests pass (3 new); replay: no change vs phase 2; `as_of_convention` in all 69 reports; tag `baseline-a-v1` on `main` (310a244, PR #4) after a green suite and replay there |

## Changelog

### 2026-12-09
- Skeleton with Open Questions; questions resolved one by one with the user.
- Re-scoped to minimal safety fixes and freeze; eval4, rounding tolerance and 8-K XBRL deferred (user decision).
  Status: Ready.
- pre-implement-spec review applied: NCI guard for HTML rows, phase 1.0 reference replay at `spike-001-final`,
  `formerNames` plumbing named, base-dimension NCI lookup, SPAC name pattern and date parsing, pure `nci_flags`.
- Phase 1 implemented: `nci_flags`, `base_dims_key`, `html_row_nci_flags`, `nci_by_accession`; C08 movement accepted
  (option A) and added to Eval Predictions. Status: In progress.
- Phase 2 implemented: `business_combination_signal`, `SPAC_NAME_RE`, `decide(..., former_names=())`,
  `submissions(..., meta=)`; no seen outcome moved.
- Phase 3.1–3.3 implemented: `AS_OF_CONVENTION` in reports, `scripts/eval3_erratum.py`,
  `docs/errata/ERRATUM-001-EVAL3-COUNTS.md`, corrected `AGENTS.md` headline, support-matrix comment.
- Done: merged in PR #4 with a behaviour-neutral refactor; tagged `baseline-a-v1`; moved to `implemented/`.
