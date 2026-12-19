---
name: create-agents-md
description: Create or rewrite an AGENTS.md (root or folder-level) in the RegOps AI repo using the Always / Ask First / Never / Validation Commands structure and a prescriptive tone. Use when adding a new package or folder that needs agent rules, or when an AGENTS.md grows descriptive or stale. Triggers on "write AGENTS.md", "update agent rules", "add rules for".
---

# Create AGENTS.md

AGENTS.md files are instructions, not documentation. Every sentence tells the agent what to do, what to ask, what never
to do, or how to check.

## Required Sections (in this order, exact headings)

| Section | Content |
|---|---|
| `## Always` | MUST / MUST NOT rules applied without asking. The bulk. Each rule: **bold rule** — consequence. |
| `## Ask First` | Decisions needing the user: scope, decision rules, dependencies, live SEC or LLM spend, frozen dirs. |
| `## Never` | Hard prohibitions, each starting with "Never". |
| `## Validation Commands` | Real, copy-paste commands that prove the area works. |

Extra sections (Task Router, architecture, key files) go after these. A tie between sections goes to the strictest:
Never > Ask First > Always.

Minimums: small file (< 80 lines) 3 Always / 1 Ask First / 2 Never / 1 command; medium (80–150) 5/2/3/2; large (150+)
8/2/4/2.

## Rules

- Write in English.
- Start sections and bullets with a verb: Use, Add, Run, MUST, Never. Never "This module provides…".
- Prefer "When to use" columns over "Description" columns.
- Keep the root `AGENTS.md` under ~230 lines; push details to folder-level `AGENTS.md` or skills and add a Task Router
  row pointing there.
- Folder-level files go next to the code (`backend/AGENTS.md`, `.ai/specs/AGENTS.md`) and must not contradict the root;
  report contradictions instead of resolving them silently.
- Every path and command must exist; run the Validation Commands before finishing.
- `CLAUDE.md` stays a one-line `@AGENTS.md` include. Put one beside every folder-level `AGENTS.md` too, so the rules
  load when work starts in that folder.
- A folder gets its own file only when it has rules the root does not state (`backend/app/pipeline/`,
  `backend/app/agent/`); a small folder is a row in its parent's Layout table. Safety invariants stay in the root.
- Add a new file to `AGENTS_FILES` in `backend/tests/test_harness.py` and to the root Task Router.

## Validation

```bash
uv run pytest tests/test_harness.py -q
```
