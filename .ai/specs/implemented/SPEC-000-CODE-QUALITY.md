# SPEC-000: Code Quality — Formatting, Lint/Type Baseline and Audit Fixes

Status: Done
Date: 2026-12-10

Product spec: `.ai/specs/PRODUCT.md` §3.1 (frozen pipeline kept in place in `src/`), §9

## TLDR

Bring the frozen pipeline up to standard Python practice without changing a single answer: apply `ruff format`,
remove the lint and type baseline that PR #6 recorded in `pyproject.toml`, and fix the remaining findings of the
2026-12-10 code audit (as-of `assert`, broad `except`, unvalidated date strings, module-level state, non-atomic cache
writes, float LLM cost, dead code). Proof: the offline replay of all 69 seen cases is identical before and after. The
result is tagged `baseline-a-v1.1`. Expected effect on eval outcomes: none.

## Decisions

- **Number SPEC-000** — cross-cutting code-quality groundwork, not an MVP item, so it takes no number reserved in
  `PRODUCT.md` §9; it fits the existing naming rule — user (2026-12-10). `PRODUCT.md` is not edited.
- **Scope: everything** — the whole lint/type baseline, mechanical or not, plus the audit findings that the tools do
  not report — user (2026-12-10). Every change is bound by the identical-replay rule below; anything that cannot meet
  it is dropped from this spec, not relaxed.
- **New tag `baseline-a-v1.1`** on the merged result; SPEC-002 and SPEC-004 refer to it — user (2026-12-10). The
  published tag `baseline-a-v1` is not moved (moving a pushed tag rewrites what others already fetched); it stays the
  historical freeze point.
- **Data-layer files may be touched** for this spec only, with no behaviour change — user (2026-12-10).
- **Tools and rule set are fixed** by PR #6: ruff `E, W, F, I, B, UP`, line length 120, mypy with the pydantic plugin
  — `pyproject.toml`.
- **`spikes/` is not formatted, linted or edited** (frozen records, excluded in `[tool.ruff]`) — `AGENTS.md` → Ask
  First. Old `freeze.json` hashes stay historical; a fresh eval freezes its own hashes — `.ai/skills/fresh-eval`.
- **Proof of no behaviour change:** offline replay of `cases.json` (7) and the eval, eval2, eval3 case files (12, 25,
  25) with `--no-llm` gives, per case, the same status, comparison id, original and revised value and accession,
  delta, pair label, confirming evidence ids and evidence ids. This is the acceptance rule `PRODUCT.md` §3.1 uses for a
  pure move. It is a regression check on seen cases, not an accuracy claim — `.ai/lessons.md`.
- **One PR per phase**, formatting first, so that later diffs stay readable; the formatting commit goes into
  `.git-blame-ignore-revs`.
- **Out of scope**, owned by SPEC-005 (`PRODUCT.md` §3.1, §9): renaming the `src` package / `[build-system]`
  (restructuring into `backend/`), the cross-process rate limiter and budget lock, and replacing the
  rewrite-whole-file manifest with an append-only store. This spec only makes each single-process file write atomic.
- **No decision-rule change.** `investigate.decide`, the status set, the 4.02 rule and the two-sources rule are only
  reformatted and annotated.
- **Depends on PR #6** (`chore/lint-typecheck-config`); Phase 0 starts after it is merged.

## Problem

The pipeline works (eval3: 0 wrong answers) but was written as a spike:

- No formatting; 22 of 46 files differ from `ruff format`; lines up to ~200 characters.
- Baseline in `pyproject.toml`: 17 ruff findings in 7 files (including B023, a loop lambda in
  `investigate.html_fallback`) and 31 mypy errors in 6 modules (unchecked `None` in `xbrl_instance.parse_instance`, an
  undeclared `SecClient.run_case`, unannotated containers).
- The as-of guard in `retrieve_evidence.retrieve` is an `assert`: it disappears under `python -O`.
- `except Exception` in `xbrl_instance.parse_instance` and `except (ValidationError, ValueError, Exception)` in
  `llm.OpenAILLM.explain` hide programming errors; the latter then spends a second paid call.
- Dates (`Period.start/end`, `Source.filed`, `Evidence.filed`, `as_of`) are free strings compared lexicographically; a
  non-ISO string such as `2025-4-7` would compare wrongly with no error.
- Module-level state: `load_dotenv` and `TOTAL_BUDGET` at import (`sec_client.py`), `XBRL_SUFFIXES` from the
  environment at import and an `import os` mid-file (`fetch_filings.py`), `global CASES_FILE, OUT` rewritten in
  `investigate.main`. Fixed paths make every test run append to the tracked `results/fetch_log.jsonl`, which is why
  `.ai/lessons.md` tells agents to restore it by hand.
- `fixtures/raw/index.json` and `results/fetch_manifest.json` are rewritten in place; an interrupted write corrupts
  them.
- LLM cost is computed and summed as `float` (`llm.py`), against the "never float for money" rule.
- Dead code and stale text: the no-op `for extra in ...: pass` loop and the non-existent `older=True` in
  `fetch_filings.submissions`; the `statement_row` signature in the `html_tables` module docstring; unused imports.
- Text I/O without `encoding="utf-8"` (20 calls); `= []` defaults next to `Field(default_factory=list)` in
  `models.py`; `evaluate.main` is one 80-line function (complexity 18) with no tests.

## Approach

No pipeline stage changes behaviour. Each phase is a behaviour-neutral refactor checked by the replay diff.

1. **Replay check, no new code.** Each per-case output is normalized with
   `jq -S 'del(.report.started, .sec_budget, .sec_requests_this_run)'` (drops the run-dependent fields, sorts keys)
   and two runs are compared with `diff -r`. This covers a superset of the fields listed under Decisions (also facts,
   evidence, limitations and the trace). A case that produced no output (an offline miss writes no file) is caught by
   comparing the number of output files with the number of cases in each case file. The reference is taken once at
   the PR #6 merge commit and kept outside the repo (scratch directory); after each phase the replay is re-run and
   `diff -r` must print nothing.
2. **Formatting** with `ruff format`, enforced in CI by `ruff format --check .`.
3. **Baseline burn-down**, file by file; each fix removes its own entry from `per-file-ignores` or
   `[[tool.mypy.overrides]]`. Non-mechanical items:
   - `SecClient` gets a declared field `run_case: str | None = None`; `fetch_filings._rc` reads it without `getattr`.
   - `xbrl_instance.parse_instance`: a context without `period`, `startDate`/`endDate`, `id` or a dimension name raises
     `ValueError` naming the context. Today the same input raises `AttributeError`, so a malformed instance still
     fails the case and never yields a fact.
   - The `mk` lambda in `investigate.html_fallback` becomes a local function that takes the filing, locator, sha,
     scope and entity as arguments (B023).
   - `TypedDict`s `Case` and `CasePeriod` in `models.py` (annotations only) for the public case input. Filing rows
     stay `FilingRow = dict[str, Any]`: stages spread extra keys into them (`why`, `excluded_reason`), which a
     `TypedDict` rejects. Then mypy `disallow_untyped_defs = true` for `src/`.
4. **Audit fixes** (tools do not report these):
   - as-of guard: `assert` → `raise LeakageError` (new `RuntimeError` subclass) in `retrieve_evidence.retrieve`.
   - `xbrl_instance`: `except Exception` → `except InvalidOperation` (the only error `Decimal(str)` raises for bad
     text).
   - `llm.OpenAILLM.explain`: catch `openai.APIError`, `pydantic.ValidationError` and `ValueError` only; anything else
     propagates and `investigate.main` records the case as an error, as for any other crash.
   - Dates: `IsoDate = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]` for `Period.start/end`,
     `Source.filed`, `Evidence.filed`; `load_case` validates `as_of` and the period dates the same way. Values stay
     `str`, so lexicographic comparison and JSON output are unchanged, but a malformed date is now refused.
   - Explicit state: `SecClient(raw_dir=..., results_dir=...)` with today's paths as defaults; `load_dotenv` and the
     budget read move into `__post_init__`; `fetch_filings` takes the manifest path from the client and computes the
     XBRL suffixes at call time; `investigate.run` takes `cases_file` and `out` parameters instead of globals. Tests
     point `results_dir` at `tmp_path`, so a test run no longer touches `results/fetch_log.jsonl`; the matching
     `.ai/lessons.md` entry is narrowed to live and CLI runs.
   - Atomic writes: a helper writes to a temporary file in the same directory and `os.replace`s it; used for
     `index.json`, `fetch_manifest.json` and the per-case result files.
   - LLM cost as `Decimal` (`_price`, worst-case guard, per-call cost, `spent_so_far`); costs are written to
     `results/llm_runs.jsonl` as strings, and `spent_so_far` reads old float entries via `Decimal(str(x))`.
   - Dead code and docs: remove the no-op loop and the `older=True` remark, fix the `html_tables` docstring, unused
     imports, `encoding="utf-8"` on every text read and write, `Field(default_factory=list)` in `models.py`.
   - `evaluate.main` split into `load_runs`, pure `score_case(output, golden_entry)` and `write_artifacts`; new
     `tests/test_evaluate.py` tests `score_case` on synthetic dicts (it never reads `golden/`).

**Rejected alternatives:**
- `datetime.date` in the models — every comparison with the `str` dates in SEC metadata rows would have to change, for
  the same safety the pattern check gives. More code, more replay risk.
- Moving `baseline-a-v1` — see Decisions.
- Doing the SPEC-005 hardening here (cross-process lock, append-only manifest) — not needed for one local process;
  `PRODUCT.md` §3.1 already places it in SPEC-005.

## Invariants Touched

| Invariant (AGENTS.md → Always) | How it stays intact |
|---|---|
| 3. Money is `Decimal` | No money path changes; LLM cost moves from `float` to `Decimal`. |
| 4. SEC HTTP only via `SecClient` | Only constructor parameters and file writes change; no new HTTP, rate cap stays `min(..., 2.0)`. |
| 5. E3 compare pure | `compare_facts.py` is only formatted and annotated; no I/O added. |
| 6. `dimensions=None` ≠ `{}` | Untouched; replay checks comparison ids and statuses. |
| 7. Two sources | `select_pairs` and `html_fallback` logic unchanged; the B023 refactor passes the same values explicitly. |
| 8. Deterministic decision | `decide` only formatted and annotated; no rule change. |
| 9. LLM explains only | Narrower `except` only; status override and citation validation unchanged. |
| 10. `filter_as_of` inclusive | Same `<=` comparisons; the as-of guard becomes an exception that `-O` cannot strip; malformed dates are refused. |
| 14. Validation Commands | `ruff format --check .` added to the commands and to CI. |

SEC cost: none. Every phase uses offline replay only; no live run, no `--llm` run.

## Eval Predictions

| Case | Today | Expected after | Why |
|---|---|---|---|
| All 69 seen cases (`cases.json`, eval, eval2, eval3) | as at the PR #6 merge commit | identical summary (must not move) | Behaviour-neutral refactor; any diff fails the phase. |
| E26 (NCI tag conflict, eval2) | safe miss via quality flag | unchanged | `nci_flags` only formatted. |
| N01_TRAP | `not_comparable` | unchanged | Period mismatch check only formatted. |
| P01_FILED (as_of before correction filing) | as today | unchanged | As-of comparisons unchanged; guard only stronger. |

## Phases

### Phase 0: Reference snapshot
- [x] 0.1 Check that the normalization is sufficient: two replays of unchanged code differ in all 69 raw files and
  are identical after normalization.
- [x] 0.2 At the PR #6 merge commit, replay the four case files offline into a scratch directory and store the
  normalized reference there; restore `results/fetch_log.jsonl` and `results/fetch_manifest.json` afterwards.

### Phase 1: Formatting (own PR)
- [x] 1.1 `uv run ruff format src tests scripts`; add `ruff format --check .` to CI, `AGENTS.md` Validation Commands and the
  `check-and-commit` skill.
- [x] 1.2 Second commit: `.git-blame-ignore-revs` with the formatting commit hash.
- [x] 1.3 Replay diff empty; full suite green.

### Phase 2: Lint and type baseline (own PR)
- [x] 2.1 Mechanical ruff fixes (imports, `datetime.UTC`, `collections.abc`, PEP 695 generic, `l` → `line`, mid-file
  import) — tests: existing suite.
- [x] 2.2 B023: `html_fallback` local function with explicit arguments — tests: existing `tests/test_nci_guards.py` and
  `tests/test_merger_guard.py` fallback cases.
- [x] 2.3 `SecClient.run_case` field — tests: new test that the manifest row carries `run_case`, and falls back to
  `case_id` when it is `None`.
- [x] 2.4 `xbrl_instance` `None` guards — tests: new negative test, a context without `period` raises `ValueError`.
- [x] 2.5 `Case`/`FilingRow` `TypedDict`s and annotations; remove every `[[tool.mypy.overrides]]` entry; set
  `disallow_untyped_defs = true` — `uv run mypy` clean with no overrides.
- [x] 2.6 `per-file-ignores` removed from `pyproject.toml`; replay diff empty; full suite green.

### Phase 3: Audit fixes (own PR)
- [x] 3.1 `LeakageError` — tests: a document filed after `as_of` reaching `retrieve` raises (negative case).
- [x] 3.2 Narrow `except` in `xbrl_instance` and `llm` — tests: non-numeric fact text is skipped; with a fake client, an
  `openai.APIError` is retried once and a `TypeError` propagates without a second call.
- [x] 3.3 `IsoDate` — tests: `2025-04-07` accepted; `2025-4-7` and `2025-04-07T00:00` refused for `Source.filed`,
  `Period.end` and `as_of` in `load_case`.
- [x] 3.4 Explicit paths and no import-time environment reads — tests: a test run leaves `results/` byte-identical
  (`git status` check in the test via file hashes before/after); `--cases-file`/`--out` still work.
- [x] 3.5 Atomic writes — tests: the helper leaves the old file intact when the write raises.
- [x] 3.6 LLM cost `Decimal` — tests: `spent_so_far` sums mixed old float and new string entries exactly.
- [x] 3.7 Dead code, docstrings, encodings, `default_factory`, `evaluate` split — tests: `tests/test_audit_fixes.py` (with the other phase 3 tests)
  (status match, `status_any_of`, exact Decimal delta, forbidden accession; negative: a wrong delta fails).
- [x] 3.8 Narrow the `.ai/lessons.md` fetch-log rule; replay diff empty; full suite green.

### Phase 4: Tag
- [x] 4.1 After the Phase 3 PR is merged: final replay diff against the Phase 0 reference on `main`; record the result in
  the Changelog.
- [x] 4.2 On user approval, create and push the annotated tag `baseline-a-v1.1` on that commit; update the references in
  `SPEC-002-AGENTIC-INVESTIGATION.md` from `baseline-a-v1` to `baseline-a-v1.1`.
- [x] 4.3 Status `Done`, `git mv` to `implemented/`, update links.

## Risks

| Scenario | Severity | Wrong-answer type | Mitigation | Residual risk |
|---|---|---|---|---|
| The B023 refactor binds a different filing or locator into an HTML fact | High | wrong source / wrong delta | Explicit arguments; replay covers every seen case that uses the HTML fallback; existing fallback tests | Fallback paths that no seen case exercises |
| Date validation refuses a real SEC date format | Medium | case becomes `error` instead of an answer | SEC `filingDate` and Company Facts `filed` are `YYYY-MM-DD`; replay of 69 cases; `accepted` (a timestamp) is not validated | An unusual filing in a future live run fails loudly, never silently |
| Narrowed `except` lets an unexpected error crash a case | Low | `error` instead of an answer | Batch loop records `.error.json`; an error is never a negative finding | None for correctness |
| Path refactor makes `SecClient` read or write another cache directory | High | offline misses; on a live run, uncached requests against the budget | Defaults equal today's paths; replay runs fully offline, so any miss raises `OfflineMiss` and fails the phase | None |
| Formatting changes semantics | Low | any | `ruff format` preserves the AST; replay diff | None |
| Mixed float/string cost entries mis-sum the LLM budget | Low | budget guard too loose | Test with mixed entries; values converted via `Decimal(str(x))` | None |

## Done Criteria

- `uv run pytest -q` green (skips reported; `fixtures/raw/` present for the replay tests).
- `uv run ruff check .`, `uv run ruff format --check .` and `uv run mypy` clean, with no `per-file-ignores` and no
  `[[tool.mypy.overrides]]` in `pyproject.toml`.
- Offline replay of all 69 seen cases identical to the Phase 0 reference.
- A test run leaves `results/` unchanged.
- Tag `baseline-a-v1.1` pushed (on approval) and SPEC-002 refers to it.

## Implementation Status

| Phase | Status | Date | Result |
|---|---|---|---|
| 0. Reference snapshot | Done | 2026-12-10 | No code added: the planned snapshot script was dropped for a `jq` normalization (user decision). Reference replay at `2d45087` (`src/` identical): 69 of 69 cases produced output, 0 errors, 0 offline misses; two runs identical after normalization (raw files differ in all 69). Statuses (seen): 25 `confirmed_correction`, 25 `insufficient_evidence`, 13 `no_correction_found`, 6 `not_comparable`. sha256 prefix of the normalized tree: `be5045fe0742`. |
| 1. Formatting | Done | 2026-12-10 | `ruff format` on 22 files (1210+/334-); `ruff format --check .` in CI, `AGENTS.md` and `check-and-commit`. 411 passed, 0 skipped; ruff and mypy clean; offline replay of 69 seen cases identical to the reference (`diff -r` empty). |
| 2. Lint and type baseline | Done | 2026-12-10 | `per-file-ignores` and all mypy overrides removed; `disallow_untyped_defs` on. 414 passed (3 new: `run_case` and its fallback, malformed XBRL context), 0 skipped. Offline replay of 69 seen cases identical to the reference with the default EdgarTools backend, and identical old vs new with `XBRL_BACKEND=own` (that run differs from the default in 45 outputs, so the lxml parser was exercised). Deviations below. |
| 3. Audit fixes | Done | 2026-12-10 | 436 passed (21 in `tests/test_audit_fixes.py`, 1 in `tests/test_offline_replay.py`; 18 failed before the fixes, 3 pin existing behaviour), 0 skipped; the full test run leaves `results/` byte-identical. Offline replay of 69 seen cases identical to the reference on the default backend and old vs new with `XBRL_BACKEND=own`; a CLI replay of `cases.json` writes a manifest identical to the committed one; `src.evaluate` outputs and stdout identical before and after the split (run on a copy of `results/`). Deviations below. |
| 4. Tag | Done | 2026-12-10 | Final replay from `main` at `973e981` (PR #10 merge): 436 passed, 0 skipped; ruff, format and mypy clean; the 69 seen cases identical to the phase 0 reference on the default backend and with `XBRL_BACKEND=own`. Annotated tag `baseline-a-v1.1` on `973e981`, pushed. SPEC-002 references moved to `baseline-a-v1.1`; that draft is not tracked yet, so the change is local until it is committed. |

## Changelog

### 2026-12-10
- Skeleton with Open Questions; answered by the user: number SPEC-000 (first proposed as
  SPEC-001.5, changed to fit the naming rule), scope "everything", new tag
  `baseline-a-v1.1`. Full specification; status Ready.
- Phase 0 done: reference replay of the 69 seen cases; replay check by `jq` normalization and `diff -r` instead of a
  snapshot script (user decision: less code); status In progress.
- Phase 1 done: `ruff format` applied, format check added to CI; replay identical.
- Phase 2 done: baseline removed, `disallow_untyped_defs` on; replay identical on both XBRL backends. Deviations from
  the plan: `FilingRow` is a `dict` alias, not a `TypedDict`; the no-op `submissions` loop (planned for 3.7) went with
  its B007 finding; `RawFact.end` is `str | None` (the EdgarTools adapter already passed `None` for a missing end); a
  duration period without a start raises `ValueError` in `_days` and `find_original` (was a `TypeError`); the fake
  client in `tests/test_merger_guard.py` gained the declared `run_case` attribute.
- Phase 3 done: as-of `LeakageError`, narrowed `except`, `IsoDate`, explicit paths (`SecClient(raw_dir, results_dir)`,
  `investigate.run(..., cases_file, out, results_dir)`, `load_case(case_id, cases_file)`), atomic writes, `Decimal` LLM
  cost, `evaluate.golden_entry`/`score_case`; replay, manifest and evaluate output identical. Deviations: tests live in
  `tests/test_audit_fixes.py` instead of a separate `tests/test_evaluate.py`; `write_atomic` also covers raw cache
  files and `.error.json` files; the CLI has no `--results-dir`, so a CLI replay still writes to `results/` (the
  narrowed `.ai/lessons.md` rule covers it); the no-op loop was already removed in phase 2.
- Phase 4 done: final replay identical on both backends; tag `baseline-a-v1.1` on `973e981`; status Done, moved to
  `implemented/`. PRs: #6 (tools and baseline), #7 (spec), #8 (phases 0-1), #9 (phase 2), #10 (phase 3).
