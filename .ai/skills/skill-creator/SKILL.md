---
name: skill-creator
description: Create or update a skill in the RegOps AI harness (.ai/skills/<name>/SKILL.md plus the .claude/skills symlink). Covers frontmatter rules, progressive disclosure, scripts and references, and registration in the Task Router. Triggers on "create a skill", "new skill", "update skill".
---

# Skill Creator

A skill is a folder `.ai/skills/<name>/` with a required `SKILL.md` and optional `scripts/`, `references/`, `assets/`.
Claude Code loads it through the committed symlink `.claude/skills/<name> -> ../../.ai/skills/<name>`.

## Frontmatter

```yaml
---
name: <kebab-case, equal to the folder name, 1–64 chars>
description: <what it does + when to use it + trigger phrases, in English; ≤ 1024 chars>
---
```

Only `name` and `description`. The description is the only thing the agent sees before activation, so put the
triggers there, not in the body.

## Body

- English only (description included), imperative, ≤ ~150 lines. Assume the agent is smart; include only project knowledge it lacks.
- Sections: one-line purpose, Arguments (if any), Workflow (numbered steps), Output, Rules/Never.
- Reference project rules by path (`AGENTS.md`, `review-gate/references/review-checklist.md`) instead of copying them.
- Move long reference material to `references/*.md` and say when to read it. Put deterministic, repeated logic in
  `scripts/` (Python run with `uv run python`), and never let a script call SEC except through `SecClient`.
- Do not name a skill after a Claude Code built-in command (`code-review`, `simplify`, `init`, `review`,
  `security-review`): the built-in would shadow or be shadowed.

## Steps

1. Check `.ai/skills/README.md` that no existing skill covers the need; extend it instead if one does.
2. Create `.ai/skills/<name>/SKILL.md`.
3. Link it: `ln -s ../../.ai/skills/<name> .claude/skills/<name>`.
4. Add a row to `.ai/skills/README.md` and, if it serves a task type, to the Task Router in `AGENTS.md`.
5. Validate: `uv run pytest tests/test_harness.py -q`.
6. Try it on a real request and fix what breaks.
