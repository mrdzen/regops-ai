# SPEC-003: RAG Verification — Value-Based Confirmation and Checked Causes

Status: Done
Date: 2026-12-10

Product spec: `.ai/specs/PRODUCT.md` §4 (completion condition, initial RAG), §5 (cause status), §9
Builds on: `main` after SPEC-008 (Git tag `baseline-a-v1.2`, commit `5ebcca4`), SPEC-002 (agent, strategy C)

## TLDR

Close the three items SPEC-002 moved here. (1) A value-based confirmation path: a correction is also confirmed when a
table row of an accepted source shows the comparison's own two values and their difference, so exact correction
tables that the word rule refuses (E13, E45) can confirm. (2) A verbatim-quote check on cited causes: a claim whose
quote is found in its passage is labelled `quoted` instead of `cited_unverified`. (3) A recorded decision on
embeddings and pgvector: not built. Expected effect on the 69 seen cases: E13 and E45 move to
`confirmed_correction` under both strategies (the table is already in baseline evidence); E10 does not move; no
confirmed, negative or `not_comparable` case moves.

## Decisions

- **Scope: only the three moved items** (value-based confirmation, cause check, embeddings decision). The Item 4.02
  rule, rounding, renames, the tagging flag and single-version refusals are not touched; SPEC-004 measures them as
  they are. Of the 31 seen refusals of baseline A (12 Item 4.02, 5 single version, 4 tagging flag, 4 strict
  confirmation, 3 rounding, 2 renames, 1 trap) only the 4 strict-confirmation cases are in reach. Relaxing the
  Item 4.02 rule is decided after SPEC-004, from fresh-eval data — user (2026-12-10).
- **The value rule is shared by strategies A and C**: it goes into `investigate.confirming_evidence`, so `decide`
  stays one rule and is still re-run unchanged on the larger evidence registry. After the merge `main` is tagged
  `baseline-a-v1.3`, and SPEC-004 measures both strategies there. The offline replay diff of the 69 seen cases
  (before / after) is listed in this spec, and every moved case is read against its passage. Whether SPEC-004 also
  runs A at `baseline-a-v1.2` to show the rule's own effect is decided in SPEC-004 — user (2026-12-10).
- **Shape of the value rule** — user (2026-12-10). It is an added path next to the word rule; the word rule is
  unchanged, so nothing confirmed today can be lost. An evidence block confirms when all of these hold:
  - it comes from a `confirming_sources` accession filed <= `as_of`;
  - it is a table block, and one row (a ` | ` segment, as `retrieve_evidence._blocks` builds it) holds three
    consecutive numbers that read the original value, their difference and the revised value in that order
    (before | adjustment | after; the values may coincide, e.g. 2,000 -> 1,000 with a difference of 1,000). Code
    review (2026-12-10): any three positions let a date in the row label or another period's column supply the
    difference;
  - numbers are compared as absolute `Decimal` values and must be exactly equal after the table's stated scale
    ("in thousands", "in millions") is applied; no rounding tolerance, so the rounding refusals do not move;
  - the original and the revised value each have at least 4 significant digits;
  - the block names the case period end date (`investigate._period_terms`);
  - the block has a correction-table header: at least one "before" word ("previously", "as reported", "as
    originally", "as filed") **and** at least one "after" word (restat-, revis-, correct-, adjust-). One word alone
    is not enough: "Eliminations and adjustments" in a consolidating schedule and "Adjusted EBITDA" in a non-GAAP
    reconciliation have an "after" word but no "before" word (audit finding, 2026-12-10). Words match on word
    boundaries; "adjusted" and "correctly" are not "after" words; the word rule's `LEGAL_RESTATE` and `BOILERPLATE`
    filters apply first, and a block that mentions non-GAAP or EBITDA never confirms (code review, 2026-12-10: "GAAP
    as reported | Adjustments | Non-GAAP adjusted" and "Amended and Restated ... as filed" passed the loose header
    check). E13 ("Previously Report ... Restated"), E45 ("As Previously Stated ... As Restated") and E16 ("As
    Reported ... As Restated") pass.
  Two-column tables ("as reported / as restated" with no adjustment column) do not confirm; a safe miss, revisited
  only if a fresh eval shows many. Rejected: two values in a row with no third number and no word — a consolidating
  table ("Parent | Subsidiaries | Consolidated") would confirm a wrongly paired comparison.
- **Cause check: a verbatim quote, checked by code; no verifier model call** — user (2026-12-10). The report model
  returns a quote with each cause claim. `final_gate` checks that the quote is a substring of one cited passage
  (whitespace-normalised, with a minimum length). A claim that passes is labelled `quoted`; one that does not stays
  `cited_unverified`; no claims is `unknown`. `supported` is not used: the quote proves the words are in the source,
  not that they mean the claim, and the reader sees both side by side. A model verifier (and the labelled examples
  it needs) is decided after SPEC-004, from the hand-scored causes. The new label `quoted` needs a PRODUCT.md §4/§5
  status note (asked for first). PRODUCT.md §4 "evaluate the semantic check on labeled examples" stays open: the
  quote check is not a semantic check, and the note says so.
- **No labelled example set and no live batch for the cause check in this spec**: the quote check is deterministic
  and is tested with the fake model; root-cause accuracy is measured by hand in SPEC-004 — follows from the decision
  above.
- **No embeddings and no pgvector in this spec** — user (2026-12-10). No trace shows a keyword miss: in the offline
  check below the right table is found by keyword search in E13, E16 and E45 (ranks 3 to 11 by generic terms), and
  E13, the one suspected miss, was already in baseline evidence. Vector search is designed only if a fresh eval
  shows a passage that was in a visible filing and that keyword search could not reach. SPEC-004 is asked to
  measure that (Notes for SPEC-004). The decision is recorded as a PRODUCT.md status note (asked for first).
- Number and slug `SPEC-003-RAG-VERIFICATION` are reserved in `PRODUCT.md` §9.
- The value-based check, the semantic cause check and the embeddings decision were moved here by the product owner
  — SPEC-002 Decisions and "PRODUCT.md Differences" (2026-12-10), PRODUCT.md v1.4.
- **Offline check of the four strict-confirmation cases** (2026-12-10; cached filings, no network, no model; seen
  cases, not accuracy). For each, the primary documents of the `confirming_sources` were split with
  `retrieve_evidence._blocks` and searched for both compared values:
  - E13: block 41 of the revising 10-Q, a table headed "As of or For the Three Months Ended March 31, 2025 |
    Previously Report Restatement Adjustments Restated", row "Net loss (a)(b) ( 38,001,987 ( 5,675,971 ( 32,326,016".
    It foots, and it is already in baseline evidence. The word rule refuses it because the heading says "Previously
    Report". So E13 was not a search miss: keyword search ranks the block 3rd of 22.
  - E45: blocks 554, 558 and 560 of the revising 10-K/A hold "Net income 3,154,207 ( 1,392,298 1,761,909" under
    "As Previously Stated Restatement Adjustments As Restated"; block 554 is already in baseline evidence.
  - E16: blocks 365 and 376 of the revising 10-K hold "( 14,384,526 ( 2,769,719 ( 17,154,245" under "As Reported
    Adjustments As Restated"; none is in baseline evidence (the agent found 376 in live batch 1, and the word rule
    accepted it). Signs are not kept by the block splitter, so absolute values are the only option.
  - E10: no block of the revising 10-Q holds both compared values (58,734 and 59,659, in thousands). Block 33 is the
    "As reported / Correction / As revised" layout, but it is a text block, not a table, and it has no net loss row
    (cost of goods sold 486, selling 171, interest 268; they sum to the delta 925). The value rule does not reach
    E10; this corrects the SPEC-002 note that it would.
- Passages confirm only from `investigate.confirming_sources` (the revising filing, the correction-table filing, a
  post-period Item 4.02 8-K) — `src/investigate.py`. The value rule keeps this bound.
- Status can move only for `candidate_discrepancy` with no quality flag and no business-combination signal; the
  order of checks in `decide` is unchanged — `src/investigate.py`.
- The cause label is not a status and not a number, so a model verdict on it does not break Always 9; the status
  still comes only from `investigate.decide`.
- The tool signature of `search_filing_sections` must not change if vector search is ever added — SPEC-002.
- No saved agent traces are in the repo (`results/agent/` is absent); the live batch 1 record is the SPEC-002 text.
- Whole spec on one branch, `feat/spec-003-rag-verification`, one draft PR — user preference (2026-12-10).

## Problem

1. **The word rule refuses exact correction tables.** `investigate.confirming_evidence` needs a `STRONG` phrase, the
   period date and the concept words (or "previously reported" in a table). E13 fails on a heading typo ("Previously
   Report"), E45 on "previously stated" and "Net income" for a "net income (loss)" case. Both blocks show the
   comparison's two values and their difference in one row (eval2 finding 2, eval3 finding 3, SPEC-002 Phase 4.2).
2. **A cited cause is never checked against its passage.** `final_gate` checks that a citation is registered, filed
   <= `as_of` and has a local locator. A claim that cites a real passage about another matter is kept, labelled
   `cited_unverified`, and the report does not show which words of the passage it rests on.
3. **PRODUCT.md §4 and §6 name embeddings and pgvector**, and SPEC-002 left the decision open.

## Approach

**1. Value rule (decision step; pure, no I/O, no model).** A new pure function in `src/investigate.py`,
`value_confirms(cmp, e, case) -> bool`, and one added branch in `confirming_evidence`: a block from a confirming
source filed <= `as_of` is accepted when the word rule accepts it **or** `value_confirms` does. `decide` and its
signature do not change; the order of its checks (business-combination guard, tagging flag, then confirmation) does
not change. `value_confirms` returns true only when all hold:

- `cmp.original` and `cmp.revised` exist and differ;
- the block is a table block (`Evidence.section` says `table block`, as `retrieve_evidence.block_evidence` writes it);
- the block text, after `LEGAL_RESTATE` is removed and with no `BOILERPLATE` match, names the period end date
  (`_period_terms`), does not mention non-GAAP or EBITDA, and has both a "before" word (`previously`,
  `as reported`, `as originally`, `as filed`) and an "after" word (`restat...`, `revised`, `revision(s)`,
  `correction(s)`, `corrected`, `adjustment(s)`); word boundaries, case-insensitive, whitespace-normalised;
- one row (the block text split on ` | `) holds three consecutive number tokens whose absolute `Decimal` values,
  multiplied by the block's stated scale (`in thousands` -> 10^3, `in millions` -> 10^6, else 1), equal
  `abs(original)`, `abs(revised - original)` and `abs(revised)` exactly, in that order;
- the printed original and revised numbers each have at least 4 significant digits (digits left after removing
  separators, leading zeros and trailing zeros).

Numbers are parsed from the printed text to `Decimal` (never float). A scale stated outside the block, a rounded
"previously reported" value, a two-column table, a row read after / adjustment / before, a numeric footnote marker
between the cells and a table laid out without `<table>` (E10) do not match: safe misses. Known limitation (code
review, 2026-12-10): the scale is read from the whole block, so a caption above the `<table>` is not seen and a row
label such as "(shares in thousands)" counts; markers like "$000s" are not recognised. Each gives a scale that does
not match the XBRL value, so the row is a safe miss, never a false confirmation. Evidence text is capped at 1,500 characters per block (`BLOCK_CHARS`), so a row past the cap is not seen:
also a safe miss.

**2. Quote check (agent `report` and `final_gate`).** `ReportClaim` gains `quote: str | None`. The report prompt
(`agent-v3`) asks for one verbatim quote of at most 300 characters per claim, copied from a cited passage. The 300
limit is checked in `gate_claims`, not by a Pydantic `max_length`: `ReportClaim` forbids invalid fields, so a schema
limit would reject the whole report (`report rejected by schema`) for one long quote; a quote over 300 characters
is dropped and its claim is `cited_unverified`. `gate_claims` keeps its citation rule and adds a per-claim field
`support`: `quoted` when the quote is 20 to 300 characters long after normalisation and is a substring of the
normalised text of one cited evidence item; else `cited_unverified`, with the quote dropped from the report when it
is not found. Normalisation, applied to both sides: whitespace runs to one space; typographic quotes and
apostrophes to `'` and `"`; non-breaking hyphens, en and em dashes and the minus sign to `-`; the ellipsis
character to `...`; no space just inside a bracket (the splitter stores "(38,001,987" as "( 38,001,987"; code
review, 2026-12-10). A rejected quote is kept in `rejected_quote` for review. A quote of a table row that leaves out the ` | ` separators
does not match: a safe miss (the label only stays `cited_unverified`). The cause label is `quoted`
when every kept claim is `quoted`, `cited_unverified` when any kept claim is not, `unknown` when no claim is kept.
No model call is added. `GRAPH_VERSION` becomes `spec-003-v1`. `src/llm.py` (the E5 step of strategy A) is not
changed.

**3. Embeddings.** No code. The decision and its evidence are in Decisions.

**Rejected alternatives:**
- Widening the `STRONG` word list ("previously stated", "as revised") — the same brittle approach; the next filing
  uses another wording, and words do not tie the passage to the compared numbers.
- Two values in one row without the third number — see Decisions (consolidating tables).
- A verifier model call for causes — an unmeasured model verdict would be shown as `supported`; decided after
  SPEC-004.
- Building vector search now — nothing in the traces for it to improve, so its effect could not be predicted or
  checked.

## Invariants Touched

| Invariant (AGENTS.md -> Always) | How it stays intact |
|---|---|
| 3. Money is `Decimal` | Table numbers are parsed from text to `Decimal`; equality is exact; no float, no tolerance. |
| 4. SEC HTTP only through `SecClient` | No new fetch. The rule reads evidence already in the registry. |
| 5. E3 compare is pure | `compare_facts.py` is not touched; the pair and the delta are unchanged. |
| 7. No number from a single source | Strengthened: the new path accepts only a correction-table row whose arithmetic adds up, from a `confirming_sources` filing. |
| 8. Deterministic decision | `value_confirms` is pure code inside `decide`'s existing step. The rule "only with correction language" is widened to "correction language, or a footing correction-table row under a before/after header"; approved by the user (Decisions) and reworded in `AGENTS.md` and the review checklist in Phase 1.5. The Item 4.02 blocking rule is unchanged. |
| 9. Model only explains | The quote is checked by code. The model cannot set the label, a status or a number; a missing or false quote only lowers the label. |
| 10. `as_of` inclusive | Both paths skip evidence filed after `as_of`, as today. |
| 11. Status set | Unchanged. `quoted` is a cause label, not a status. |

## Eval Predictions

All on seen cases (regression only, never quoted as accuracy). "A" is `src.investigate --no-llm`; "C" is the agent.

| Case | Today | Expected after | Why |
|---|---|---|---|
| E13 | A and C: `insufficient_evidence` | A and C: `confirmed_correction`, delta 5,675,971 | Block 41, already in baseline evidence, foots. |
| E45 | A and C: `insufficient_evidence` | A and C: `confirmed_correction`, delta -1,392,298 | Block 554, already in baseline evidence, foots. |
| E16 | A: `insufficient_evidence`; C (live): `confirmed_correction` | unchanged for both | Its table is outside baseline evidence; the agent already confirms it by the word rule. |
| E10 | `insufficient_evidence` | must not move | No block holds both values. |
| Rounding refusals (3) | `insufficient_evidence` | must not move | Exact match only. |
| C08, E15, E26, E42 (tagging flag) | `insufficient_evidence` | must not move | The flag returns before the confirmation step. |
| Item 4.02, single-version, rename refusals; N01_TRAP | as today | must not move | The comparison is not `candidate_discrepancy`. |
| Every case confirmed today | `confirmed_correction` | status and delta must not move | The word rule is unchanged. `confirming_evidence_ids` may gain ids; each gained id is listed in Phase 1.3. |
| Every `no_correction_found` and `not_comparable` case | as today | must not move | The confirmation step is not reached. |

Any other moved status or any changed delta in the replay stops the work and is reported before going on.

## Phases

### Phase 1: Value rule
- [x] 1.1 `value_confirms` and its branch in `confirming_evidence` — tests in `tests/test_decide_retrieval.py` on
  built evidence: a footing row confirms (unscaled; "in thousands"; values printed in parentheses). Negative cases,
  one test each: two values with no third number; a third number that does not foot; values in two different rows;
  fewer than 4 significant digits; a text block; no period date; no correction-table header at all (a "Parent |
  Subsidiaries | Consolidated" table); an "after" word with no "before" word (a "Parent | Eliminations and
  adjustments | Consolidated" table, and a "GAAP | Adjustments | Adjusted" non-GAAP reconciliation); an accession
  outside `confirming_sources`; filed after `as_of`; a rounded "previously reported" value; the tagging flag and the
  business-combination guard still return first; a word-rule confirmation is unchanged. Positive edge: a row whose
  difference equals the revised value confirms (tested with 2,468 -> 1,234: "2,000 -> 1,000" has one significant
  digit and is refused by the 4-digit bound). Added: a block that states both "in thousands" and "in millions"
  does not confirm (ambiguous scale).
- [x] 1.2 Fixture-backed tests in a new `tests/test_value_rule_replay.py` (marked with
  `tests.test_offline_replay.needs_fixtures`, sockets blocked, `results_dir=tmp_path`):
  `investigate.run(case_id, "offline", llm=False, cases_file=...)` with `spikes/001-sec-edgar/eval2/cases_eval2.json`
  for E13 and E10 and `spikes/001-sec-edgar/eval3/cases_eval3.json` for E45. E13 and E45 give
  `confirmed_correction` with the delta read from the passage row (5,675,971 and -1,392,298); E10 stays
  `insufficient_evidence`. Expected values come from the filing text recorded in Decisions, never from golden files.
  `tests/test_offline_replay.py` covers only `cases.json` and is not the place. Skipped without `fixtures/raw/`;
  report skips.
- [x] 1.3 Offline replay of the four seen case files (`cases.json`, `cases_eval.json`, `cases_eval2.json`,
  `cases_eval3.json`) before and after, `--mode offline --no-llm`, `--out` and `--results-dir` in a scratch
  directory. "Before" runs from a `git worktree` at tag `baseline-a-v1.2` (with `fixtures/raw/` reachable, e.g. a
  symlink in the worktree, never committed); "after" runs from the branch. Record in this spec: every moved status,
  every changed delta, every gained confirming id with its row text. Expected: two moved statuses (E13, E45), no
  changed delta. Each accepted row is read against its passage, never against golden files.
- [x] 1.4 Agent replay with the fake model on the same files: `uv run python -m src.agent.run --all
  --cases-file <file> --mode offline --model fake --no-checkpoint --out <scratch> --results-dir <scratch>`.
  Statuses follow 1.3; no other field moves.
- [x] 1.5 Rule wording, asked for first: `AGENTS.md` Always 7 and 8 and
  `.ai/skills/review-gate/references/review-checklist.md` section 4 ("`confirmed_correction` requires correction
  language ...") reworded to "correction language, or a footing correction-table row under a before/after header";
  the `confirming_evidence` docstring. Done in this phase so the review-gate after Phase 1 checks the code against
  the new rule, not the old one.

### Phase 2: Quote check
- [x] 2.1 `ReportClaim.quote`, prompt `agent-v3`, `gate_claims` support field, cause label, `GRAPH_VERSION` — tests
  in `tests/test_agent_graph.py` with the fake model: a verbatim quote gives `quoted`; a quote with different
  whitespace gives `quoted`; a quote with typographic apostrophes or dashes against a passage with plain ones gives
  `quoted`; an invented quote, a quote shorter than 20 characters, a quote taken from a passage the claim does not
  cite, a table-row quote without the ` | ` separators, and no quote each give `cited_unverified` (negative cases);
  a quote over 300 characters is dropped, its claim is `cited_unverified` and the other claims of the report are
  kept (the report is not rejected by schema); one unquoted claim among quoted ones makes the cause label
  `cited_unverified`; no kept claim gives `unknown`; an invalid citation still removes the claim.
  `tests/test_agent_prompts.py`: the prompt states the quote rule and the 300-character limit.
- [x] 2.2 Old checkpoints (`run_agent` does not compare `GRAPH_VERSION` on resume, and this spec does not add such a
  check). Tests in `tests/test_agent_recovery.py` (PostgreSQL): an unfinished run whose stored draft has claims
  without `quote` resumes and labels them `cited_unverified`, never `quoted`; a finished run returns its stored
  report unchanged, still with `graph: spec-002-v1` and its old label.
- [x] 2.3 Rule wording, asked for first: `AGENTS.md` Always 9 (cause labels), review-checklist section 5a ("a kept
  cause is `cited_unverified`, never `supported`" -> "`quoted` only when code found the quote in a cited passage;
  never `supported`"), the module docstring of `src/agent/graph.py`.

### Phase 3: Live check on seen cases (asked for first; may be skipped)
- [x] 3.1 One live batch: E13, E45, E16 and one case confirmed today (E11); ceiling $0.80 and 60 new SEC requests.
  Purpose: see the quotes a real model returns and that prompt `agent-v3` does not break the plan loop. Read every
  quote against its passage. Recorded as seen cases, not accuracy.

### Phase 4: Documentation (asked for first)
- [x] 4.1 `AGENTS.md`: the baseline tag `baseline-a-v1.3` (rule wording was done in 1.5 and 2.3).
- [x] 4.2 `PRODUCT.md` status notes (product-owner approval): §4 value rule built and quote check with the label
  `quoted`; §4 "evaluate the semantic check on labeled examples" still open (the quote check is not semantic; a
  verifier is decided after SPEC-004); §4 and §6 no embeddings or pgvector until a fresh eval shows a keyword miss;
  §5 cause labels; §9 row for SPEC-008; §10.
- [ ] 4.3 After the merge: tag `main` as `baseline-a-v1.3` (asked for first).

## Implementation Status

| Phase | State | Notes |
|---|---|---|
| 1 | done (1.5 approved by the user) | 547 passed, 0 skipped (`fixtures/raw/` present); ruff, format, mypy clean |
| 2 | done (2.3 approved by the user) | 565 passed, 0 skipped; ruff, format, mypy clean. Added: a kept claim that is not `quoted` carries `quote_check` (`missing`, `too_short`, `too_long`, `not_found`), the reason without the dropped quote text, to read the Phase 3 quotes. Agent replay with the fake model on the 69 seen cases: only `versions` differs (the CLI fake model returns no claims, so every label stays `unknown`). |
| 3 | done (approved by the user) | Live batch on seen cases: $0.086 of the $0.80 ceiling, 3 new SEC requests of 60; details below |
| 4 | 4.1-4.2 done (approved); 4.3 tag after the merge (asked for first) | `PRODUCT.md` v1.5 status notes; `AGENTS.md` tag line |
| Review | done (fixes approved by the user) | `/code-review` of the branch; 571 passed, 0 skipped; ruff, format, mypy clean; details below |

### Code-review fixes (2026-12-10)

`/code-review` found three ways the value rule could accept a row that is not this period's correction, and four
smaller issues. Fixed, each with a test that fails on the old rule:
- the row must read before | adjustment | after as three consecutive numbers (a label date such as "September
  28, 2024" or another period's adjustment column could supply the difference; a reversed row matched too);
- the header words match on word boundaries, after the `LEGAL_RESTATE` and `BOILERPLATE` filters; "adjusted" and
  "correctly" no longer count, and a non-GAAP or EBITDA block never confirms;
- quote normalisation also maps non-breaking hyphens, the minus sign and the ellipsis character, and removes the
  space inside brackets; a rejected quote is kept as `rejected_quote`;
- the plan task tells the model that a footing before / adjustment / after row also counts (prompt `agent-v4`).
The scale reading is left as a known limitation (Approach 1): it can only cause a miss.

Offline replay of the 69 seen cases, `b3fdf2a` worktree vs the fixed rule: every output identical except the
`started` timestamp. E13 and E45 stay `confirmed_correction` with the same ids; E05 and E35 keep their gained ids.
The Phase 3 live batch ran with `agent-v3`; it was not re-run.

### Phase 1.3 replay diff (offline, `--no-llm`, 69 seen cases; `baseline-a-v1.2` worktree vs this branch)

Seen cases, regression only. Every comparison (id, status, delta) is identical in all 69 cases; the only other
report field that differs is the `started` timestamp.

| Case | Status before -> after | Delta | Gained confirming id | Accepted row (read against the passage) |
|---|---|---|---|---|
| E13 | `insufficient_evidence` -> `confirmed_correction` | 5,675,971 (unchanged) | `ev-6e330c7071`, 10-Q table block 41 | "Net loss (a)(b) ( 38,001,987 ( 5,675,971 ( 32,326,016" and the cash-flow "Net Loss" row, under "Previously Report Restatement Adjustments Restated" |
| E45 | `insufficient_evidence` -> `confirmed_correction` | -1,392,298 (unchanged) | `ev-d8ae7d7681`, 10-K/A table block 554 | "Net income and comprehensive income 3,154,207 ( 1,392,298 1,761,909" under "As Previously Stated Restatement Adjustments As Restated" |
| E05 | `confirmed_correction` (unchanged) | -513,572 (unchanged) | `ev-24efa4c868`, 10-Q/A table block 85 | "Net loss after tax ( 313,627 ( 513,572 ( 827,199" under "As previously stated Adjustments (1) ... As Restated" |
| E35 | `confirmed_correction` (unchanged) | 11,188 (unchanged) | `ev-d8180d9e98`, 10-Q/A table block 36 | "Net loss ( 1,721,293 11,188 ( 1,710,105" under "As reported Adjustments As restated" |

Each accepted row is the requested net income (loss) line, in the revising filing (the accession of the revised
fact), with the period end date in the block. E10, E16, the rounding, tagging-flag, Item 4.02, single-version and
rename refusals, N01_TRAP and every `no_correction_found` / `not_comparable` case did not move. No confirming id was
lost.

### Phase 1.4 agent replay (fake model, `--no-checkpoint`, same 69 cases)

Statuses follow 1.3: E13 and E45 move to `confirmed_correction`; E05 and E35 gain the same ids; no other case
differs. For E13 and E45 the baseline status change also changes the route ("baseline refused" -> "find the
cause"), so `goal`, `routing_reason`, `limitations` and the fake model's token count differ there as a direct
consequence; no other field moves.

### Phase 3 live batch (2026-12-10; seen cases, not accuracy)

Prompt `agent-v3`, graph `spec-003-v1`; `--out` and `--results-dir` in a scratch directory. Cost $0.0857 in total
(E13 $0.022, E16 $0.017, E11 $0.025, E45 $0.021); 3 new SEC requests (E16).

| Case | Baseline -> status | Stop | Label | Claims kept (quoted) | Notes |
|---|---|---|---|---|---|
| E13 | `confirmed_correction` -> same | model stopped | `quoted` | 4 (4) | Baseline now confirms by the value rule, as predicted in 1.3. One quote is the footing row itself. |
| E45 | `confirmed_correction` -> same | model stopped | `cited_unverified` | 4 (3) | Baseline confirms by the value rule. One quote over 300 characters was dropped (`too_long`); the report was kept. |
| E16 | `insufficient_evidence` -> `confirmed_correction` | evidence sufficient | `quoted` | 3 (3) | The agent confirms by the word rule, as in SPEC-002 batch 1. |
| E11 | `confirmed_correction` -> same | model stopped | `quoted` | 4 (4) | One more claim was removed: it cited `ev-d4f67a2b3`, a mistyped id of a registered block (citation gate). |

Every quote was read against its passage: all 14 quoted claims quote words that are in the cited passage. Two
observations:
- **A `quoted` claim can describe another correction.** E16 claim 3 quotes the 10-K filed 2026-04-15 on a warrant
  remeasurement error and an FPA correction; the E16 difference (about $2.8 million) is the omitted bonus-share
  expense quoted by claims 1 and 2. The quote is verbatim, so the label is `quoted`, but the claim is not the cause
  of this line. This is the Risks row "a model quotes real words that do not support its claim", seen live; it stays
  for SPEC-004 to measure (Notes for SPEC-004) and is why the label is not `supported`.
- **A filing can disagree with itself.** E13's narrative quote gives the original net loss as $38,002,012, its
  restatement table as 38,001,987 (the compared XBRL value). The value rule reads the table only; the delta is
  unchanged.

The plan loop worked with `agent-v3` in all four runs (no schema rejection, no budget stop).

## Notes for SPEC-004

- Score confirmations that only the value rule accepts separately (re-run the pure `value_confirms` on the stored
  evidence), and decide there whether strategy A is also run at `baseline-a-v1.2`.
- Measure search misses: cases where the confirming passage was in a visible filing and the agent did not register
  it. This is the trigger for a vector-search spec.
- When causes are scored by hand, record how often a `quoted` claim's quote does not support the claim. This is
  the trigger for a verifier model call.

## Risks

| Scenario | Severity | Wrong-answer type | Mitigation | Residual risk |
|---|---|---|---|---|
| A row of a confirming source holds both values and their difference but is not a correction of this line (for example a reclassification between two lines, or another entity scope) | High | false confirmation | Three exact numbers, 4 significant digits, period date, before/after header words, confirming sources only; every seen acceptance read by a person (1.3); SPEC-004 scores these separately | Low but not zero; a fresh false confirmation triggers the ADR-001 review threshold |
| The compared pair itself is wrong (wrong line or entity) and the table repeats both numbers | High | false confirmation with a wrong delta | Pair selection and its guards are unchanged; the before/after header rejects consolidating schedules and non-GAAP reconciliations; the tagging flag and business-combination guard return first | A wrong pair inside a real restatement table would confirm |
| The period date in the block belongs to another column of a multi-period table | Medium | false confirmation for the wrong period | The compared facts are already period-matched by E3; both exact values must be in the row | Low |
| A model quotes real words that do not support its claim | Medium | misleading cause | Label is `quoted`, not `supported`; the quote is printed next to the claim; measured in SPEC-004 | Readers may read `quoted` as proof |
| Strategy A is no longer the SPEC-001 freeze | Low | none (comparison clarity) | New tag `baseline-a-v1.3`; the replay diff is recorded; SPEC-004 may run both tags | — |

## Done Criteria

- `uv run pytest -q` green with `fixtures/raw/` present (state the skip count), `ruff check .`,
  `ruff format --check .` and `mypy` clean.
- Offline replay of the four seen case files: statuses and deltas identical to `baseline-a-v1.2` except E13 and E45;
  the replay diff is recorded in this spec.
- No new dependency, no new SEC request, no new model call.
- Phase 3 run or explicitly skipped by the product owner; the rule wording (1.5, 2.3) and Phase 4 edits approved.

## Changelog

### 2026-12-10
- Status: Done; moved to `.ai/specs/implemented/` (approved). Step 4.3, the `baseline-a-v1.3` tag on `main`,
  follows the merge of PR #16 (asked for first)
- Simplification pass: one `_screened` filter shared by both confirmation rules, simpler `_table_scale`, unused
  `SCALE_WORDS` removed, `rejected_quote` always set; tests tidied; replay identical on the 69 seen cases
- Code-review fixes: value rule reads before | adjustment | after consecutively, header words on word boundaries
  after the word rule's filters, no non-GAAP or EBITDA blocks; quote normalisation widened, `rejected_quote` kept;
  plan task names the value rule (prompt `agent-v4`); replay identical on the 69 seen cases (approved)
- Phase 4.1-4.2: `PRODUCT.md` v1.5 status notes and `AGENTS.md` tag line (approved)
- Phase 3.1: live batch on E13, E45, E16, E11 ($0.086, 3 SEC requests); quotes read; results recorded
- Phase 2.3: rule wording in `AGENTS.md` Always 9, review-checklist section 5a, `graph.py` docstring (approved)
- Phase 2.1-2.2 implemented: `quote` on `ReportClaim`, prompt `agent-v3`, `gate_claims` `support` and
  `quote_check`, `cause_label`, `GRAPH_VERSION` `spec-003-v1`; old-checkpoint tests
- Phase 1.5: rule wording in `AGENTS.md` Always 8 and review-checklist section 4 (approved)
- Phase 1.1-1.4 implemented: `value_confirms` in `confirming_evidence`; unit and fixture-backed tests; replay diff
  recorded (E13, E45 move; E05, E35 gain ids; no delta changed); Status: In progress
- Readiness audit (`pre-implement-spec`) fixes applied: before/after header words instead of one word; rule wording
  moved into Phases 1.5 and 2.3; Phase 2.2 states the real resume behaviour; Phase 1.2 in a new test file with
  `cases_file`; Phase 1.3 "before" from a worktree at `baseline-a-v1.2`; quote limit checked in code, not by schema;
  quote normalisation; PRODUCT.md §4 labeled-examples item kept open; "three positions" wording; tag line
- Skeleton with Open Questions
- Q1 resolved: scope is the three moved items only
- Status: Ready; design, predictions, phases and risks written
- Q6 resolved: no embeddings or pgvector; Open Questions closed
- Offline check of E10, E13, E16, E45 recorded; prediction corrected (E13 and E45 move, E10 does not)
- Q4 resolved: verbatim quote checked by code, label `quoted`; no verifier call; Q5 dropped with it
- Q3 resolved: three footing numbers in one table row plus a correction-column word; exact match, no tolerance
- Q2 resolved: one shared value rule in `confirming_evidence`; new tag `baseline-a-v1.3`
