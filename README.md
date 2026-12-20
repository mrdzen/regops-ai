# RegOps AI

RegOps AI answers one question from public SEC filings: **did company X correct metric Y for period Z, as known on a
given date? If so, from what value to what value, and which documents show it?** A wrong number is never an
acceptable answer, so when the filings do not settle the question the answer is "not enough evidence".

**Try it: <https://regops.mrdzen.com>.** No sign-up. Open a recorded run ("Open replay") to see how an answer was
reached, or start a live one ("Run live"), which reads SEC EDGAR and calls a language model while you watch.

## An example report

A recorded run: were the accrued liabilities of one company at 2024-09-30 corrected, as known on 2025-04-07?

![A run page: the answer, the trace of steps and the report](docs/images/report.png)

How to read it, top to bottom:

1. **The question and the answer.** The header names the case, says whether this is a recorded replay or a live
   run, and gives the answer as one of six statuses, here `confirmed_correction`. The line under it is the whole
   answer in numbers: the original value, the revised value, the difference, and the filing that revised it.
2. **Trace** (left). The steps the run took. Every run starts with the deterministic pipeline ("Baseline"), which
   compares the reported numbers without any model. "Route" then decides whether a model is needed at all. If it
   is, the agent plans what to read, reads sections of the filings and checks what it found, in up to six cycles.
   Each step below the graph shows what it did and what it had spent by then: tool calls, SEC requests, tokens and
   cost.
3. **Result** (right). The status, and next to it the status of the deterministic pipeline alone. The model can
   never change a number; it can move the status only from "not enough evidence" to "correction confirmed", and
   only by pointing at evidence that the same deterministic rule then accepts.
4. **Values.** Each of the two numbers with its form, filing date and accession number, which links to the
   document on sec.gov, and the XBRL concept it was reported under. "Two independent filings" means the numbers
   come from different documents; a number seen in only one source is not accepted.
5. **Filings and cutoff.** The timeline. Only filings filed on or before the "known as of" date are used, so the
   answer is what an analyst could have known that day.
6. **Cause.** Why the number changed, in the model's words, each claim with the passage it cites. The label says
   how far the claim was checked: `quoted` means the quoted words were found verbatim in the cited passage. It does
   not mean anyone verified that the passage supports the claim.
7. **Limits** (further down the page). What the run could not check, and where the model and the deterministic
   result disagreed.

## How well it works

On the latest blind evaluation (38 cases the system had never seen, eval4) it gave **no wrong answer**, and a
correct one in 20 of 38 cases without a model and 21 of 38 with the agent. The rest are refusals ("not enough
evidence"), not errors. One extra case is not a statistical claim. Tables: `benchmarks/eval4/RESULTS.md`; what they
mean and where the system falls short: `benchmarks/eval4/EVAL4_FINDINGS.md`.

It covers a hand-picked list of metrics and US filers, reads only what is on EDGAR, and is a demonstration, not an
audit tool.

## More

| To | Read |
|---|---|
| Run it locally, run the checks | `docs/DEVELOPMENT.md` |
| See how the demo is hosted and deployed | `docs/DEPLOYMENT.md`, `docs/adr/ADR-002-DEPLOYMENT.md` |
| Understand the product and its rules | `.ai/specs/PRODUCT.md` |
| Read the handbook: SEC filings, the pipeline's rules, the agent's graph | <https://mrdzen.github.io/regops-ai/> (source: `docs/site/`) |
| See why the SEC data is read the way it is | `docs/adr/ADR-001-SEC-DATA-LAYER.md` |
| Work on the code with an AI agent | `AGENTS.md` |

No license has been chosen yet; all rights are reserved until one is.
