# SPEC-015: Fresh Unseen Eval5

Status: In progress
Date: 2026-12-20

Product spec: `.ai/specs/PRODUCT.md` §7 (evaluation), §9

## TLDR

Measure the current `main` (merge `ca03fb7`, after SPEC-014) once on new, unseen cases with the frozen fresh-eval
protocol (`.ai/skills/fresh-eval/SKILL.md`), in `benchmarks/eval5/`. Eval4 is now a seen set; eval5 is the next
quotable headline and the test SPEC-014 named for itself: one wrong answer from the relaxed Item 4.02 rule reverts it.
No change to `backend/app/` is planned; the work is selection, blind golden answers, blind runs and scoring.

## Decisions

- Protocol: the fresh-eval skill unchanged — freeze hashes before selecting, rule-based selection, three blind
  annotator agents through `benchmarks/tools/doc_tool.py`, no viewing of output before scoring — `.ai/skills/fresh-eval/SKILL.md`.
- Location `benchmarks/eval5/`, the same layout as eval4 — `benchmarks/README.md`, SPEC-013.
- Code under test: `main` at merge `ca03fb7`, tagged `eval5-freeze`; no change to `backend/app/` or
  `backend/uv.lock` from the freeze until every run is scored — fresh-eval step 1.
- The run order: SPEC-014 merged first (PR #30), eval5 on the branch `eval/eval5` from the updated `main` — user
  (2026-12-20).
- **Runs** — user (2026-12-20, defaults):
  - `a`: strategy A once, live SEC; it fills the document cache every later run reads;
  - `a-pre014`: strategy A on the commit before the SPEC-014 merge (`f8282cb`), offline on the same cache, to isolate
    the rule's effect (as `a-1.2` isolated the value rule in eval4);
  - `c-run1` to `c-run3`: strategy C (the agent) three times, live model.
  - Strategy B is dropped: in eval4 all three B runs equalled A on every case (`benchmarks/eval4/RESULTS.md`).
- **Cases** — user (2026-12-20, defaults):
  - positives: the next items of `benchmarks/eval1/candidate_pool.json` from the eval4 reserve (pool indexes 97–135,
    31 companies not used in any set — `benchmarks/eval4/selection.json` → `reserve`); skip only companies used in an
    earlier set (dev, eval1–eval4) or already selected, log every skip; at most 30; period rule as in eval2–eval4
    (the latest period the Item 4.02 notice names, year-to-date for quarters). The pool is then exhausted: a later
    eval needs a new seeded pool;
  - controls: 8, seed `20261220`, the eval4 procedure and rule unchanged (`benchmarks/eval4/controls.json`: unique
    CIKs of `company_tickers.json` in seeded order; a 10-K for a fiscal year ending in 2024 and a later 10-K filed by
    `as_of`; not used in any set or among the eval5 positives). The rule is not moved one year on: with `as_of`
    2026-06-30 a FY2025 10-K has no later 10-K yet.
- `as_of` `2026-06-30` for every case, as eval3 and eval4; `doc_tool.py` enforces it unchanged — user (2026-12-20,
  default).
- **Budgets** — user (2026-12-20, defaults): `SEC_TOTAL_BUDGET=3000` kept (the counter in `fixtures/raw/index.json`
  is 1,668; eval4 spent 590 for 38 cases: selection 67, golden 117, A 390, agent 15), 60 per case, 2 requests/s.
  Agent limits as on `main` (per-run $0.20, 6 cycles, 20 tool calls, 60,000 tokens, 120 s); `--batch-usd 8` per C
  run (3 at first; the agent refuses a ceiling below 38 × $0.20 = $7.60, user 2026-12-20) and a $5 hand cap for all three runs (eval4: $0.72–$0.76 per C run).
- Model: `gpt-5.4-mini-2026-03-17` (the current `LLM_MODEL`, as eval4), prompt and graph versions as on `main`, all
  recorded in `freeze.json` — user (2026-12-20, default).
- Cause scoring as eval4: every golden case carries `cause`; the kept cause claims of `c-run1` are hand scored into
  `cause_scores.json` — user (2026-12-20, default).
- Human spot-check by the user: every `wrong`, every case where `a` and `a-pre014` differ, every confirmation on a
  former SPAC or renamed CIK, every low-confidence golden — user (2026-12-20, default).
- The scorer needs no change: `regops evaluate --score benchmarks/eval5 --baseline a --candidate c`
  (`backend/app/commands/evaluate.py`). `--pre-rule` keeps its default `a-1.2`, absent here, so the value-rule line
  is left out of `RESULTS.md`; criterion (a) below is read from the two score files after scoring.

## Problem

Every earlier set is seen: eval4 (A 20 of 38, C 21 of 38, 0 wrong) was measured before SPEC-010 and SPEC-014, and
SPEC-014's effect was checked only as a regression replay of seen cases (E30, E60, E67), which says nothing about
accuracy. The product's headline and the decision to keep SPEC-014 need a set nobody has looked at.

## Approach

The fresh-eval steps, with these specifics.

### Criteria, fixed before any run

- **(a) SPEC-014.** After scoring, list every case where `a` and `a-pre014` give different statuses (expected:
  `insufficient_evidence` to `no_correction_found` only). Any such case scored `wrong` in `a` reverts SPEC-014 in a
  new spec. A difference of any other kind is a finding (the two commits differ only in `investigate.decide`).
- **(b) C against A.** The SPEC-004 criterion as the scorer computes it (`failed`: a wrong answer A does not give, in
  any C run; `held`: `c-run1` confirms correctly a case A does not, and at least two C runs do).
- **(c) ADR-001 threshold for A:** more than 40% `insufficient_evidence` or any false confirmation.
- Headline: A and C of eval5 only, never pooled with earlier sets.

### Frozen commands

From `backend/`, with `E=benchmarks/eval5` and `CF=$E/cases_eval5.json` (path arguments resolve from the repository
root; the shell redirect does not, hence `../`). Docker services up for the agent's checkpoints.

```bash
# a: strategy A, live SEC
uv run regops investigate --all --cases-file $CF --mode live \
  --out $E/results/a --results-dir $E/logs/a > ../$E/logs/a.log 2>&1; echo "exit=$?"

# a-pre014: worktree of f8282cb (before the SPEC-014 merge), repository root and cache of this checkout
git worktree add <scratch>/pre014 f8282cb
cd <scratch>/pre014/backend && REGOPS_ROOT=<repo> uv run regops investigate --all --cases-file $CF --mode offline \
  --out $E/results/a-pre014 --results-dir $E/logs/a-pre014 > <repo>/$E/logs/a-pre014.log 2>&1; echo "exit=$?"

# c-runN, N = 1..3: the agent, live model
uv run regops agent --all --cases-file $CF --mode live --model live --batch-usd 8 \
  --out $E/results/c-runN --results-dir $E/logs/c-runN > ../$E/logs/c-runN.log 2>&1; echo "exit=$?"

# score (the only reader of golden.json)
uv run regops evaluate --score $E --baseline a --candidate c
```

Before every run the freeze hashes are re-checked (any mismatch voids the run), from the repository root:

```bash
python3 -c "import hashlib,json,sys; f=json.load(open('benchmarks/eval5/freeze.json'))['files']; \
bad=[p for p,h in f.items() if hashlib.sha256(open(p,'rb').read()).hexdigest()!=h]; print('freeze ok' if not bad else bad); sys.exit(bool(bad))"
```

After each run only the exit code, the file count, the count of `*.error.json` and, for C, the last log line
(`batch cost X USD`) are read; no other log line is opened before scoring. A C run starts only if the spend so far plus twice the most expensive C run so far
stays within $5. An errored case is re-run once with the same command, still blind; what remains is scored `error`.

**Rejected alternatives:**
- Strategy B again — in eval4 it never differed from A; three more runs would cost money and say nothing.
- `as_of` 2026-12-01 — more amended filings to test SPEC-014, but a change to `doc_tool.py` and a break in
  comparability with eval3 and eval4.
- Measuring SPEC-014 by re-scoring eval4 — forbidden (seen set).

## Invariants Touched

| Invariant (AGENTS.md → Always / Never) | How it stays intact |
|---|---|
| No change under test | `backend/app/**/*.py` and `backend/uv.lock` hashed in `freeze.json` before selection, re-checked before every run; a mismatch voids the run. |
| Golden read only by `evaluate.py` | Annotators write `golden_parts/`; only `regops evaluate --score` reads `golden.json`; no output is viewed before scoring. |
| SEC through `SecClient` (4) | The system runs and `doc_tool.py` fetch through `SecClient`; budgets as in Decisions. |
| As-of inclusive (10) | `as_of` 2026-06-30 in every case; `doc_tool.py` enforces it for annotators. |
| No re-scoring of seen sets | eval1–eval4 are not run; `a-pre014` runs on the new eval5 cases only. |
| LLM explains only (9) | Unchanged code; the agent's status still comes from `investigate.decide`. |

## Eval Predictions

No case-level prediction: the cases are unseen, and no expected status of an eval5 case is written anywhere before
scoring. Aggregate expectations, from the seen sets:

| Measure | Expectation | Basis |
|---|---|---|
| Wrong answers, A and every C run | 0 | eval3 and eval4: 0 wrong |
| Cases where `a` and `a-pre014` differ | 0 to 3, all `insufficient_evidence` to `no_correction_found` | 19 of 107 seen cases reached the 4.02 block and 3 flipped |
| C against A | C correct on at least as many cases as A | eval4: C one case more (E65) |
| A `insufficient_evidence` | under the 40% ADR-001 limit | eval4: 15 of 38 |

## Phases

### Phase 1: freeze
- 1.1 Tag `eval5-freeze` on `ca03fb7` (pushing the tag is asked first). `uv run pytest -q` green on it (state skips).
- 1.2 `benchmarks/eval5/freeze.json`: `frozen_at`, note, commit, tag, `pre_rule` (`f8282cb`, before the SPEC-014
  merge), agent (model, prompt and graph versions, limits, `batch_usd` 3), SEC budgets, sha256 of every
  `backend/app/**/*.py` and `backend/uv.lock`. Check: the hashes equal those of the files at `ca03fb7`.
- 1.3 `benchmarks/eval5/EVAL5_FINDINGS.md` started; every later step adds a dated entry.

### Phase 2: selection
- 2.1 Positives from the reserve by the rule in Decisions; `selection.json` (rule, skipped with reasons, selected,
  SEC requests). Selection reads submissions and notices only, through
  `uv run --project backend python benchmarks/tools/doc_tool.py ... --case EVAL5_SEL` (SecClient, `as_of` enforced);
  no system output.
- 2.2 Controls, seed `20261220`; `controls.json` (procedure, rule, source sha256 of `company_tickers.json`, log of
  every pick and rejection). The draw is a one-off script in the session scratchpad (not committed) that fetches
  only through `SecClient(case_id="EVAL5_CTRL")`.
- 2.3 `cases_eval5.json`: public inputs only, eval4 shape, `selection` block per case; `C` ids for controls. Frozen
  before golden and before any run. Check: `uv run pytest tests/test_harness.py -q` green.

### Phase 3: blind golden
- 3.1 `GOLDEN_BRIEF.md` copied from eval4; paths and the doc_tool command updated, the heading "Cause (new in
  eval4)" made neutral ("Cause"); the forbidden list adds
  `benchmarks/eval5/results/`, `logs/`, `score/`, every earlier eval folder, `benchmarks/dev/`, `fixtures/`.
- 3.2 Three annotator agents in parallel, each with the brief and only its case list; every
  `confirmed_correction` carries `delta`, every case `cause` or `null`, and a confidence.
- 3.3 Merge `golden_parts/*.json` into `golden.json`; check the count equals the case count. SEC requests logged.

### Phase 4: blind runs
- 4.1 Re-check the freeze hashes, then `a`.
- 4.2 `a-pre014` (worktree, offline). Check: 0 error files and `grep -c OfflineMiss` on its log gives 0 (the count
  only; no log line is read). Worktree removed.
- 4.3 `c-run1`, `c-run2`, `c-run3`, each after a hash re-check and the cap rule (asked first, with the cases and
  `--batch-usd 8`).
- 4.4 Findings: a table of runs (exit, files, error files, model cost, SEC counter), nothing else.

### Phase 5: score and report
- 5.1 `regops evaluate --score`; `score/<label>.json`, `summary.json`, `RESULTS.md`.
- 5.2 Criterion (a) from `score/a.json` and `score/a-pre014.json`; criteria (b) and (c) from `summary.json`.
- 5.3 Cause scoring of `c-run1` into `cause_scores.json`; re-score.
- 5.4 Human spot-check list for the user; result recorded.
- 5.5 `EVAL5_FINDINGS.md`: protocol, results by run and by golden class, refusal classes of A's safe misses, the
  criteria, comparison with Eval Predictions, SEC and model spend.

### Phase 6: documents
- 6.1 `benchmarks/README.md` row for eval5; `AGENTS.md` headline paragraph (eval5 becomes the honest headline; eval4
  a seen set).
- 6.2 `PRODUCT.md` §9 row for SPEC-015 and a status note with the eval5 result; the stale line in §3 naming SPEC-004
  as the next unseen evaluation updated (asked first).
- 6.3 If criterion (a) fails: a new spec to revert SPEC-014, not a change in this one.

## Risks

| Scenario | Severity | Wrong-answer type | Mitigation | Residual risk |
|---|---|---|---|---|
| An annotator sees system output or another golden | High | inflated score | the brief's forbidden list; annotators get only their cases and `doc_tool.py`; no output exists before golden is merged except in `results/`, which nobody opens | low |
| Golden is wrong (a delta or a status) | High | a correct answer scored wrong, or the reverse | three annotators, confidence per case, the user's spot-check of every `wrong` and low-confidence case | some |
| Code changes after the freeze | High | the number describes other code | hash re-check before every run; `backend/app/` untouched on this branch | none known |
| SPEC-014 gives a false "no correction" | High | false "no correction" | criterion (a) lists every flip; the user checks each; one `wrong` reverts the rule | measured here |
| Fewer than 30 usable positives in the reserve | Low | smaller sample | take what the rule yields; no pick outside the rule; the count goes in the headline | — |
| The dated model changes behaviour or is retired | Medium | not comparable with eval4 | dated model id in `freeze.json`; if unavailable, stop and ask | low |
| SEC or model budget exhausted mid-run | Medium | `error` cases | budgets above eval4's spend; the cap rule before each C run; errored cases re-run once | low |

## Done Criteria

- Every run scored; `RESULTS.md` generated; criteria (a), (b), (c) recorded with their cases.
- Freeze hashes matched before every run; no `backend/app/` change on the branch.
- `EVAL5_FINDINGS.md` complete, the spot-check recorded.
- `uv run pytest -q` green (state skips); `ruff`, `mypy` clean.
- `benchmarks/README.md`, `AGENTS.md` and (asked first) `PRODUCT.md` state the eval5 headline.

## Implementation Status

| Phase | Status | Evidence |
|---|---|---|
| 1 | Done | tag `eval5-freeze` on `ca03fb7` pushed; `benchmarks/eval5/freeze.json` (63 hashes, equal to the tag); 462 passed, 0 skipped |
| 2 | Done | 30 positives E80–E109 from the reserve (8 skipped, 1 beyond 30; pool exhausted), 8 controls C22–C29, seed 20261220; 72 SEC requests, counter 1,740 |
| 3 | Done | three blind annotators, `golden.json` (38 cases); rules for E104 and E88 fixed before any run; 111 SEC requests |
| 4 | Done | `a`, `a-pre014`, `c-run1`–`c-run3`: exit 0, 38 files, 0 errors each; `--batch-usd 8` (deviation); model $2.131; SEC 433 |
| 5 | Partly done | 5.1–5.2 done (A 22 of 38, 1 wrong E88; SPEC-014 criterion held: E101, E109 correct; C equals A); 5.3 cause scoring and 5.4 spot-check not done |
| 6 | Not done | stopped by the user (2026-12-20) |

## Changelog

### 2026-12-20
- Skeleton with open questions.
- Open questions resolved by the user (all defaults); full design written; status set to Ready.
- pre-implement-spec: Ready; applied its fixes (no log lines read before scoring, selection tooling through
  `SecClient`, the hash re-check command, neutral cause heading, the stale PRODUCT.md line in Phase 6).
- Phase 1 done: tag `eval5-freeze` pushed, `freeze.json` written, suite green; status In progress.
- Phase 2 done: `cases_eval5.json` (38 cases), `selection.json`, `controls.json`.
- Phase 4: `--batch-usd` raised from 3 to 8 (the agent's worst-case check refused 3); the $5 hand cap unchanged.
- Phases 3 to 5.2 done; work stopped by the user after scoring (no spot-check, no cause scoring, no Phase 6). Status stays In progress; the PR stays a draft.
