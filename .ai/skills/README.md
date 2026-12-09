# Skills

Source of truth for project skills. Each `.ai/skills/<name>/` is exposed to Claude Code through a committed relative
symlink `.claude/skills/<name>`. Invoke with `/<name>` or let the description trigger it.

| Skill | When to use |
|---|---|
| `spec-writing` | Before any non-trivial change: write or review a spec in `.ai/specs/`. |
| `pre-implement-spec` | Audit a spec for gaps, invariant risks, leakage and cost before coding. |
| `implement-spec` | Execute a Ready spec phase by phase, tests first, review after each phase. |
| `review-gate` | Review a diff against RegOps invariants and run the test gate. Complements built-in `/code-review`. |
| `check-and-commit` | Verify the tree and commit (no Co-Authored-By trailer). |
| `fresh-eval` | Run a fresh blind eval (next: the SPEC-004 A/B/C evaluation). |
| `create-agents-md` | Write or refactor an `AGENTS.md`. |
| `skill-creator` | Add or change a skill. |

Typical flow: `spec-writing` → `pre-implement-spec` → `implement-spec` (runs `review-gate` per phase) →
`check-and-commit` → for the SPEC-004 evaluation, `fresh-eval`.

Not ported from open-mercato on purpose: UI/design-system, ORM migration, integration builders, GitHub PR automation
(`auto-*`, `merge-buddy`), dev-container, tiers manifest and installer (too few skills to need tiers; symlinks are
committed instead).
