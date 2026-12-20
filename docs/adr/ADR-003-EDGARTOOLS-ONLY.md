# ADR-003: EdgarTools as the only XBRL fact source

- **Status:** accepted (2026-12-20)
- **Decision owner:** RegOps AI product owner
- **Supersedes:** the clause of ADR-001 (`docs/adr/ADR-001-SEC-DATA-LAYER.md`) that keeps our own parser as a
  fallback (`XBRL_BACKEND=own`). The rest of ADR-001 stands.
- **Basis:** SPEC-012 (`.ai/specs/implemented/SPEC-012-DEMO-CLEANUP.md`)

## 1. Context

ADR-001 made EdgarTools the default fact source and kept our narrow lxml parser as a fallback and regression oracle,
selected with `XBRL_BACKEND=own`; `XBRL_FULL=1` also fetched schema and linkbase files. Since then every run, eval4
included, and the public demo have used EdgarTools with the instance file only. The fallback was selected by nothing
but a crosscheck test, and kept a second fact path to maintain in a project that is now a demo.

## 2. Decision

1. EdgarTools (`xbrl_edgartools.py`) is the only source of filing-level XBRL facts.
2. The own fact parser and the `XBRL_BACKEND` and `XBRL_FULL` settings are removed; only the extracted instance
   (`*_htm.xml`) is fetched.
3. `xbrl_instance.py` keeps the `RawFact` shape and `registrant_name`, which reads `dei:EntityRegistrantName` with
   lxml for the entity-name check.

## 3. Alternatives

- **Keep the fallback (ADR-001 as is).** Rejected for the demo: unused code and a crosscheck test for a path no run
  takes.
- **Keep the parser only as a test oracle.** Rejected: an oracle that no run uses still needs upkeep, and the
  fixture-backed replay tests already pin the EdgarTools output.

## 4. Consequences

- An EdgarTools bug has no in-repo fallback; the replay tests and the eval4 scores are the regression net.
- Fixtures fetched earlier with `XBRL_FULL=1` hold linkbase files that are no longer read.

## 5. Review triggers

- EdgarTools returns different facts after an upgrade, or its license or maintenance changes: restore the parser from
  git history (before SPEC-012) and compare.
- A filing type appears that EdgarTools cannot read from the instance alone.
