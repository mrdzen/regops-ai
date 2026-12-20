---
name: implement-spec
description: Implement a Ready RegOps AI spec from .ai/specs/ phase by phase, tests first, with the review-gate after each phase and progress tracked in the spec. Arguments - [spec path] [phase N | N-M | all]. Triggers on "implement spec", "implement phase", "build from spec", "code the spec".
---

# Implement Spec

Execute a spec one phase at a time. Stop after each phase unless `all` was given.

## Arguments

- `spec` (optional): path or ID (`SPEC-001`) under `.ai/specs/implementation/` or `.ai/specs/spikes/`. Without it, use the only spec with `Status: Ready` or `In progress`; ask
  if there are several.
- `phases` (optional): `N`, `N-M` or `all`. Default: the next unfinished phase.

## Pre-Flight

1. Refuse unless the spec's status is `Ready` or `In progress`. Suggest `pre-implement-spec` if it has not been run.
2. Read the spec, `AGENTS.md` (matching Task Router rows), `.ai/lessons.md`, and
   `.ai/skills/review-gate/references/review-checklist.md`.
3. Record the baseline: run `uv run pytest -q` once and note pass/fail/skip counts and whether `fixtures/raw/` exists.
   Pre-existing failures are baseline, not yours, but report them.
4. Set `Status: In progress` on the first phase.

## Per Phase

1. **Plan** (show the user, 3–8 lines): files to change, tests to add, invariants at risk.
2. **Tests first.** Add the step's tests, including the negative case from the spec. Run them and see them fail for
   the right reason.
3. **Implement** the smallest change that passes. Keep `compare_facts.py` pure, money in `Decimal`, SEC access through
   `SecClient`.
4. **Validate.** `uv run pytest -q`. A phase is done only with no new failures against the baseline.
5. **Replay check** when the phase changes pipeline behaviour and `fixtures/raw/` exists:
   `uv run regops investigate --all --mode offline`, then compare statuses with the spec's Eval
   Predictions for `benchmarks/dev/cases.json` cases. An unpredicted status change is a blocker: stop and report it.
6. **Review.** Run the `review-gate` skill on the phase diff. Fix Critical and High findings before moving on.
7. **Track.** Tick the phase's steps in the spec, add an `## Implementation Status` row and a Changelog line with the
   date.
8. **Summarize** in 3–5 lines (what changed, tests, replay result, review result) and stop for the user.

## Finish

After the last phase: full `uv run pytest -q`, then ask before setting `Status: Done`; on yes,
`git mv` the spec to `.ai/specs/implemented/` and update every link to it (see `.ai/specs/AGENTS.md`). If the spec is an MVP package item, remind the user that unseen accuracy is measured only by
the `fresh-eval` skill after the whole package is done.

## Rules

- Never live-run SEC or `--model live` inside this skill without asking (AGENTS.md → Ask First).
- Never run old eval sets to "check the score"; they are regression checks only and are quoted as seen.
- Never weaken a test or a golden expectation to make a phase pass.
- Report blockers immediately instead of working around them.
- After any user correction, append a rule to `.ai/lessons.md`.
