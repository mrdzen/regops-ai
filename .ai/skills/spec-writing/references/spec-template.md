# SPEC-NNN: <Title>

Status: Draft
Date: YYYY-MM-DD

Product spec: `.ai/specs/PRODUCT.md` §<section>

## TLDR

<2–4 lines: what changes, why, and the expected effect on eval outcomes.>

## Open Questions   <!-- skeleton only; delete once answered -->

- **Q1**: <question> — *proposed default:* <answer>

## Decisions

- <decision> — <source: user (date) | file path | finding E-number>

## Problem

<What fails today. Cite E-numbers and the cause from the eval findings.>

## Approach

<How it works. Which stage (E1–E4, decide) changes. Data flow for the new path.>

**Rejected alternative:** <option> — <why>.

## Invariants Touched

| Invariant (AGENTS.md → Always) | How it stays intact |
|---|---|
| Money is `Decimal` | ... |

## Eval Predictions

| Case | Today | Expected after | Why |
|---|---|---|---|
| E26 | wrong | correct | ... |
| <control / currently-correct case> | correct | correct (must not move) | ... |

## Phases

### Phase 1: <name>
- 1.1 <step> — tests: `tests/test_x.py::test_y` (incl. one negative case)
- 1.2 ...

### Phase 2: <name>
- ...

## Risks

| Scenario | Severity | Wrong-answer type | Mitigation | Residual risk |
|---|---|---|---|---|
| ... | High | false confirmation | ... | ... |

## Done Criteria

- `uv run pytest -q` green (state skips).
- Offline replay of `benchmarks/dev/cases.json` unchanged except where predicted.
- <change-specific criterion>

## Changelog

### YYYY-MM-DD
- Initial specification
