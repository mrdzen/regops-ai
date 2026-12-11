# Specs Folder — Agent Rules

Write the design down here before non-trivial code. `PRODUCT.md` says what the product is; implementation specs say how
each part is built; `implement-spec` executes them and `review-gate` checks against them.

## Layout

```text
.ai/specs/
  PRODUCT.md                          # master product specification (product-owner document)
  spikes/SPIKE-NNN-<SLUG>.md          # active time-boxed experiments
  implementation/SPEC-NNN-<SLUG>.md   # active implementation specs, e.g. SPEC-001-DATA-LAYER.md
  implemented/                        # Done specs and spikes, same file names,
                                      # e.g. SPIKE-001-SEC-EDGAR-FEASIBILITY.md
```

## Always

- MUST read `PRODUCT.md` before writing any spec, and keep every implementation spec consistent with it.
- MUST check `implementation/` for an existing spec before changing `backend/app/`; update it instead of starting a second one.
- MUST create a spec for: any MVP package item, any change to decision rules or statuses, any new data source or
  backend, any change touching more than two `backend/app/` modules, and every fresh eval run.
- MUST name implementation specs `implementation/SPEC-NNN-<SLUG>.md`: `NNN` is three digits, `<SLUG>` is UPPER-KEBAB.
  Use the number and slug `PRODUCT.md` §9 reserves when the spec matches one (SPEC-001-DATA-LAYER …
  SPEC-007-DEPLOYMENT); otherwise take the next free number above the highest used or reserved one.
- MUST name spikes `spikes/SPIKE-NNN-<SLUG>.md` (same number and slug rules; numbering separate from SPEC).
- MUST carry a status line (`Status:` or `**Status:**`) with one of `Draft`, `Ready`, `In progress`, `Done`. Only
  `Ready` or `In progress` specs may be implemented.
- MUST move a spec or spike to `implemented/` with `git mv` (name unchanged) when it becomes `Done`, and in the same
  change update every link to it (`grep -rn <FILE-NAME> .` — `PRODUCT.md` §9, `AGENTS.md`, `README.md`, other specs).
- MUST state, for every behaviour change, which past eval cases (E-numbers) it is expected to flip and which must not
  move. This is the spec's falsifiable prediction for the next fresh eval.
- MUST update the Changelog with the exact date after each implemented phase.
- MUST write specs in English, whatever language the task was given in.

## Ask First

- Ask before changing `PRODUCT.md` (product scope, MVP commitments, status contract); it is a product-owner document.
- Ask before setting `Status: Done` and moving to `implemented/` if a phase is unfinished or its tests are not green.
- Ask before adding data-layer work outside SPEC-001 (the data layer is frozen as baseline A; PRODUCT.md v1.3).
- Ask before taking a number outside `PRODUCT.md` §9 or renumbering an existing spec.

## Never

- Never leave Open Questions in a spec marked `Ready`.
- Never put golden answers, expected statuses of unseen cases or system outputs of a pending eval in a spec.
- Never leave stale module names, functions or assumptions in an updated spec.
- Never edit a `Done` spike beyond its status line; findings go in `FINDINGS.md`-style reports.

## Validation Commands

```bash
ls .ai/specs/spikes .ai/specs/implementation .ai/specs/implemented
uv run pytest tests/test_harness.py -q          # checks names and status lines
```

## Detailed Guidance

- Writing: `.ai/skills/spec-writing/SKILL.md` (template in `references/spec-template.md`).
- Readiness check: `.ai/skills/pre-implement-spec/SKILL.md`.
- Implementation: `.ai/skills/implement-spec/SKILL.md`.
- Skip specs for typo fixes, single-file refactors with no behaviour change, and test-only additions.
