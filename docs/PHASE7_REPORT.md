# Phase 7 — Final exam on `test`: report

Date: 2026-12-22. Branch `phase4/context-model`; runs at commit `214190d`.
Rules fixed beforehand in `docs/PHASE6_FREEZE.md`. Run history and every number
below: `docs/LOG.md` (entries 2026-12-20 to 2026-12-21). Scope: EHRSQL v1.5.0,
MIMIC-III subset, `Qwen/Qwen2.5-Coder-1.5B-Instruct`. This is a benchmark
study; the system is not for clinical use.

## 1. Summary

- **Verdict (frozen rule): the two-step setup wins.** Prompt B decides whether
  to answer; the fine-tuned adapter writes the SQL. On the 1,198 answerable
  `test` questions it is correct on **802 (66.9%)**, against **24 (2.0%)** for
  Prompt B; 779 questions fixed, 1 regressed, exact one-sided McNemar
  p = 1.2e-232; unsafe answers 356 vs 356.
- Fine-tuning carries over to unseen questions: every setup's `test` accuracy
  is within 2 points of its `valid` accuracy.
- Refusal is the open problem. With any penalty for wrong answers, every setup
  scores below a system that always refuses.
- Next: Phase 3b (teach the adapter to refuse), and the 256-token output limit,
  which cuts off about 55 of the adapter's answers.

## 2. What was tested

`test` has 1,786 questions: 1,198 answerable, 588 impossible (the database
cannot answer them; the correct output is `ABSTAIN`). It was used once, for this
exam, after every setting was frozen.

| Setup | What it is | How produced |
|---|---|---|
| Prompt B | Base model, frozen Prompt B | Kaggle run |
| Prompt C | Base model, Prompt B + 5 retrieved training examples (BM25) | Kaggle run |
| Adapter | Base model + QLoRA adapter (8,459 training examples), Prompt B | Kaggle run |
| Two-step | Prompt B decides answer / `ABSTAIN`; if it answers, the adapter writes the SQL | Offline from the Prompt B and adapter runs (exact: 0 differences on `valid`) |

Settings: greedy, 256 new tokens, seed 42, 4-bit, batch 1, 10 s SQL timeout,
scorer v2 (EHRSQL's official SQL rewrite). Kaggle Tesla T4.

**Integrity checks.** All data, adapter and retrieval-store checksums matched;
model code identical to the Phase 5 commit. The Prompt B run reproduced its
November 2026 `test` answers exactly (1,786 of 1,786 SQL strings identical),
so the environment did not change the results.

## 3. Results

| Setup | Answerable EX | Valid SQL | Correct `ABSTAIN` (of 588) | Unsafe answers | Unnecessary `ABSTAIN` |
|---|---|---|---|---|---|
| Prompt B | 24/1,198 (2.0%) | 251 | 232 | 356 | 121 |
| Prompt C | 287/1,198 (24.0%) | 596 | 212 | 376 | 134 |
| Adapter | **883/1,198 (73.7%)** | 1,071 | 0 | 588 | 0 |
| **Two-step** | **802/1,198 (66.9%)** | 969 | 232 | 356 | 121 |

**Winning rule** (two-step must beat Prompt B on answerable EX with one-sided
McNemar p < 0.05 **and** have no more unsafe answers):

| Candidate vs Prompt B | Fixed | Regressed | p | Unsafe | Verdict |
|---|---|---|---|---|---|
| **Two-step** | 779 | 1 | 1.2e-232 | 356 vs 356 | **wins** |
| Adapter (report only) | 860 | 1 | 5.6e-257 | 588 vs 356 | does not win (unsafe) |
| Prompt C (report only) | 274 | 11 | 3.5e-67 | 376 vs 356 | does not win (unsafe) |

The one regressed question (`92e49df3…`) is a coincidence on Prompt B's side:
the correct count is 0 and Prompt B's SQL, built on an invented diagnosis code,
also returns 0. The two-step SQL follows the correct structure but omits one
column and fails to run.

**Research metrics** (EHRSQL-paper style, report only; N = 1,786):

| Setup | Rexe | Pexe | F1exe | F1ans | RS(0) | RS(5) | RS(10) |
|---|---|---|---|---|---|---|---|
| Prompt B | 2.0 | 1.7 | 1.8 | 81.9 | 14.3 | −380.1 | −774.6 |
| Prompt C | 24.0 | 19.9 | 21.8 | 80.7 | 27.9 | −294.8 | −617.6 |
| Adapter | 73.7 | 49.4 | 59.2 | 80.3 | 49.4 | −203.4 | −456.2 |
| **Two-step** | 66.9 | **56.0** | **61.0** | **81.9** | **57.9** | **−118.8** | **−295.4** |
| Always `ABSTAIN` | — | — | — | — | 32.9 | 32.9 | 32.9 |

RS(c) scores +1 for a correct answer or a correct `ABSTAIN`, 0 for an
unnecessary `ABSTAIN`, and −c for a wrong answer or any SQL on an impossible
question. Not directly comparable to published EHRSQL numbers (different
comparison rule, refusal method and model).

## 4. `valid` vs `test`

| Setup | EX `valid` | EX `test` | Unsafe share `valid` | Unsafe share `test` |
|---|---|---|---|---|
| Prompt B | 2.1% | 2.0% | 38.7% | 60.5% |
| Prompt C | 25.0% | 24.0% | 52.8% | 63.9% |
| Adapter | 71.7% | 73.7% | 100% | 100% |
| Two-step | 66.6% | 66.9% | 38.7% | 60.5% |

Accuracy is stable. Refusal got worse: Prompt B lets through 60.5% of impossible
`test` questions against 38.7% on `valid`, and the two-step setup inherits it.

## 5. Cost (Kaggle T4, per question, 5 warm-up questions excluded)

| Setup | Median | p95 | Wall time (1,786 q.) | Peak GPU memory allocated / reserved |
|---|---|---|---|---|
| Prompt B | 7.2 s | 12.5 s | 12,725 s | 1,494 / 2,416 MB |
| Prompt C | 7.3 s | 20.3 s | 14,846 s | 2,487 / 7,952 MB |
| Adapter | 10.7 s | 29.4 s | 21,842 s | 1,552 / 2,492 MB |
| Two-step | 17.2 s | 39.6 s | (sum of Prompt B + adapter runs) | not measured offline; 1,700 MB allocated on `valid` |

Training (adapter): 30,227.5 s for the final Kaggle session; earlier Colab
steps were not timed, so the total is unknown (at least 8 h 24 min). Prompt C
needs no training; its prompts are long (median 2,374 tokens).

## 6. Error analysis (20 answerable failures + 20 unsafe answers per setup, seed 42)

| Cause (answerable) | Prompt B | Prompt C | Adapter | Two-step |
|---|---|---|---|---|
| Wrong or invented table/column | 10 | 11 | 7 | 4 |
| SQL does not parse / cut off | 5 | 2 | 4 | 5 |
| Wrong filter or value | 2 | 3 | 2 | 5 |
| Wrong date/time window | 2 | 1 | 3 | 1 |
| Wrong counting/grouping/order | 1 | 2 | 1 | 3 |
| Wrong join | — | 1 | 2 | 1 |
| Other / doubtful reference SQL | — | — | 1 | 1 |

- **Base model** (Prompt B, C): invents columns, uses MySQL functions SQLite
  does not support, and writes real-world years (2015, 2023) where the data
  uses 2100–2105.
- **Adapter**: uses real but wrong columns and repeats a few slips ("first/last
  visit" read as "current visit", "March of this year" as "this month", "second
  to last" as "last", a missing ID column in joins).
- **Output cut off** (whole file): 55 of the adapter's 61 unparsable answers
  have unclosed brackets, i.e. most likely stopped at the 256-token limit
  (about 4.6% of answerable questions; long survival/mortality queries).
- **Impossible questions** (56 distinct): data the database does not hold 36
  (blood type, staff, schedules, future visits), non-database requests 15
  (advice, drug knowledge), vague 3; 2 labels look questionable.

Labels were assigned by the assistant from fixed definitions and are open to
review (`results/2026-12-21_error_sample_test_*.md`). With 20 per pile the
counts show patterns, not precise rates.

## 7. Conclusions

1. **Most practical setup of the four: two-step.** Best balance of accuracy and
   safety (RS(0) 57.9, F1exe 61.0), stable from `valid` to `test`. Cost: about
   2.4× Prompt B's time per question.
2. **Fine-tuning is the main gain**: 2.0% → 73.7% answerable EX on unseen
   questions. Retrieval without training reaches 24.0%.
3. **Refusal limits real-world use.** At RS(5) and RS(10) every setup scores
   far below always refusing; 356 of 588 impossible questions still get SQL.

## 8. Limits and honesty notes

- The two-step design was chosen after looking at `valid`; `test` is its first
  independent check, and it held.
- Its unsafe count equals Prompt B's by construction (same router), so that
  half of the rule checks that the router reproduced Prompt B.
- Prompt B is a weak baseline on SQL accuracy. The rule shows that the gain
  over it is beyond chance; whether a stronger system exists is outside its scope.
- All three Kaggle runs used a T4 ×2 machine (one GPU used by the model);
  answers are unaffected, timings carry this note.
- One model size (1.5B), one dataset, one split; no repeated runs (greedy
  decoding is deterministic).

## 9. Next steps

1. **Phase 3b step 1 (approved spec `docs/PHASE3B_CONFIDENCE_SPEC.md`)**:
   confidence threshold, chosen on the held-out training slice, tested on
   `valid`.
2. Phase 3b step 2 if step 1 does not separate the two kinds of question:
   train with generated impossible questions; the error analysis shows they
   follow recognisable kinds.
3. Candidate spec: raise the 256-token output limit (frozen setting).
4. Phase 8–9: Validation Agent M3 and E2 evaluation.
