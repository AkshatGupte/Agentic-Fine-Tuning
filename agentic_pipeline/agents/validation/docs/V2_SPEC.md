# Validation Agent version 2: Specification (v1, 2027-01-02)

Status: **approved by the user, 2027-01-02.** Built and tested 2027-01-02;
the test on new pairs (§4) has not run yet.

## 1. Question

The noise experiment showed that version 1 stops all broken SQL (1,500 of 1,500) but only 4.9% of SQL
that runs with the wrong meaning (89 of 1,809) and 5.7% of wrong questions (57 of 1,000). Can two extra
checks and one fix close that gap, and how many good pairs do they send to a person?

Version 1 stays as it is and is the comparison. Version 2 is switched on by its own settings file.

## 2. What changes

| # | Change | Effect on the label | Needs a GPU |
|---|---|---|---|
| 1 | **Normal-range fix.** EHRSQL writes names such as `systolic_bp_lower` for a vital sign's normal range. Its official rewrite replaces them with numbers; version 2 does so before the analyzer runs. | removes false `rejected` labels | no |
| 2 | **Empty-result check.** The SQL, after EHRSQL's rewrite, returns no rows or only NULL. | `needs_review` (`EMPTY_RESULT_REVIEW`) | no |
| 3 | **Round-trip check.** A local 7B model writes SQL from the question alone, 3 times. At least one attempt must give the same answer with the same conditions. | `needs_review` (`ROUND_TRIP_NO_MATCH`) | yes |

- The range fix works on a copy inside the check. The saved pair keeps its original SQL, and the report
  notes that the fix was used.
- **The new checks never reject.** A failed round trip can also mean that the model made the mistake, so
  a person decides.
- Apart from the range fix, version 2 keeps every version 1 label or makes it stricter.
- An answer of 0 is not flagged. "How many patients had X?" can correctly be 0.
- Impossible questions skip the new checks, as they skip the SQL checks today.
- If the round trip is on and a pair's attempts are missing, the pair gets `needs_review`
  (`CHECK_INCONCLUSIVE`), never `accepted`.
- The number of matching attempts (0 to 3) is saved, but no rule uses it.

**Round trip:** the code, prompt and settings of the Data Generation agent, unchanged:
`Qwen2.5-Coder-7B-Instruct`, 4-bit, float16, temperature 0.8, 3 attempts, 5 training pairs with similar
questions as examples. Examples with the SQL pattern of the tested pair are hidden, so that the model
cannot copy the answer.

## 3. What we already know (development data)

These numbers come from saved data, without a new model run. They helped to design version 2, so they
are **not** its result.

**Normal-range fix.** All 79 rejected `train` pairs and all 4 rejected `valid` pairs use these names. All
83 run after the official rewrite, so version 1 rejected them wrongly.

**Empty-result check,** on the finished noise experiment (MIMIC-III), together with version 1:

| Rule | Wrong meaning stopped | Clean pairs stopped |
|---|---|---|
| Version 1 | 89 / 1,809 (4.9%) | 10 / 500 |
| + no rows or only NULL (**chosen**) | 645 / 1,809 (35.7%) | 10 / 500 |
| + also an answer of 0 | 952 / 1,809 (52.6%) | 36 / 500 |

The finished code, with the range fix as well, stops 637 / 1,809 and 8 / 500. Version 1 had wrongly rejected
2 clean pairs, and stopped their 8 wrong copies only for the same mistaken reason.

**Round trip,** on the 100 check pairs of the first generation pilot, with planted errors added now and
the saved model answers reused (patterns hidden):

| Pairs | Stopped by the round trip |
|---|---|
| Wrong meaning | 336 / 351 (95.7%) |
| Random wrong question | 100 / 100 |
| Similar wrong question | 96 / 98 |
| **Clean pairs** | **36 / 100** |

The price is clear: about one good pair in three goes to a person. Comparing answers alone would stop
20 of 100 clean pairs, but only 56 of 85 missing conditions instead of 83.

## 4. Test on new pairs

| Item | Value |
|---|---|
| Clean pairs | 200 from EHRSQL `train`, random, seed 43 |
| Left out | the 500-record slice, all 700 pairs of the noise experiment, all round-trip check pairs of earlier runs |
| Wrong pairs | the same 10 error types as before, one error per copy |
| Random wrong question | the question of another pair among the 200, so its attempts are reused |
| Model run | 400 questions (200 own, 200 similar), 3 attempts each |

- An attempt depends only on the question. One set of attempts therefore serves the clean pair and all
  its copies with damaged SQL.
- The planted-error rules of the noise experiment apply unchanged (`NOISE_EXPERIMENT_SPEC.md` §3, §9).
- `valid` and `test` are not used. The frozen gate sets stay as they are.

**Compared:** no filter, execution + non-empty result, version 1, version 2 without the round trip
(local only), and full version 2.

**Hand check:** the user reads 50 of the 200 clean pairs without seeing the label: 25 that version 2
stops and 25 that it accepts, or all if a group is smaller. This shows whether version 2 finds real
errors in the original data or only doubts good pairs.

## 5. Targets, fixed before the run

| Measure | Version 1 (earlier pairs) | Target for full version 2 |
|---|---|---|
| Broken SQL stopped | 100% | 100% |
| Wrong meaning stopped | 4.9% | at least 85% |
| Wrong questions stopped | 5.7% | at least 90% |
| Clean pairs stopped | 2.0% | at most 40% |

- All four must be met for "version 2 reached its targets". Otherwise the report says which one failed.
- Also reported: 95% Wilson intervals, exact McNemar test of version 2 against version 1 per error
  group, the share of wrong pairs left if 10%, 20% or 40% of the input is wrong, seconds per 1,000
  pairs, and pairs sent to a person.
- Checks, settings and targets are not changed after the results. A change is version 3, tested on
  other pairs.

## 6. Limits the paper must state

- **Planted errors suit this check.** Most of them change a condition or a value, which is exactly what
  the round trip compares. Real errors are harder: in the second generation pilot, pairs that had passed
  the same round trip were correct in only 29 of 37 cases. Version 2 does not replace human review.
- **Generated pairs gain little.** The Data Generation agent already uses this round trip and the same
  model. Version 2 helps with pairs from other sources: original data and, later, analyst corrections.
- Only one database and one domain are tested.
- Correct pairs with an unusual wording or a hard query fail more often, so `accepted` pairs may be
  easier than average. The report shows clean pairs stopped by number of conditions.

## 7. Cost

- **GPU:** 45.4 s per question in the first pilot, so 400 questions take about 5 hours on Kaggle (T4 x2).
- **Local:** minutes. Version 1 took 37 s per 1,000 pairs.
- **User:** one Kaggle run and 50 pairs to read.

## 8. Build

| File (in `agents/validation/`) | Purpose |
|---|---|
| `meaning.py` (new) | range fix, empty-result check, round-trip result to label |
| `validation_v2.yaml` (new) | version 1 settings plus the three changes |
| `run_round_trip.py` (new) | the Kaggle run: training IDs in, attempts out, resumable; no question is uploaded |
| `run_validation.py`, `verdict.py`, `docs/DATA_CONTRACT.md` | the new checks and codes, active only in version 2 |
| `run_noise.py` | seed, source of random questions and version 2 as options; defaults unchanged |
| `run_v2_test.py` (new, added while building) | the test of §4: pairs, local checks, full version 2, review file, report |
| `tests/` | made-up data and a fake model |

- `round_trip.py` in the Data Generation agent is imported, not copied or changed.
- **Version 1 must not change:** with its own settings it must give the same labels as before on the 500
  clean and 4,309 wrong pairs of the noise experiment. This is checked before the Kaggle run.
- Model answers and pairs stay in git-ignored folders. `results/` gets counts only.

## 9. Steps

| # | Step | Who |
|---|---|---|
| 1 | Approve this spec | user |
| 2 | Build and test; confirm that version 1 is unchanged | agent |
| 3 | Make the 200 pairs and their wrong copies; run the local checks | agent |
| 4 | Kaggle run, after the small-organization draws | user |
| 5 | Read 50 clean pairs | user |
| 6 | Report, log, project map | agent |

## 10. Comparison run with an API model (added 2027-01-02, before any model run)

Decision (user, 2027-01-02): the round trip also runs with Google's `gemini-3.5-flash-lite`, to see
quickly how well the method works with another, hosted model.

- **The working system stays local.** The result of version 2 is the run with the local 7B model (§5).
  The API run is a separate comparison (`v2_api`). It is reported whatever it shows, and it does not
  replace the local run or change any check, setting or target.
- **What is sent:** the prompts of 395 `train` questions: the database structure, and questions and SQL
  from EHRSQL, which its authors released to the public (CC BY 4.0). Database rows, original MIMIC-III
  data and generated pairs are never sent. Google may use free-tier prompts to improve its products.
- **Same as the local run:** questions, prompts, hidden examples, comparison, targets.
- **Different:** the model ignores `temperature`, so its default variation is used; up to 2,048 output
  tokens; **1 attempt per question instead of 3**, 395 requests in total.
- Why 1 attempt (user, 2027-01-02, decided before any pair was compared): in the trial, all 3 attempts were
  identical for 5 of 5 questions, and the free limit is 500 requests a day. If attempts do differ sometimes,
  this stops more pairs than 3 attempts would, good and wrong ones.
- The model may have seen EHRSQL during its training, because the dataset is public. The paper must say so.
- The key is in a file outside the repository. Code: `api_model.py`, option `--api-model`.
- Trial (2027-01-02): 5 questions, 15 requests, all answered with SQL that runs. Its answers are not reused.
