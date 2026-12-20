# Review Checklist — RegOps AI

Apply every section that matches a changed hunk. Each line is a yes/no check.

## 1. Money and numbers
- [ ] Values, deltas and tolerances are `Decimal`; no `float()` and no float literals in arithmetic.
- [ ] EdgarTools facts build `Decimal` from the string `value`, never `numeric_value`.
- [ ] Scale ("in thousands") and sign (parentheses) are handled explicitly where HTML tables are parsed.
- [ ] Tolerance derives only from the facts' `decimals` (or a spec-approved, tested relaxation with its bound).

## 2. SEC access
- [ ] All HTTP goes through `SecClient` (including EdgarTools and eval tooling).
- [ ] No rate above 2 req/s; budgets (60 per case, 200 total) respected; new per-case cost stated.
- [ ] Offline mode still raises `OfflineMiss` on a cache miss instead of fetching.
- [ ] No secrets, `.env` content or `EDGAR_IDENTITY` hard-coded or logged.

## 3. Comparability (E3)
- [ ] `compare_facts.py` stays pure: no I/O, no network, no LLM, no env reads.
- [ ] Entity, concept, period, unit, scope, dimensions and accounting basis all match before a delta.
- [ ] `dimensions=None` (unknown) is never treated as equal to `{}` (none).
- [ ] Any doubt yields `not_comparable`, not a guess. `N01_TRAP` still yields `not_comparable`.
- [ ] Predecessor/successor or SPAC entity mismatch cannot be compared as the same entity.

## 4. Evidence and decision
- [ ] `filter_as_of` is inclusive (filed ≤ `as_of`); no document filed after `as_of` reaches evidence or facts.
- [ ] Every accepted number has two sources: a correction table that adds up, or a later filing.
- [ ] `confirmed_correction` requires correction language, or a footing correction-table row under a before/after
  header (exact `Decimal` match, no tolerance), from the revising filing or an Item 4.02 8-K.
- [ ] An Item 4.02 notice after the period still blocks `no_correction_found`, except for an unchanged value from
  an amended filing for the asked period filed on or after the latest notice (same day: by acceptance time), in an
  independent pair (SPEC-014, `refiled_unchanged`).
- [ ] Only the six allowed statuses are produced.
- [ ] Decision logic stays deterministic (no randomness, no LLM input, stable ordering).

## 5. Model
- [ ] Strategy A (`regops investigate`) calls no model.
- [ ] The model receives the computed comparison and evidence; it cannot change numbers or status.
- [ ] Citations are validated against the evidence registry; unknown IDs are rejected.
- [ ] On status disagreement the deterministic status wins and the disagreement is logged in limitations.
- [ ] `regops agent --mode offline --model live` is still refused.

## 5a. Agent (SPEC-002)
- [ ] The status comes only from `investigate.decide`, re-run unchanged; the agent can only move
      `insufficient_evidence` to `confirmed_correction`, and every other goal keeps the status locked.
- [ ] Agent tools are read-only, check every accession against the visible filings (period end <= filed <= `as_of`)
      and fetch only through `SecClient` within the agent's 15-request limit; no URL argument.
- [ ] Every budget (cycles, tool calls, tokens, cost, time) is checked before the call; a limit ends the run with a
      stop reason and a written report.
- [ ] Report claims keep only registered, dated, located citations; a kept claim is `quoted` only when code found
      its quote in a cited passage, otherwise `cited_unverified`; never `supported`.
- [ ] Graph state holds data only (no client, model or clock), so a checkpoint resumes without repeating finished nodes.
- [ ] A live model run (`--model live`) was asked for, with its cases and `--batch-usd` ceiling.

## 6. Leakage and eval integrity
- [ ] No pipeline module reads `benchmarks/dev/golden/` or any eval `golden*.json`; only `backend/app/pipeline/evaluate.py` does.
- [ ] `cases*.json` contain public inputs only (no expected status or values).
- [ ] Frozen eval directories (`benchmarks/eval1/`, `benchmarks/eval2/`, `benchmarks/eval3/`) are not modified.
- [ ] No accuracy claim quotes a re-run of an old eval set as unseen.

## 7. Tests
- [ ] New behaviour has tests; relaxations have a negative test at the boundary.
- [ ] Tests use fixtures or synthetic data, never live SEC.
- [ ] Fixture-dependent tests skip cleanly without `fixtures/raw/`.

## 8. Docs
- [ ] New or changed specs, comments, docstrings, commit messages and docs are in English.
- [ ] Active spec updated (progress, changelog) if one covers the change.
- [ ] `AGENTS.md` updated if a new rule or module was introduced.
- [ ] `docs/spikes/SPIKE-001-FINDINGS.md` and eval findings stay unchanged unless the user asked.
