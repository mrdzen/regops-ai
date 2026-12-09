---
name: spec-writing
description: Write or review a RegOps AI specification in .ai/specs/ before coding. Use for any MVP package item, decision-rule or status change, new data source, multi-module change, or fresh eval run. Produces a skeleton with an Open Questions gate, then a full spec with phases, eval predictions and risks. Triggers on "write a spec", "spec for", "design", "plan the MVP package", "review this spec".
---

# Spec Writing

Design the change on paper first. The spec is what `pre-implement-spec` audits and `implement-spec` executes.

## Workflow

1. **Load context.** Read `AGENTS.md` (Task Router rows that match), `.ai/specs/AGENTS.md`, `.ai/specs/PRODUCT.md`, `.ai/lessons.md`,
   `spikes/001-sec-edgar/FINDINGS.md` → "Status: CLOSED", and the source files the change touches. For an MVP item, also read the eval
   findings for the E-numbers it cites (`spikes/001-sec-edgar/eval2/EVAL2_FINDINGS.md`, `spikes/001-sec-edgar/eval3/EVAL3_FINDINGS.md`).
2. **Look before you ask.** Search the repo for anything the code or past findings answer; record it under Decisions
   with its source (e.g. "tolerance comes from `decimals` — `compare_facts.py`"). Ask only what the repo cannot answer:
   requirements, priorities, ambiguous behaviour, product-owner calls.
3. **Write the skeleton** in English (whatever the task language) to `.ai/specs/implementation/SPEC-NNN-<SLUG>.md` (number and slug from `PRODUCT.md` §9 when
   reserved, else the next free number; see `.ai/specs/AGENTS.md`) with `Status: Draft`: TLDR, Open Questions (each with a
   proposed default), Decisions so far. Use `references/spec-template.md`.
4. **STOP after the skeleton** and present the Open Questions. This is a hard gate. "defaults" / "ok" accepts all
   proposed defaults.
5. **Resolve.** Move each answer into Decisions, delete the Open Questions block. Repeat the gate only for new unknowns.
6. **Design.** Fill Approach, Invariants touched, Eval Predictions, Phases (steps + tests per step), Risks, Done
   criteria. Keep only what is specific to this change; do not restate `AGENTS.md`.
7. **Self-review** with the checklist below, then set `Status: Ready` and add a Changelog line.

## Spec Review Checklist

- Every behaviour change names the E-cases it should flip and the cases that must not move (Eval Predictions).
- Every invariant from `AGENTS.md` → Always that the change touches is listed with how it stays intact (Decimal,
  `SecClient` only, pure compare, `None` ≠ `{}`, two sources, deterministic decision, LLM explains only, as-of
  inclusive).
- Any relaxation (tolerance, softer confirmation) is explicit, bounded and has a test that shows where it stops.
- New SEC access states its request cost per case against the 60/200 budgets.
- Each phase ends with the full suite green and adds tests for the new behaviour, including a negative case.
- No golden data, unseen-case outputs or system results are referenced as inputs.
- Risks name the wrong-answer scenario (false confirmation, wrong delta, false "no correction") and its mitigation.

## Reviewing an Existing Spec

Produce: Summary (1–3 sentences), Findings grouped Critical / High / Medium / Low with section references, and the
checklist above with pass/fail per line. Critical = can produce a wrong answer or leak golden/future data.
