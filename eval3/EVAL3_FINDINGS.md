# Eval3: 25 unseen cases, frozen code (with the eval2 NCI guard), blind golden answers

## Protocol
- **Frozen code.** Hashes are in `freeze.json` and were checked before the run. The freeze includes the eval2 NCI guard.
  Nothing was changed after the run.
- **Positives (20).** The next items from the same seeded Item 4.02 pool, indexes 33–57. Only companies already used
  were skipped (8 of them); none were skipped for any other reason. Period rule and as_of are the same as before.
- **Controls (5).** Seed 20261212: AMN, MFIC, SAIA, BDCO (Blue Dolphin), ALL.
- **System outputs were not viewed before scoring.** The run log was redirected; only the exit code and the file count
  were checked.
- **Golden answers.** Three blind annotator agents wrote them from the filing text (`golden_parts/`, `golden.json`).
- **Human check (2026-12-09):** the reviewer confirmed E37, the riskiest confirmation (a former SPAC), against the restatement tables in the FY2024 10-K.
- **SEC requests:** cumulative counter 1,050 after the system run; no 403/429 responses.
- **Delta tolerance:** ±$1, because two filers rounded the same figure differently between tables.

## Result (`score.json`)

| Outcome | Cases | Count |
|---|---|---|
| Correct | E31–E33, E35, E37, E38, E40–E43, E47–E49, C09–C13 | **18 / 25** |
| Safe miss | E30, E34, E36, E39, E44, E45, E46 | **7 / 25** |
| Wrong (false confirmation, wrong delta or false "no correction") | none | **0 / 25** |

**By golden class**
- Real net-income corrections (15): 12 confirmed with the exact delta, 3 not confirmed.
- 4.02 notices with no net-income effect (4): all "insufficient", by the conservative rule.
- Correction declared but never filed (2): both correct.
- Controls (5): all correct.

## Causes of the safe misses (unchanged known causes; nothing new)
1. **The 4.02 rule blocks "no correction" (E30, E39, E44, E46).** The error did not touch net income.
2. **Rounding in the "previously reported" value (E34 and E36).** For example, the original 10-Q shows −3,147,385 while
   the restatement table shows −3,147,384; Compass shows 12,808 vs 12,807 thousand. The exact-equality mapping check
   rejects these as not comparable. Same cause as eval2 E21: 3 cases so far.
3. **Strict confirmation (E45, Massimo).** The values differ and a 10-K/A restated them, but no retrieved passage
   satisfied the confirmation rule.

## Combined with eval2 (50 unseen cases, two independent draws)

| | eval2 (frozen) | eval3 (frozen, with guard) |
|---|---|---|
| Correct | 13 / 25 | 18 / 25 |
| Safe miss | 11 | 7 |
| Wrong | 1 (E26; the guard now covers this) | **0** |
| Real corrections confirmed exactly | 6 / 14 | 12 / 15 |

The NCI guard did not block any correct answer in eval3. E40, E47 and E48 have noncontrolling interests and were
confirmed exactly.

## Recommendation
- The demo can state that 0 wrong answers were seen on 25 unseen cases with frozen code. Across 50 cases there was 1,
  before the guard.
- The cheapest next gain is the rounding tolerance in the "previously reported" check (3 cases across evals). It was
  deferred earlier as "optional"; this run shows it recurs.
