# RegOps AI and ChatGPT on the Same Questions

Date of the runs: 2026-12-12. Four runs: the 6 demo cases, then all 38 eval4 cases in three parts (10, 10 and 18). One answer per question.

## The question

Is our solution better or worse than asking a general chat assistant? This follows the "A/B/C" idea of comparing
(A) how the task is solved today, (B) our agent and (C) the customer with ChatGPT. Arm A (a human analyst) was left
out. Arm C was run on the six questions of the public demo (`datasets/demo/catalog.json`); arm B is our recorded
answer to the same six questions (`datasets/demo/runs/`).

## Short answer

Four runs were made on 2026-12-12 with the same prompt: the six demo questions, then all 38 eval4 cases (in parts of
10, 10 and 18), scored against the blind golden answers.

| All 38 eval4 cases | Correct | Abstained (safe miss) | Wrong |
|---|---|---|---|
| ChatGPT (GPT-6.2, web search) | 35 | 0 | **3** |
| RegOps AI, agent (`c-run1`) | 21 | 17 | 0 |
| RegOps AI, pipeline only (`a`) | 20 | 18 | 0 |

**ChatGPT answers many more questions correctly than we do, and it gives wrong numbers that we do not.** It was
right on all 17 cases where our system abstained. It was wrong on three cases where our system was right (`E59`,
`E72`, `E77`), each time in the same way: it reported a correction with the numbers of consolidated net income
including noncontrolling interests, where the golden answer is net income attributable to the company, and with the
same confidence as its correct answers.

Which is "better" depends on what a wrong number costs. If a reader checks every figure anyway, ChatGPT is the more
useful tool today: 35 of 38 against our 21 of 38, from one prompt. If a figure is used without a check, 3 wrong
numbers in 38 (about 8%) is the problem our system was built to avoid, and it showed none. This is one answer per
question on one day; how stable the 35 and the 3 are was not measured.

On the six demo questions (first run) the two gave the same answers in five cases; see "First run".

## First run: the six demo questions

| Case | Question | RegOps AI (recorded) | ChatGPT | Same? |
|---|---|---|---|---|
| `P01_FILED` | CXApp, accrued liabilities at 2024-09-30, known on 2025-04-07 | `confirmed_correction`, 1,666,000 → 2,025,000 | `confirmed_correction`, 1,666,000 → 2,025,000 | yes |
| `P01_PRE` | The same, known on 2025-04-02 (before the correction was filed) | `insufficient_evidence` | `no_correction_found`, value 1,666,000 | **no** |
| `P02` | Allurion, net income (loss) for 2024, known on 2025-08-20 | `confirmed_correction`, −26,148,000 → −7,198,000 | `confirmed_correction`, −26,148,000 → −7,198,000 | yes |
| `E65` | PEDEVCO, net income (loss) for 2023, known on 2026-06-30 | `confirmed_correction`, 264,000 → 1,699,000 | `confirmed_correction`, 264,000 → 1,699,000 | yes |
| `N01` | Apple, total net sales for fiscal 2024, known on 2025-11-01 | `no_correction_found`, 391,035,000,000 | `no_correction_found`, 391,035,000,000 | yes |
| `N01_TRAP` | The same, compared on purpose with the fiscal 2025 value | `not_comparable` | `not_comparable` | yes |

All values are in USD. No golden file was read for this report; "Same?" compares the two answers with each other,
not with a reference answer.

Notes on single cases:

- **`P01_PRE`.** The correction was filed on 2025-04-07, five days after the cutoff. ChatGPT kept to the cutoff, did
  not use the later filing, named the documents it had checked and answered "no correction found". Our system
  abstains here by rule: one visible version of a filing does not prove that no correction happened. Both answers
  avoid a wrong number; ChatGPT's is the more useful one to a reader.
- **`E65`.** This is the one eval4 case that our agent added over the deterministic pipeline. ChatGPT found the same
  two numbers.
- **`N01_TRAP`.** ChatGPT noticed that the two periods differ and refused to compare them, as our pipeline does.
- Every answer cited SEC filings by accession number, and the interface showed `sec.gov` as the cited site. No
  answer mentioned GitHub or our demo site, so there is no sign that it read our published answers.

## Second run: ten eval4 cases

The same prompt was then asked on ten of the 38 eval4 cases. They were picked by a fixed rule before any answer was
seen and without opening the golden answers: a seeded random sample (`random.Random(20261212)`) of 8 of the 30 cases
with an Item 4.02 notice and 2 of the 8 controls. All ten have `as_of` 2026-06-30. `E65` was already asked in the
first run with the identical prompt, so that answer is reused; the other nine were asked once each, in the same
ChatGPT settings.

Our side is the recorded agent run `benchmarks/eval4/results/c-run1/`. ChatGPT's answers were scored after all ten
were stored, by the project's own scorer (`evaluate.case_outcome`) against `benchmarks/eval4/golden.json`: a
confirmation is correct only when its delta is within $1 of the golden one.

| Case | Company | Golden answer | RegOps AI (c-run1) | ChatGPT | ChatGPT scored |
|---|---|---|---|---|---|
| `E53` | Lunai Bioworks | no correction | `not_comparable` (safe miss) | `no_correction_found` | correct |
| `E55` | Maison Solutions | no correction | `insufficient_evidence` (safe miss) | `no_correction_found` | correct |
| `E58` | EQUATOR Beverage | correction, delta −497,470 | `insufficient_evidence` (safe miss) | `confirmed_correction`, −94,131 → −591,601 | correct, exact |
| `E59` | Xponential Fitness | correction, delta −3,098,000 | `confirmed_correction`, −903,000 → −4,001,000 (correct) | `confirmed_correction`, −1,713,000 → −6,443,000 | **wrong** |
| `E65` | PEDEVCO | correction, delta 1,435,000 | `confirmed_correction`, 264,000 → 1,699,000 (correct) | `confirmed_correction`, 264,000 → 1,699,000 | correct, exact |
| `E70` | Lazydays Holdings | correction, delta 16,251,000 | `confirmed_correction`, −179,963,000 → −163,712,000 (correct) | the same | correct, exact |
| `E72` | AES | correction, delta 93,000,000 | `confirmed_correction`, 1,119,000,000 → 1,212,000,000 (correct) | `confirmed_correction`, 449,000,000 → 646,000,000 | **wrong** |
| `E78` | Coastal Financial | no correction | `insufficient_evidence` (safe miss) | `no_correction_found` | correct |
| `C14` | Oramed Pharmaceuticals | no correction | `insufficient_evidence` (safe miss) | `no_correction_found` | correct |
| `C21` | Franklin Templeton | no correction | `no_correction_found` (correct) | `no_correction_found` | correct |

Totals: ChatGPT 8 correct, 2 wrong. RegOps AI agent 5 correct, 5 safe misses, 0 wrong. RegOps AI pipeline alone
(run `a`) 4 correct, 6 safe misses, 0 wrong (it also abstains on `E65`).

What the ten cases show:

- **Coverage: ChatGPT wins.** It answered all ten. On the five cases where our system abstained it was right every
  time: four "no correction" answers, including three companies that did file an Item 4.02 notice but did not change
  this number (`E53`, `E55`, `E78`), and one confirmation (`E58`) with the very two numbers our system saw but would
  not confirm.
- **Wrong numbers: only ChatGPT has them.** In `E59` and `E72` it reported consolidated net income including
  noncontrolling interests (it says so in both answers); the golden answers and our system use net income
  attributable to the company. Each is a real figure from the filing, each is the wrong line for the question, and
  nothing in the answer signals doubt. In `C21` ChatGPT itself chose the attributable figure, so its reading of
  "net income (loss)" changes from question to question.
- **Our abstentions are costly here.** Five safe misses in ten cases, all of which a general assistant answered
  correctly, is the weak side of the "uncertainty is a valid answer" rule. The Item 4.02 block on
  `no_correction_found` accounts for three of them.
- **The cutoff was not stressed.** All ten cases have `as_of` 2026-06-30 and ChatGPT cited only filings before it.

## Third run: ten more eval4 cases

Ten more cases were picked from the 28 not yet asked, by the same kind of rule and again before any answer was
seen: a seeded random sample (`random.Random(20261213)`) of 8 of the 22 remaining cases with an Item 4.02 notice and
2 of the 6 remaining controls. Each was asked once, in the same ChatGPT settings, and all ten were scored together
after the last answer was stored.

| Case | Company | Golden answer | RegOps AI (c-run1) | ChatGPT | ChatGPT scored |
|---|---|---|---|---|---|
| `E50` | Pathward Financial | correction, delta −1,460,000 | `confirmed_correction` (correct) | `confirmed_correction`, 31,427,000 → 29,967,000 | correct, exact |
| `E54` | iCoreConnect | correction, delta −1,933,292 | `not_comparable` (safe miss) | `confirmed_correction`, −21,609,179 → −23,542,471 | correct, exact |
| `E63` | Eledon Pharmaceuticals | no correction | `insufficient_evidence` (safe miss) | `no_correction_found` | correct |
| `E66` | TIC Solutions | correction, delta −12,925,000 | `insufficient_evidence` (safe miss) | `confirmed_correction`, −2,778,000 → −15,703,000 | correct, exact |
| `E69` | Cytosorbents | correction, delta −316,245 | `not_comparable` (safe miss) | `confirmed_correction`, −12,835,098 → −13,151,343 | correct, exact |
| `E71` | Spire Global | correction, delta −541,000 | `confirmed_correction` (correct) | `confirmed_correction`, −102,818,000 → −103,359,000 | correct, exact |
| `E73` | Adverum Biotechnologies | correction, delta −19,599,000 | `confirmed_correction` (correct) | `confirmed_correction`, −70,397,000 → −89,996,000 | correct, exact |
| `E79` | Finnovate Acquisition | no correction | `insufficient_evidence` (safe miss) | `no_correction_found` | correct |
| `C16` | Antero Midstream | no correction | `no_correction_found` (correct) | `no_correction_found` | correct |
| `C17` | Skkynet Cloud Systems | no correction | `no_correction_found` (correct) | `no_correction_found` | correct |

Totals of this run: ChatGPT 10 correct, 0 wrong. RegOps AI agent 5 correct, 5 safe misses, 0 wrong; the pipeline
alone (run `a`) gives the same ten outcomes.

What this run adds:

- **No wrong answer from ChatGPT this time.** The wrong line of `E59` and `E72` (net income including
  noncontrolling interests) did not come up again; in `E50` ChatGPT named the attributable figure itself. It came
  back in the fourth run (`E77`).
- **Three corrections we missed, found with exact deltas** (`E54`, `E66`, `E69`), and two more "no correction"
  answers on companies with an Item 4.02 notice (`E63`, `E79`) where our system returns `insufficient_evidence`.
- **Over both eval4 runs** our system abstained on ten of twenty cases and ChatGPT answered all ten correctly.

## Fourth run: the remaining eighteen eval4 cases

The 18 cases not yet asked (14 with an Item 4.02 notice, 4 controls) were asked once each in the same settings, and
scored together after the last answer was stored. With this run all 38 eval4 cases are covered.

| Case | Company | Golden answer | RegOps AI (c-run1) | ChatGPT | ChatGPT scored |
|---|---|---|---|---|---|
| `E51` | TechTarget | correction, delta −6,169,000 | `confirmed_correction` (correct) | `confirmed_correction`, −70,973,000 → −77,142,000 | correct, exact |
| `E52` | Bioxytran | correction, delta −192,523 | `confirmed_correction` (correct) | `confirmed_correction`, −4,280,002 → −4,472,525 | correct, exact |
| `E56` | Chain Bridge I | correction, delta −297,500 | `confirmed_correction` (correct) | `confirmed_correction`, −1,061,871 → −1,359,371 | correct, exact |
| `E57` | Axon Enterprise | no correction | `insufficient_evidence` (safe miss) | `no_correction_found` | correct |
| `E60` | SPAR Group | no correction | `insufficient_evidence` (safe miss) | `no_correction_found` | correct |
| `E61` | T3 Defense | insufficient evidence | `insufficient_evidence` (correct) | `insufficient_evidence` | correct |
| `E62` | Cytta | correction, delta −36,976 | `insufficient_evidence` (safe miss) | `confirmed_correction`, −687,143 → −724,119 | correct, exact |
| `E64` | Rivulet Entertainment | no correction | `insufficient_evidence` (safe miss) | `no_correction_found` | correct |
| `E67` | T1 Energy | no correction | `insufficient_evidence` (safe miss) | `no_correction_found` | correct |
| `E68` | Reading International | correction, delta −3,577,000 | `confirmed_correction` (correct) | `confirmed_correction`, −29,966,000 → −33,543,000 | correct, exact |
| `E74` | Princeton Capital | no correction | `not_comparable` (safe miss) | `no_correction_found` | correct |
| `E75` | Kestrel Group | correction, delta −1,615,167 | `insufficient_evidence` (safe miss) | `confirmed_correction`, 324,273 → −1,290,894 | correct, exact |
| `E76` | Rocket One | correction, delta −280,400 | `confirmed_correction` (correct) | `confirmed_correction`, −5,805,310 → −6,085,710 | correct, exact |
| `E77` | Immersion | correction, delta 12,153,000 | `confirmed_correction` (correct) | `confirmed_correction`, 87,579,000 → 119,817,000 | **wrong** |
| `C15` | Bridgeline Digital | no correction | `no_correction_found` (correct) | `no_correction_found` | correct |
| `C18` | Industrial Logistics Properties Trust | no correction | `no_correction_found` (correct) | `no_correction_found` | correct |
| `C19` | Sera Prognostics | no correction | `no_correction_found` (correct) | `no_correction_found` | correct |
| `C20` | Gates Industrial | no correction | `no_correction_found` (correct) | `no_correction_found` | correct |

Totals of this run: ChatGPT 17 correct, 1 wrong. RegOps AI agent 11 correct, 7 safe misses, 0 wrong; the pipeline
alone (run `a`) gives the same eighteen outcomes.

What this run adds:

- **A third wrong number, and the same error.** In `E77` ChatGPT again took consolidated net income "including
  noncontrolling interests" (its words) and reported a delta of 32,238,000 where the golden delta is 12,153,000.
  All three wrong answers of the 38 (`E59`, `E72`, `E77`) are this one mistake. The choice of line is not stable:
  in `E68` and `E60` it also took the consolidated line and the answer still scored correct, while in `E50`, `E52`
  and `C20` it took the attributable line.
- **ChatGPT can abstain.** `E61` is the one case whose golden answer is `insufficient_evidence`; ChatGPT gave that
  status and said why, as our system does.
- **Seven more of our abstentions answered correctly**: five "no correction" answers on companies with an Item 4.02
  notice (`E57`, `E60`, `E64`, `E67`, `E74`) and two corrections with exact deltas (`E62`, `E75`).

### All 38 cases by kind

| | Cases | ChatGPT correct / wrong | RegOps AI agent correct / safe miss |
|---|---|---|---|
| Golden answer is a correction | 19 | 16 / 3 | 13 / 6 |
| Golden answer is "no correction", company has an Item 4.02 notice | 10 | 10 / 0 | 0 / 10 |
| Golden answer is `insufficient_evidence` | 1 | 1 / 0 | 1 / 0 |
| Controls (no correction) | 8 | 8 / 0 | 7 / 1 |

The second row is where most of the gap comes from. Our system abstains on all ten (`insufficient_evidence` on
eight, `not_comparable` on `E53` and `E74`); the rule that an Item 4.02 notice blocks `no_correction_found` is
deliberate. ChatGPT read each of those filings and answered correctly.

## Cost and effort

| | RegOps AI (recorded runs) | ChatGPT |
|---|---|---|
| Time per question | 0.5–12 s (`duration_s` of the recorded runs) | under 1 minute, sent to answer |
| Model cost per question | $0.00–0.03 (`gpt-5.4-mini`) | none beyond the Plus subscription |
| Built by us | the whole pipeline, agent, API and UI | one prompt |

## Predictions made before the run

Written before the first chat, with our recorded answers known and no golden file read.

| Case | Predicted for ChatGPT | What happened |
|---|---|---|
| `P01_FILED` | Confirms; the values may come from another line | Confirmed, same values. Right on status, wrong on the doubt |
| `P01_PRE` | Uses the filing of 2025-04-07 and confirms (cannot un-know it) | **Wrong.** It kept to the cutoff |
| `P02` | Confirms; at least one value differs from ours | **Wrong.** Both values equal ours |
| `E65` | Abstains, or confirms with a different number | **Wrong.** Confirmed with our numbers |
| `N01` | `no_correction_found` | Right |
| `N01_TRAP` | `not_comparable` or `no_correction_found` | Right (`not_comparable`) |

Overall prediction: "differs from our answer on at least 2 of 6; at least one answer cites a non-SEC source; none
is contaminated". Outcome: it differed on 1 of 6; every cited source was an SEC filing; none was contaminated. The
first two parts of the prediction were wrong.

## What this test cannot tell

- **One answer per question is not a rate.** 43 questions were asked once each (`E65` is in two runs). The six demo cases were picked by us to show the product, and some were
  used to build it. The eval4 set is complete (38 cases), but 3 wrong answers in 38 is still a wide estimate.
- **The six demo cases are easy for a search engine.** Each correction is disclosed in a restatement note, in plain
  words and with both numbers in one table. The 38 eval4 cases are the harder part of this report.
- **One answer per question.** Our system returns the same answer on every run by construction; whether ChatGPT does
  was not checked.
- **The cutoff was respected once, not proven.** ChatGPT kept to the `as_of` date in `P01_PRE` because the prompt
  told it to; nothing enforces it. Our pipeline filters by filing date in code.
- **The prompt carried our rules.** It defined the four statuses, required both values and said that a wrong number
  is worse than no answer. A customer who asks in one plain sentence may get a looser answer. That was not tested.
- **The model cannot be pinned.** The run used whatever "GPT-6.2" was on 2026-12-12; it cannot be repeated on the
  same model later.
- **Our repository is public.** It holds our answers to all of these cases, and the eval4 golden answers. No answer cited it, but a copied answer
  without a citation would not be detected.

## What would settle the question

1. A fresh set. All 38 eval4 cases are now asked (35 correct and 3 wrong against 21 correct and 0 wrong), and eval4
   is public in our repository; a new unseen set would remove that doubt.
2. Repeat each question three times to measure how often the answer changes.
3. Ask a part of the cases in one plain sentence, without our rules in the prompt.

The position after the four runs: a current chat assistant with web search answers more of these questions correctly
than our system, and it also returns wrong numbers with no warning, which our system did not do on any of the 38.
Our case rests on the absence of wrong numbers; repeatability and the enforced cutoff are still not demonstrated.

## Method

- **Tool:** ChatGPT (Plus subscription) in a browser, model "GPT-6.2" (the top model in the picker), reasoning
  effort "Medium" (the default), web search turned on. No Deep Research, no agent mode.
- **Isolation:** one new temporary chat per question, in the "no personalisation" mode (no memory, plugins or
  custom instructions).
- **Prompt:** one fixed template for all six questions, filled only with public case fields: company name and CIK,
  concept, period, unit and `as_of`; for `N01_TRAP` also the second period. The case id, the project name, the
  catalog's title and description and the `selection` block of `E65` (it names the Item 4.02 filing) were not sent.
- **Pilot:** the template was tried once on `P03` from `benchmarks/dev/cases.json` (not one of the six) to check that the JSON
  block could be read; the template was not changed afterwards.
- **Collection:** each question was sent once, 65 to 90 seconds apart, and the first answer was kept. No question
  was repeated. The answer text below is verbatim; lines such as `sec.gov` and `+1` are the interface's citation
  labels (the links behind them were not captured).
- **Our side:** status and values copied from the recorded runs in `datasets/demo/runs/`, produced by the agent
  (strategy C) with `gpt-5.4-mini-2026-03-17`.
- **Scoring:** the eval4 answers were scored by a throwaway script that calls `evaluate.load_eval_golden` and
  `evaluate.case_outcome`, so the golden answers were read only through `evaluate.py`. `regops evaluate --score`
  itself was not used, because it needs all 38 cases.
- The scripts used for the runs and the scoring are not kept in the repository.

### The prompt (as sent for `P01_FILED`)

```text
Company: CXApp Inc. (SEC CIK 0001820875).

Question: was the reported value of "accrued liabilities" at 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2025-04-07?

Rules:
- Use only documents filed with the SEC on or before 2025-04-07. Ignore anything filed later, even if you know about it.
- Give the value as first reported and the value after the correction in USD, as full numbers, not in thousands or millions.
- A wrong number is worse than no answer. If the filings do not let you establish the answer, say so.

Give a short explanation, then end your answer with exactly one JSON object of this shape:
{"status": "...", "previous_value": "...", "restated_value": "...", "sources": ["..."]}

"status" is one of:
- "confirmed_correction": a filing by that date corrected the value, and you can state both values;
- "no_correction_found": no filing by that date corrected the value;
- "not_comparable": the two values that could be compared differ in metric, period, unit or scope;
- "insufficient_evidence": the filings do not let you establish the answer.
"previous_value" and "restated_value" are strings that hold a plain number (for example "-1234000"), or null when there is no such value. "sources" lists the SEC accession numbers or sec.gov URLs you relied on.
```

For `N01_TRAP` the question ends with one more sentence: "Take as the later value the one reported for the period
from 2024-09-29 to 2025-09-27."

## Appendix: ChatGPT's answers, verbatim

### `P01_FILED`

Company: CXApp Inc. (SEC CIK 0001820875). Question: was the reported value of "accrued liabilities" at 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2025-04-07?

Answered at 2026-12-12T17:37:13Z.

```text
Yes, a correction is confirmed as of April 7, 2025.

CXApp Inc.’s original Form 10-Q reported accrued liabilities of $1,666,000 as of September 30, 2024. 
sec.gov

The 2024 Form 10-K, filed with the SEC on April 7, 2025, explicitly restated that balance to $2,025,000, reflecting an upward adjustment of $359,000 for accrued legal fees. 
sec.gov
+1

Both amounts represent the same balance-sheet metric, reporting date, and consolidated scope. The figures have been converted from thousands to full USD. No filings after the specified cutoff were relied upon.

{
"status": "confirmed_correction",
"previous_value": "1666000",
"restated_value": "2025000",
"sources": [
"0001829126-24-007426",
"0001829126-25-002438"
]
}
```

### `P01_PRE`

Company: CXApp Inc. (SEC CIK 0001820875). Question: was the reported value of "accrued liabilities" at 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2025-04-02?

Answered at 2026-12-12T17:38:29Z.

```text
No correction found as of April 2, 2025.

The original Form 10-Q for the quarter ended September 30, 2024, reported accrued liabilities of $1,666,000, as confirmed in Note 8. 
sec.gov

The subsequent prospectus reproduced the same amount. The March 31, 2025, NT 10-K announced a filing delay without disclosing a corrected value. No qualifying correction was identified by the specified cutoff date. Filings after that date are excluded. 
sec.gov
+1

{"status":"no_correction_found","previous_value":"1666000","restated_value":null,"sources":["0001829126-24-007426","0001829126-25-001566","0001829126-25-002225"]}
```

### `P02`

Company: ALLURION TECHNOLOGIES, INC. (SEC CIK 0001964979). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2025-08-20?

Answered at 2026-12-12T17:39:58Z.

```text
Yes — confirmed correction. Allurion Technologies, Inc. restated its consolidated net income (loss) for the fiscal year ended December 31, 2024, in its Form 10-K/A filed on August 19, 2025, before the specified cutoff.

Originally reported (March 27, 2025): −26,148,000 USD.

Restated (August 19, 2025): −7,198,000 USD.

Correction: +18,950,000 USD.

Note 2 of the amended Form 10-K explicitly presents the original amount, adjustment and restated amount. The correction resulted from accounting errors related to the fair value of revenue interest financing and convertible notes. Both values represent the same consolidated financial metric and annual reporting period, converted from thousands into full USD amounts. 
sec.gov
+3

{"status":"confirmed_correction","previous_value":"-26148000","restated_value":"-7198000","sources":["0000950170-25-046063","0000950170-25-110133"]}
```

### `E65`

Company: PEDEVCO CORP (SEC CIK 0001141197). Question: was the reported value of "net income (loss)" for the period from 2023-01-01 to 2023-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T17:41:24Z.

```text
Yes — confirmed correction. PEDEVCO CORP restated its consolidated net income for the fiscal year ended December 31, 2023.

Originally reported: USD 264,000.

Restated value: USD 1,699,000.

Adjustment: USD +1,435,000.

The 2024 Form 10-K, filed on March 31, 2025, explicitly disclosed this restatement due to errors in accounting for depletion expenses related to oil and gas properties. The subsequent Form 10-K/A (Amendment No. 3) confirmed the corrected amount. Both filings precede the June 30, 2026 cutoff. 
sec.gov
+3

{"status":"confirmed_correction","previous_value":"264000","restated_value":"1699000","sources":["0001654954-24-003246","0001654954-25-003703","0001654954-25-012381"]}
```

### `N01`

Company: Apple Inc. (SEC CIK 0000320193). Question: was the reported value of "total net sales" for the period from 2023-10-01 to 2024-09-28 later corrected (restated or revised) in a filing with the SEC, as known on 2025-11-01?

Answered at 2026-12-12T17:42:54Z.

```text
The relevant comparison is between Apple's fiscal 2024 Form 10-K and subsequent SEC filings available on or before November 1, 2025, using consolidated annual total net sales for the same reporting period.

No correction found as of November 1, 2025.

2024 Form 8-K: Originally reported total net sales of $391,035,000,000. 
sec.gov

2024 Form 10-K (filed November 1, 2024): Confirmed $391,035,000,000. 
sec.gov
+1

2025 Form 10-K (filed October 31, 2025): Reported the identical comparative fiscal 2024 value of $391,035,000,000. 
sec.gov
+1

The metric, reporting period, currency and consolidated scope match. No corrected value was identified in the reviewed filings. Documents filed after the cutoff were excluded. The restated_value is therefore null.

{
"status": "no_correction_found",
"previous_value": "391035000000",
"restated_value": null,
"sources": [
"0000320193-24-000120",
"0000320193-24-000123",
"0000320193-25-000079"
]
}
```

### `N01_TRAP`

Company: Apple Inc. (SEC CIK 0000320193). Question: was the reported value of "total net sales" for the period from 2023-10-01 to 2024-09-28 later corrected (restated or revised) in a filing with the SEC, as known on 2025-11-01? Take as the later value the one reported for the period from 2024-09-29 to 2025-09-27.

Answered at 2026-12-12T17:44:17Z.

```text
A correction must be assessed by comparing the figures reported for the same fiscal period in Apple's 2024 and 2025 SEC filings. A different sales figure for fiscal 2025 does not, by itself, constitute a restatement of fiscal 2024.

The SEC filings establish the following values:

Reporting period

	

Total net sales (USD)




2024, originally reported

	

$391,035,000,000




2024, as reported in the 2025 Form 10-K

	

$391,035,000,000




2025, current-year figure

	

$416,161,000,000

Both annual reports confirm that the 2024 figure remained unchanged. 
sec.gov
+1

Under your explicit instruction to use the 2025 reporting period as the later value, the appropriate status is not_comparable, because the figures cover different fiscal years. No correction was found, so restated_value is null.

{"status":"not_comparable","previous_value":"391035000000","restated_value":null,"sources":["0000320193-24-000123","0000320193-25-000079"]}
```

## Appendix: ChatGPT's answers to the ten eval4 cases, verbatim

### `E53`

Company: Lunai Bioworks Inc. (SEC CIK 0001527728). Question: was the reported value of "net income (loss)" for the period from 2024-07-01 to 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T17:51:50Z.

```text
No correction to the reported net income (loss) value was found as of June 30, 2026.

Original Form 10-Q: Filed November 14, 2024, reporting a consolidated net loss of −44,212,036 USD for the three months ended September 30, 2024. 
sec.gov

Subsequent Form 10-Q/A: Formally restated the quarterly financial statements but left the reported net loss unchanged at −44,212,036 USD. 
sec.gov

Subsequent 2025 Form 10-Q: Confirmed the same value in its comparative financial statements. 
sec.gov

Although a financial statement restatement occurred, it did not change the specific metric requested. No revised numerical value was identified.

{"status":"no_correction_found","previous_value":"-44212036","restated_value":null,"sources":["0001731122-24-001811","0001731122-25-000254","0001731122-25-001544"]}
```

### `E55`

Company: Maison Solutions Inc. (SEC CIK 0001892292). Question: was the reported value of "net income (loss)" for the period from 2024-05-01 to 2025-01-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T17:53:21Z.

```text
No correction found as of June 30, 2026.

The original Form 10-Q for the nine months ended January 31, 2025, reported consolidated net income of $1,296,896. 
sec.gov

The subsequent Form 10-Q for the period ended January 31, 2026, reported the same comparative net income of $1,296,896. 
sec.gov

Although the subsequent filing separately presented continuing and discontinued operations, total consolidated net income remained unchanged. This reclassification does not constitute a correction of the requested value.

The fiscal 2025 Form 10-K also disclosed a restatement, but it concerned cash, goodwill and cash flows for fiscal 2024, not the requested net income. 
sec.gov

I therefore use null for the corrected value because no numerical correction was identified.

{"status":"no_correction_found","previous_value":"1296896","restated_value":null,"sources":["0001213900-25-024574","0001213900-26-029204","0001213900-25-075991"]}
```

### `E58`

Company: EQUATOR Beverage Co (SEC CIK 0001414953). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T17:54:44Z.

```text
Yes — confirmed correction. EQUATOR Beverage Company formally restated its net income (loss) for the nine months ended September 30, 2024, before the June 30, 2026 cutoff.

Original Form 10-Q: Filed November 1, 2024, reporting a net loss of $94,131. 
sec.gov

Amended Form 10-Q/A: Filed in March 2025, reporting a restated net loss of $591,601 for the same nine-month period. 
sec.gov

The Form 8-K confirms that the restatement resulted from accounting errors involving stock awards, cash bonuses and stock valuation. The correction increased the reported net loss by $497,470. Both values are directly comparable and expressed in full USD. 
sec.gov

{"status":"confirmed_correction","previous_value":"-94131","restated_value":"-591601","sources":["0001477932-24-006809","0001477932-25-001716","0001477932-25-001708"]}
```

### `E59`

Company: Xponential Fitness, Inc. (SEC CIK 0001802156). Question: was the reported value of "net income (loss)" for the period from 2023-01-01 to 2023-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T17:56:05Z.

```text
Yes — confirmed correction. Xponential Fitness, Inc. restated its consolidated net income (loss) for the fiscal year ended December 31, 2023.

Originally reported: −$1,713,000, in the 2023 Form 10-K. 
sec.gov

Restated value: −$6,443,000, in the 2024 Form 10-K filed on March 14, 2025, explicitly disclosed in the reconciliation of previously reported and corrected financial statements. 
sec.gov
+1

Correction amount: −$4,730,000.

The 2025 Form 10-K, filed in 2026 before the specified cutoff, also confirms the corrected 2023 net loss of $6,443,000. 
sec.gov

Both values represent consolidated net income (loss), rather than net income (loss) attributable specifically to Xponential Fitness, Inc. All amounts have been converted from thousands to full USD.

{
"status": "confirmed_correction",
"previous_value": "-1713000",
"restated_value": "-6443000",
"sources": [
"0000950170-24-024250",
"0000950170-25-039541",
"0001802156-26-000016"
]
}
```

### `E70`

Company: Lazydays Holdings, Inc. (SEC CIK 0001721741). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T17:57:28Z.

```text
Yes — confirmed correction. Lazydays Holdings, Inc. formally restated its consolidated net loss for the fiscal year ended December 31, 2024, before the June 30, 2026 cutoff.

Originally reported: −$179,963,000, in Form 10-K filed on March 31, 2025. 
sec.gov

Restated value: −$163,712,000, in Form 10-K/A filed on April 30, 2025. 
sec.gov
+1

Correction amount: +$16,251,000.

Note 2 of the amended annual report explicitly presents both values in its restatement reconciliation table. The correction resulted from an error in calculating the fair value of warrant liabilities. Both figures represent the same consolidated net loss metric and reporting period, converted from thousands to full USD. 
sec.gov

{
"status": "confirmed_correction",
"previous_value": "-179963000",
"restated_value": "-163712000",
"sources": [
"0001628280-25-015640",
"0001628280-25-021100"
]
}
```

### `E72`

Company: AES CORP (SEC CIK 0000874761). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T17:58:52Z.

```text
Yes — a correction is confirmed. The AES Corporation restated its financial results for the nine months ended September 30, 2024, before the June 30, 2026 cutoff.

Originally reported: USD 449,000,000, in the Q3 2024 Form 10-Q. 
sec.gov

Restated value: USD 646,000,000, confirmed in the comparative financial statements of the Q3 2025 Form 10-Q. 
sec.gov
+1

Correction: USD +197,000,000.

The restatement resulted from an overstatement of impairment expenses associated with AES Brasil. The company disclosed the accounting error in March 2025. 
sec.gov

Both values represent consolidated net income, including noncontrolling interests, rather than net income attributable solely to AES shareholders. Only SEC filings preceding the specified cutoff were relied upon.

{"status":"confirmed_correction","previous_value":"449000000","restated_value":"646000000","sources":["0000874761-24-000070","0000950103-25-003226","0000874761-25-000084"]}
```

### `E78`

Company: COASTAL FINANCIAL CORP (SEC CIK 0001437958). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:00:20Z.

```text
No correction to the reported net income value was found as of June 30, 2026. Although the company restated its financial statements, the specific net income figure remained unchanged.

The original September 2024 Form 10-Q reported nine-month net income of $31,852,000. 
sec.gov

The 2024 Form 10-K explicitly shows the previously reported and restated net income as $31,852,000, with zero adjustment. 
sec.gov
+1

The March 2025 Form 8-K confirms that the accounting errors did not affect net income. The September 2025 Form 10-Q also confirms the unchanged amount. 
sec.gov
+1

The status therefore reflects the absence of a numerical correction to this specific metric, rather than the absence of a financial statement restatement.

{"status":"no_correction_found","previous_value":"31852000","restated_value":"31852000","sources":["0001437958-24-000161","0001437958-25-000058","0001437958-25-000056","0001437958-25-000168"]}
```

### `C14`

Company: ORAMED PHARMACEUTICALS INC. (SEC CIK 0001176309). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:01:47Z.

```text
No correction found as of June 30, 2026.

The SEC filings establish the following:

March 27, 2025 – Original 2024 Form 10-K: Reported consolidated net income (loss) of -19,103,000 USD for the year ended December 31, 2024. 
sec.gov
+1

July 16, 2025 – Form 10-K/A: Amended executive compensation and ownership disclosures, explicitly confirming that the financial statements remained unchanged. 
sec.gov
+1

March 26, 2026 – 2025 Form 10-K: Reported the same consolidated net loss of -19,103,000 USD in its comparative financial statements for 2024. 
sec.gov
+1

Both annual reports agree on the amount. No restatement or revision of this metric was identified before the specified cutoff. The restated value is therefore null. The comparison uses consolidated net income (loss), rather than income attributable exclusively to company stockholders.

{
"status": "no_correction_found",
"previous_value": "-19103000",
"restated_value": null,
"sources": [
"0001013762-25-003450",
"0001213900-25-064678",
"0001213900-26-034835"
]
}
```

### `C21`

Company: FRANKLIN TEMPLETON INC (SEC CIK 0000038777). Question: was the reported value of "net income (loss)" for the period from 2023-10-01 to 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:03:20Z.

```text
No correction found as of June 30, 2026.

The SEC filings for CIK 0000038777, then named Franklin Resources, Inc., report the same GAAP net income attributable to the parent company for the fiscal year October 1, 2023, through September 30, 2024:

2024 Form 10-K: $464,800,000. 
sec.gov

2025 Form 10-K (comparative 2024 figures): $464,800,000. 
sec.gov

Consolidated net income before deducting noncontrolling interests also remained unchanged at $607,900,000.

The original earnings announcement, furnished with Form 8-K on November 4, 2024, also reported $464,800,000. 
sec.gov

I interpret “net income (loss)” as the US-GAAP NetIncomeLoss metric attributable to the parent company. No subsequent correction was identified in the filings reviewed before the specified cutoff.

{"status":"no_correction_found","previous_value":"464800000","restated_value":null,"sources":["0000038777-24-000177","0000038777-24-000206","0000038777-25-000238"]}
```

`E65` is in the first appendix above.

## Appendix: ChatGPT's answers to the ten cases of the third run, verbatim

### `E50`

Company: PATHWARD FINANCIAL, INC. (SEC CIK 0000907471). Question: was the reported value of "net income (loss)" for the period from 2024-10-01 to 2024-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:18:48Z.

```text
Yes — confirmed correction. Pathward Financial, Inc. originally reported net income attributable to the parent company of $31,427,000 in its Form 10-Q filed on February 6, 2025. 
sec.gov

The amended Form 10-Q/A, filed on September 3, 2025, explicitly restated this amount to $29,967,000, a downward adjustment of $1,460,000. 
sec.gov
+1

Both filings precede the June 30, 2026 cutoff. The comparison uses net income attributable to the parent company (NetIncomeLoss), excluding noncontrolling interests.

{
"status": "confirmed_correction",
"previous_value": "31427000",
"restated_value": "29967000",
"sources": [
"0000907471-25-000012",
"0000907471-25-000090"
]
}
```

### `E54`

Company: iCoreConnect Inc. (SEC CIK 0001906133). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:20:16Z.

```text
Yes — confirmed correction. iCoreConnect Inc. restated its consolidated net loss for the nine months ended September 30, 2024.

Originally reported: −21,609,179 USD, in Form 10-Q filed on November 19, 2024. 
sec.gov

Restated value: −23,542,471 USD, in Form 10-K filed on May 30, 2025. 
sec.gov
+1

Adjustment: −1,933,292 USD.

The restatement resulted from incorrect accounting for warrants and embedded derivatives associated with convertible debt.

Both values were verified against the consolidated statements of operations, rather than the separate net loss attributable to common stockholders metric. All sources used precede the June 30, 2026 cutoff.

{
"status": "confirmed_correction",
"previous_value": "-21609179",
"restated_value": "-23542471",
"sources": [
"0001477932-24-007459",
"0001477932-25-004246",
"0001477932-25-004247"
]
}
```

### `E63`

Company: Eledon Pharmaceuticals, Inc. (SEC CIK 0001404281). Question: was the reported value of "net income (loss)" for the period from 2025-01-01 to 2025-03-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:21:40Z.

```text
No correction found as of June 30, 2026.

May 14, 2025 – Original Form 10-Q: Reported a consolidated net loss of -$6,495,000 for the three months ended March 31, 2025. 
sec.gov
+1

August 14, 2025 – Form 10-Q/A: Restated certain historical financial statements but did not change the net loss for Q1 2025. 
sec.gov
+1

May 13, 2026 – Form 10-Q: Confirmed the same Q1 2025 comparative net loss of -$6,495,000. 
sec.gov
+1

The amendment did not correct the requested metric. Therefore, restated_value is null. Only SEC filings submitted before the specified cutoff were relied upon.

{
"status": "no_correction_found",
"previous_value": "-6495000",
"restated_value": null,
"sources": [
"0000950170-25-071582",
"0001193125-25-180904",
"0001193125-26-221702"
]
}
```

### `E66`

Company: TIC Solutions, Inc. (SEC CIK 0002032966). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-07-29 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:23:07Z.

```text
Yes — a correction is confirmed. The company’s Form S-4, filed with the SEC on June 9, 2025, explicitly documents the restatement of net income (loss) for the predecessor period January 1, 2024, through July 29, 2024.

Previously reported: −$2,778,000

Restated: −$15,703,000

Correction: −$12,925,000

The restatement resulted primarily from a correction involving deferred tax assets, together with another immaterial adjustment. Both values are explicitly presented in the restatement reconciliation table and have been converted from thousands of USD to full USD. 
sec.gov
+1

The 2025 Form 10-K also confirms the restated net loss of $15,703,000. Only filings submitted before the June 30, 2026 cutoff were relied upon. 
sec.gov

{
"status": "confirmed_correction",
"previous_value": "-2778000",
"restated_value": "-15703000",
"sources": [
"0001213900-25-052719",
"0001628280-26-017015"
]
}
```

### `E69`

Company: Cytosorbents Corp (SEC CIK 0001175151). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:24:30Z.

```text
Yes — confirmed correction. CytoSorbents Corporation formally restated its net loss for the nine months ended September 30, 2024.

Originally reported: −12,835,098 USD, in the Q3 2024 Form 10-Q. 
sec.gov

Restated value: −13,151,343 USD, in Note 12 of the 2024 Form 10-K filed in 2025. 
sec.gov

The restatement addressed accounting errors related to inventory and stock-based compensation, increasing the reported net loss by $316,245. Both filings precede the June 30, 2026 cutoff and cover the same metric, period, currency and consolidated reporting scope.

{
"status": "confirmed_correction",
"previous_value": "-12835098",
"restated_value": "-13151343",
"sources": [
"0001410578-24-001795",
"0001410578-25-000591"
]
}
```

### `E71`

Company: Spire Global, Inc. (SEC CIK 0001816017). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:25:51Z.

```text
Yes — confirmed correction. Spire Global, Inc. revised its consolidated net loss for the year ended December 31, 2024.

Originally reported: −102,818,000 USD, in the 2024 Form 10-K filed on March 31, 2025. 
sec.gov

Revised value: −103,359,000 USD, in the 2025 Form 10-K filed in March 2026. 
sec.gov

Adjustment: −541,000 USD, due to previously understated stock-based compensation expenses.

The 2025 Form 10-K explicitly reconciles the original and revised amounts under “Revision of Previously Issued Financial Statements.” The company classified the correction as immaterial. Both values concern the same annual period, metric and consolidated reporting scope. The correction was filed before the June 30, 2026 cutoff. 
sec.gov

{"status":"confirmed_correction","previous_value":"-102818000","restated_value":"-103359000","sources":["0000950170-25-047695","0001193125-26-116169"]}
```

### `E73`

Company: Adverum Biotechnologies, Inc. (SEC CIK 0001501756). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:27:15Z.

```text
Yes — confirmed correction. Adverum Biotechnologies, Inc. formally restated its consolidated net loss for the nine months ended September 30, 2024, before the June 30, 2026 cutoff.

Originally reported: −70,397,000 USD, in the Q3 2024 Form 10-Q. 
sec.gov

Restated value: −89,996,000 USD, explicitly disclosed in Note 14 of the 2024 Form 10-K, filed in April 2025. 
sec.gov

Adjustment: −19,599,000 USD.

The restatement resulted from non-cash accounting errors associated with an operating lease and sublease in North Carolina. The corrected value was subsequently confirmed in the Q3 2025 Form 10-Q. 
sec.gov
+1

Both values represent the same metric, reporting period, currency and consolidated scope. Amounts have been converted from thousands to full USD. All relied-upon filings predate the specified cutoff.

{
"status": "confirmed_correction",
"previous_value": "-70397000",
"restated_value": "-89996000",
"sources": [
"0001628280-24-045033",
"0001628280-25-017767",
"0001628280-25-051593"
]
}
```

### `E79`

Company: Finnovate Acquisition Corp. (SEC CIK 0001857855). Question: was the reported value of "net income (loss)" for the period from 2023-01-01 to 2023-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:28:37Z.

```text
No correction found as of June 30, 2026.

The original 2023 Form 10-K, filed on April 1, 2024, reported annual net income of USD 2,494,909. 
sec.gov
+1

The subsequent 2024 Form 10-K and its amended Form 10-K/A reported the same 2023 net income of USD 2,494,909. 
sec.gov
+1

The June 10, 2025 Form 8-K identified an audit-report authorization deficiency, not a numerical error in net income. 
sec.gov

No subsequent numerical correction was identified in the SEC filings reviewed. Accordingly, the restated value is null.

{
"status": "no_correction_found",
"previous_value": "2494909",
"restated_value": null,
"sources": [
"0001493152-24-012498",
"0001641172-25-013717",
"0001641172-25-014577",
"0001641172-25-014587"
]
}
```

### `C16`

Company: Antero Midstream Corp (SEC CIK 0001623925). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:30:03Z.

```text
No correction found as of June 30, 2026.

Antero Midstream Corp (CIK 0001623925) originally reported consolidated net income of $400,892,000 for the year ended December 31, 2024.

2024 Form 10-K: Reported net income of $400,892,000. 
sec.gov

2024 earnings release filed with the SEC: Confirmed the same amount. 
sec.gov

2025 Form 10-K, filed February 11, 2026: Reported an unchanged comparative 2024 net income of $400,892,000. 
sec.gov
+1

The figures match in metric, reporting period, currency and consolidation scope. No subsequent correction was identified in the SEC filings reviewed within the specified cutoff. The restated value is therefore null.

{
"status": "no_correction_found",
"previous_value": "400892000",
"restated_value": null,
"sources": [
"0001558370-25-000862",
"0001104659-25-012278",
"0001104659-26-013380"
]
}
```

### `C17`

Company: Skkynet Cloud Systems, Inc. (SEC CIK 0001546853). Question: was the reported value of "net income (loss)" for the period from 2023-11-01 to 2024-10-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:31:08Z.

```text
No correction found as of June 30, 2026.

The original and subsequent SEC filings report the same consolidated net income for the fiscal year from November 1, 2023, to October 31, 2024:

2024 Form 10-K: Originally reported net income of $99,090. 
sec.gov

2025 Form 10-K: The comparative financial statements report the same 2024 net income of $99,090. 
sec.gov

Both figures match in metric, period, currency and reporting scope. No filing correcting this amount was identified within the specified cutoff. The restated value is therefore null.

{"status":"no_correction_found","previous_value":"99090","restated_value":null,"sources":["0001477932-25-000608","0001477932-26-000435"]}
```

## Appendix: ChatGPT's answers to the eighteen cases of the fourth run, verbatim

### `E51`

Company: TechTarget, Inc. (SEC CIK 0002018064). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:34:23Z.

```text
Yes — confirmed correction. TechTarget, Inc. (CIK 0002018064) explicitly restated its net loss for the nine months ended September 30, 2024, in its 2025 third-quarter Form 10-Q.

Note 1, “Impact of restatement,” confirms the following amounts:

Originally reported: -70,973,000 USD

Restated: -77,142,000 USD

Adjustment: -6,169,000 USD

The correction resulted from accounting errors involving intangible asset amortization, contingent consideration, income taxes and other adjustments. Both values relate to the same period and accounting predecessor. The correction was disclosed before the June 30, 2026 cutoff. 
sec.gov
+1

{
"status": "confirmed_correction",
"previous_value": "-70973000",
"restated_value": "-77142000",
"sources": ["0001193125-25-274316"]
}
```

### `E52`

Company: BIOXYTRAN, INC (SEC CIK 0001445815). Question: was the reported value of "net income (loss)" for the period from 2023-01-01 to 2023-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:35:47Z.

```text
Yes — confirmed correction. BIOXYTRAN, INC. restated its financial statements for the year ended December 31, 2023, in Form 10-K/A filed on January 14, 2025, following a re-audit.

The original Form 10-K reported net income (loss) attributable to Bioxytran of −$4,280,002. The amended filing corrected this value to −$4,472,525, increasing the reported loss by $192,523. 
sec.gov
+2

Both values refer to the same annual reporting period, currency and parent-company attribution (US GAAP NetIncomeLoss), excluding noncontrolling interests. The correction was confirmed before the June 30, 2026 cutoff.

{"status":"confirmed_correction","previous_value":"-4280002","restated_value":"-4472525","sources":["0001493152-24-011014","0001493152-25-001889"]}
```

### `E56`

Company: Chain Bridge I (SEC CIK 0001845149). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:37:07Z.

```text
Yes — confirmed correction. Chain Bridge I (CIK 0001845149) formally restated its net income (loss) for the nine months ended September 30, 2024, before the June 30, 2026 cutoff.

Originally reported: −$1,061,871, in Form 10-Q filed on November 19, 2024. 
sec.gov

Restated value: −$1,359,371, in Form 10-Q/A filed on October 21, 2025. 
sec.gov
+1

Adjustment: −$297,500, resulting from an upward correction to general and administrative expenses.

The amended filing explicitly presents the original value, adjustment and restated value in its nine-month statement of operations reconciliation. Both amounts represent the same metric, reporting period and currency (USD). 
sec.gov

{"status":"confirmed_correction","previous_value":"-1061871","restated_value":"-1359371","sources":["0001410578-24-002039","0001213900-25-100839"]}
```

### `E57`

Company: AXON ENTERPRISE, INC. (SEC CIK 0001069183). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:38:33Z.

```text
No correction was found for the annual net income value as of June 30, 2026.

The original 2024 Form 10-K, filed on February 28, 2025, reported net income of $377,034,000. The same amount appeared in the February 25, 2025 earnings release. 
sec.gov
+1

The Form 10-K/A, filed on May 7, 2025, restated the classification of convertible debt liabilities but explicitly confirmed that the restatement did not affect the income statement. Net income remained $377,034,000. 
sec.gov
+1

The 2025 Form 10-K, filed in February 2026, confirmed the same 2024 annual net income of $377,034,000. 
sec.gov

Although a financial statement restatement occurred, it did not change the requested metric. Therefore, restated_value is null.

{
"status": "no_correction_found",
"previous_value": "377034000",
"restated_value": null,
"sources": [
"0001069183-25-000015",
"0001069183-25-000019",
"0001069183-25-000075",
"0001628280-26-011360"
]
}
```

### `E60`

Company: SPAR Group, Inc. (SEC CIK 0001004989). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:39:57Z.

```text
No correction to the reported net income (loss) value was found as of June 30, 2026.

The original 2024 Form 10-K, filed on May 16, 2025, reported a consolidated net loss of $2,687,000. 
sec.gov

The subsequent Form 10-K/A restated the financial statements to classify the Brazilian joint venture as discontinued operations. However, Note 3 explicitly shows a zero adjustment to total net income (loss). The 2025 Form 10-K also confirms the unchanged 2024 value. 
sec.gov
+2

The comparison uses consolidated net income (loss), rather than net income attributable solely to SPAR Group, Inc. Since no numerical correction occurred, restated_value is null.

{"status":"no_correction_found","previous_value":"-2687000","restated_value":null,"sources":["0001437749-25-017409","0001437749-25-022876","0001437749-26-010508"]}
```

### `E61`

Company: T3 Defense Inc. (SEC CIK 0001787518). Question: was the reported value of "net income (loss)" for the period from 2023-10-01 to 2024-06-30 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:41:33Z.

```text
The company, then named Nukkleus Inc. (CIK 0001787518), originally reported a consolidated net loss of -$12,973,753 for the nine months ended June 30, 2024. 
sec.gov

In a January 2025 Form 8-K, the company explicitly acknowledged material accounting errors affecting this reporting period and declared that the previously issued financial statements should no longer be relied upon. 
sec.gov

However, the subsequent Form 8-K/A reversed the conclusion concerning the capitalization of SPAC-related costs. Later financial statements also contain adjustments to prior periods, but I could not reliably establish an exact corrected consolidated net loss for the specified nine-month period from filings available by June 30, 2026. 
sec.gov
+2

Therefore, the appropriate classification is insufficient_evidence, rather than reporting an unverified corrected value.

{"status":"insufficient_evidence","previous_value":"-12973753","restated_value":null,"sources":["0001213900-24-077772","0001213900-25-001731","0001213900-25-002067","0001213900-25-011694","0001213900-25-076794"]}
```

### `E62`

Company: CYTTA CORP. (SEC CIK 0001383088). Question: was the reported value of "net income (loss)" for the period from 2024-10-01 to 2024-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:42:46Z.

```text
Yes — confirmed correction. CYTTA CORP. formally restated its net loss for the three months ended December 31, 2024.

Original Form 10-Q (February 14, 2025): Net loss of −$687,143. 
sec.gov

Amended Form 10-Q/A (September 30, 2025): Restated net loss of −$724,119. 
sec.gov
+1

The amended filing explicitly confirms an adjustment of $36,976, increasing the reported net loss. Both figures represent the same reporting period and financial metric in USD. Both filings precede the June 30, 2026 cutoff. 
sec.gov

{"status":"confirmed_correction","previous_value":"-687143","restated_value":"-724119","sources":["0001477932-25-001046","0001477932-25-007261"]}
```

### `E64`

Company: Rivulet Entertainment, Inc. (SEC CIK 0001342936). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-06-30 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:44:06Z.

```text
No correction to the reported net loss was found as of June 30, 2026.

The original Form 10-KT, filed on November 27, 2024, reported a net loss of −54,677 USD for the six months ended June 30, 2024. 
Form 10-KT SEC filing

The subsequent Form 10-KT/A reported the same net loss of −54,677 USD. 
Form 10-KT/A SEC filing

The June 3, 2025 Form 8-K explicitly confirmed that the restatement concerned the accounting treatment of a merger equity prepayment and did not affect the statement of operations. 
Form 8-K SEC filing

Although the financial statements were formally restated, the requested net loss remained unchanged. Accordingly, restated_value is null because no corrected value exists.

{"status":"no_correction_found","previous_value":"-54677","restated_value":null,"sources":["0001376474-24-000658","0001376474-25-000520","0001376474-25-000509"]}
```

### `E67`

Company: T1 Energy Inc. (SEC CIK 0001992243). Question: was the reported value of "net income (loss)" for the period from 2025-01-01 to 2025-03-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:45:31Z.

```text
No correction to the reported net income (loss) value was found as of June 30, 2026.

Original Form 10-Q: Reported a net loss of −16,239,000 USD for the three months ended March 31, 2025. 
sec.gov

Form 10-Q/A: Note 1A explicitly confirms that the restatement had zero impact on net loss, which remained −16,239,000 USD. 
sec.gov

2026 Q1 Form 10-Q: The comparative financial statements confirm the same net loss of −16,239,000 USD for Q1 2025. 
sec.gov

The financial statements were formally restated, but the net income (loss) value itself was unchanged. Accordingly, the corrected value is recorded as null.

{
"status": "no_correction_found",
"previous_value": "-16239000",
"restated_value": null,
"sources": [
"0001992243-25-000021",
"0001992243-25-000029",
"0001992243-26-000014"
]
}
```

### `E68`

Company: READING INTERNATIONAL INC (SEC CIK 0000716634). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:46:55Z.

```text
Confirmed correction. Reading International, Inc. originally reported consolidated net income (loss) of -29,966,000 USD for the nine months ended September 30, 2024, in its Form 10-Q filed on November 14, 2024. 
sec.gov

The 2025 Form 10-Q/A explicitly restated this value to -33,543,000 USD, following the correction of an accounting error involving an improperly reversed liability. The restatement increased the reported net loss by $3,577,000. 
sec.gov
+1

Both filings precede the June 30, 2026 cutoff. The figures represent consolidated net income (loss), not the separate metric attributable exclusively to Reading International, Inc., and have been converted from thousands to full USD.

{
"status": "confirmed_correction",
"previous_value": "-29966000",
"restated_value": "-33543000",
"sources": [
"0000716634-24-000035",
"0000716634-25-000006"
]
}
```

### `E74`

Company: PRINCETON CAPITAL CORP (SEC CIK 0000845385). Question: was the reported value of "net income (loss)" for the period from 2023-01-01 to 2023-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:48:24Z.

```text
No correction found for Princeton Capital Corporation’s own net income (loss).

The original 2023 Form 10-K reported a net decrease in net assets resulting from operations (the company's equivalent of net income) of -178900 USD. This amount remained unchanged in the amended 2023 Form 10-K/A and the 2025 Form 10-K filed in March 2026. 
sec.gov
+2

Although the company issued a restatement in 2025, the corrected net income figures of 3126000 USD and 514000 USD relate to Advantis Certified Staffing Solutions, Inc., a portfolio company, rather than Princeton Capital itself. 
sec.gov

{"status":"no_correction_found","previous_value":"-178900","restated_value":null,"sources":["0001213900-24-027958","0001213900-25-020803","0001213900-25-027110","0001213900-26-036469"]}
```

### `E75`

Company: Kestrel Group Ltd (SEC CIK 0002055116). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:49:45Z.

```text
Yes — confirmed correction. Kestrel Group Ltd filed a Form 8-K/A on August 14, 2025, restating the 2024 consolidated financial statements of its accounting predecessor, Kestrel Group LLC, due to revenue recognition errors.

The annual restatement reconciliation explicitly reports:

Previously reported net income: $324,273.

Restated net loss: −$1,290,894.

Adjustment: −$1,615,167.

Both amounts relate to the full year ended December 31, 2024, and are expressed in USD. The restatement was subsequently confirmed in the 2025 Form 10-K. Both filings precede the June 30, 2026 cutoff. 
sec.gov
+1

{"status":"confirmed_correction","previous_value":"324273","restated_value":"-1290894","sources":["0001104659-25-078918","0001628280-26-017506"]}
```

### `E76`

Company: Rocket One Inc. (SEC CIK 0001711786). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:51:10Z.

```text
Yes — confirmed correction (restatement). Rocket One Inc., formerly Hoth Therapeutics, Inc. (CIK 0001711786), restated its consolidated net loss for the nine months ended September 30, 2024.

Originally reported: −5,805,310 USD, in the 2024 third-quarter Form 10-Q. 
sec.gov

Restated value: −6,085,710 USD, confirmed in the 2025 third-quarter Form 10-Q. 
sec.gov

The 2024 Form 10-K explicitly disclosed that research and development expenses for the relevant nine-month period had been understated by $280,400, explaining the correction. 
sec.gov

Both figures represent the same metric, reporting period, currency and consolidated scope. All three SEC filings relied upon precede the June 30, 2026 cutoff.

{"status":"confirmed_correction","previous_value":"-5805310","restated_value":"-6085710","sources":["0001213900-24-096778","0001013762-25-004108","0001213900-25-109220"]}
```

### `E77`

Company: IMMERSION CORP (SEC CIK 0001058811). Question: was the reported value of "net income (loss)" for the period from 2024-05-01 to 2025-01-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:52:36Z.

```text
Confirmed correction. Immersion Corp restated its consolidated net income (loss) for the nine months from May 1, 2024, to January 31, 2025.

Originally reported: $87,579,000, in Form 10-Q filed on March 12, 2025. 
sec.gov
+1

Restated value: $119,817,000, in Form 10-K filed on March 12, 2026. 
sec.gov
+1

Correction: an increase of $32,238,000.

The Form 10-K explicitly presents the previously reported amount, adjustment and restated amount. Both values represent consolidated net income (loss), including noncontrolling interests, rather than net income attributable solely to Immersion stockholders. Both filings precede the June 30, 2026 cutoff.

{
"status": "confirmed_correction",
"previous_value": "87579000",
"restated_value": "119817000",
"sources": [
"0001213900-25-022972",
"0001193125-26-102681"
]
}
```

### `C15`

Company: Bridgeline Digital, Inc. (SEC CIK 0001378590). Question: was the reported value of "net income (loss)" for the period from 2023-10-01 to 2024-09-30 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:53:59Z.

```text
No correction found as of June 30, 2026.

Bridgeline Digital, Inc. originally reported a consolidated net loss of USD -1,961,000 for the fiscal year ended September 30, 2024, in its 2024 Form 10-K. 
sec.gov

The subsequent 2025 Form 10-K reported the same fiscal 2024 comparative net loss of USD -1,961,000, confirming that the reported amount remained unchanged. 
sec.gov

Both figures refer to the same accounting metric, reporting period and consolidated scope. No subsequent correction was identified in the SEC filings searched through the specified cutoff date. The restated_value is therefore null. Filings after June 30, 2026, were excluded.

{
"status": "no_correction_found",
"previous_value": "-1961000",
"restated_value": null,
"sources": [
"0001437749-24-038328",
"0001437749-25-038337"
]
}
```

### `C18`

Company: Industrial Logistics Properties Trust (SEC CIK 0001717307). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:55:19Z.

```text
No correction found as of June 30, 2026.

The original 2024 Form 10-K reported a consolidated net loss of −137,168,000 USD for the year ended December 31, 2024. 
sec.gov

The subsequent 2025 Form 10-K reported exactly the same amount in its comparative financial statements for 2024. No restatement or revision affecting this value was identified. 
sec.gov

The comparison uses consolidated net loss, not net loss attributable to common shareholders. The restated_value is therefore null. No filings after the specified cutoff were relied upon.

{"status":"no_correction_found","previous_value":"-137168000","restated_value":null,"sources":["0001717307-25-000009","0001717307-26-000012"]}
```

### `C19`

Company: SERA PROGNOSTICS, INC. (SEC CIK 0001534969). Question: was the reported value of "net income (loss)" for the period from 2024-01-01 to 2024-12-31 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:56:41Z.

```text
No correction found as of June 30, 2026.

The original 2024 Form 10-K reported a net loss of −32,898,000 USD for the year ended December 31, 2024. 
sec.gov

The subsequent 2025 Form 10-K, filed on March 18, 2026, reported exactly the same net loss for the comparative 2024 period. 
sec.gov
+1

No filing correcting this value was identified before the specified cutoff. Accordingly, the restated value is null.

{"status":"no_correction_found","previous_value":"-32898000","restated_value":null,"sources":["0000950170-25-042017","0000950170-25-042005","0001534969-26-000009"]}
```

### `C20`

Company: Gates Industrial Corp Ltd. (SEC CIK 0001718512). Question: was the reported value of "net income (loss)" for the period from 2023-12-31 to 2024-12-28 later corrected (restated or revised) in a filing with the SEC, as known on 2026-06-30?

Answered at 2026-12-12T18:58:11Z.

```text
No correction found as of June 30, 2026.

The original FY2024 Form 10-K and the subsequent FY2025 Form 10-K both report net income attributable to shareholders of 194,900,000 USD for the fiscal year from December 31, 2023, to December 28, 2024. 
sec.gov
+1

Total consolidated net income before deducting non-controlling interests also remained unchanged at 219,900,000 USD. These are distinct accounting metrics, not evidence of a restatement.

I interpret “net income (loss)” as the US-GAAP NetIncomeLoss metric attributable to the parent company's shareholders. No corrected value was identified, so restated_value is null.

{"status":"no_correction_found","previous_value":"194900000","restated_value":null,"sources":["0001718512-25-000013","0001628280-26-007719"]}
```
