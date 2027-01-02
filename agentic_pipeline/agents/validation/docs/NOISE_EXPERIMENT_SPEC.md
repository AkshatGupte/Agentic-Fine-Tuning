# Noise experiment (survey E2): Specification (v1, 2027-01-01)

Status: **approved by the user, 2027-01-01.** Built; local filters run 2027-01-01. Hand check done
2027-01-01, confidence run (MIMIC-III only, user decision) 2027-01-02. **Complete.**
Details fixed while building, before any real run, are in §9.

## 1. Question

How many wrong question/SQL pairs does the Validation Agent stop, how many good ones does it lose,
and what does that cost, compared with simpler filters?

The survey plans this as E2: "Noise injection comparing no filtering, confidence filtering, and
execution filtering, with manually validated test labels and measured filtering time and cost."

Method: take good pairs, add one known error to each copy, run every filter, count.

## 2. Data

| Set | Source | Pairs |
|---|---|---|
| MIMIC-III | EHRSQL `train` | 500, random, seed 42 |
| Spider | `data/splits/train_sft.json` | 500, random, seed 42 |

- Pairs are drawn **without** looking at their earlier Validation Agent status. The existing
  500-record train slice is not used: it holds accepted pairs only, so it would hide false alarms.
- EHRSQL `test` stays closed. `valid` and Spider `dev_eval` are not used.
- **Hand check:** the user reads 50 clean pairs (25 per set) and marks each correct or wrong. This
  estimates how many "clean" pairs were wrong already; the result is reported beside the main table.

## 3. Errors added

One error per copy. Each type is applied to every pair where it fits.

| # | Error | Example | Group |
|---|---|---|---|
| 1 | Broken syntax | a closing bracket removed | structure |
| 2 | Unknown table | table name misspelled | structure |
| 3 | Unknown column | column name misspelled | structure |
| 4 | Wrong column | another real column of the same table | meaning |
| 5 | Wrong value | another value from the same column | meaning |
| 6 | Missing condition | one `AND` part removed | meaning |
| 7 | Wrong comparison | `>` becomes `<` | meaning |
| 8 | Wrong calculation | `max` becomes `min`; `count` loses `distinct` | meaning |
| 9 | Random wrong question | question of another random pair, same database | pairing |
| 10 | Similar wrong question | most similar question with different SQL, same database | pairing |

- SQL is edited with `sqlglot` (already installed). Clean pairs go through the same rewriting, so
  its formatting cannot give an error away.
- An error that leaves the answer unchanged on this database is kept, because the SQL is still
  wrong, and is also counted separately.
- Feasibility check (2027-01-01; MIMIC-III on the 500-record slice, Spider on a random 500 of
  `train_sft`): rewriting kept the same answer for 500/500 in both sets. Pairs that fit, MIMIC-III /
  Spider: value 469 / 80, `AND` condition 452 / 37, comparison 256 / 80, calculation 287 / 235.
  These are upper limits. Spider's missing-condition group is small, so its range will be wide.

## 4. Filters compared

| Filter | Keeps a pair if |
|---|---|
| None | always |
| Execution | the SQL runs without an error within 10 s |
| Execution + non-empty | it also returns at least one row |
| Confidence | the model finds the SQL likely enough for the question |
| **Validation Agent** | status `accepted`; settings unchanged |

**Confidence:** base `Qwen2.5-Coder-1.5B-Instruct`, 4-bit, Prompt B, mean log-probability of the
given SQL's tokens. The adapter is not used because it was trained on `train`. The cut-off is set per
set on 200 other clean pairs so that 5% of them are dropped, before any noisy pair is scored. This
needs **one short Kaggle GPU run** (scoring only, no text generation). Everything else is local.

## 5. What is reported

1. **Caught:** share of wrong pairs stopped, per error type and group, per set. For the Validation
   Agent, `rejected` and `needs_review` are also shown apart.
2. **False alarms:** share of clean pairs stopped.
3. **What is left:** share of wrong pairs in the kept data if 10%, 20% or 40% of the input is wrong,
   with the error types in equal parts (calculated from 1 and 2).
4. **Cost:** seconds per 1,000 pairs, GPU time, and pairs sent to a person.

Percentages come with counts and 95% Wilson intervals. Validation Agent vs execution: exact McNemar
test per group and set. The round-trip check is not rerun; its pilot numbers may be quoted in the
paper as a separate test on other pairs.

## 6. Expected result and rules

- **Expectation, written before the run:** the structure group is caught almost fully by execution
  alone. Most meaning and pairing errors run normally, so the Validation Agent may miss many of them.
  That would support E1's round-trip check and the human review step.
- The Validation Agent, its settings and the error types are **not changed after seeing results**.
  Any improvement is a new spec and is reported as a second version.
- Added errors are artificial. Real errors may have a different mix; the paper must say so.

## 7. Build

| File (in `agents/validation/`) | Purpose |
|---|---|
| `noise.py` | sampling and the 10 error types |
| `run_noise.py` | `prepare` (noisy data), `filter` (local filters), `report` (tables) |
| `score_confidence.py` | the Kaggle scoring run, resumable |
| `tests/test_noise.py`, `tests/test_run_noise.py` | made-up data and a fake model |

- Reused unchanged: `run_validation.validate_records`, `adapters.py`, `common/sql/executor.py`,
  the EHRSQL rewrite, and the BM25 index for similar questions.
- Noisy data goes to `data/noise/` (must be git-ignored). `results/<date>_noise_experiment.json`
  holds IDs and counts only, never questions, SQL or values.

## 8. Steps

| # | Step | Who |
|---|---|---|
| 1 | Approve this spec | user |
| 2 | Build and test with made-up data | agent |
| 3 | Make the noisy data; run the local filters | agent |
| 4 | Read 50 clean pairs; run the confidence notebook | user |
| 5 | Report, log, result file | agent |

## 9. Details fixed while building (before any real run)

- **EHRSQL rewrite:** the execution filters use EHRSQL's official rewrite, as scorer v2 does. The
  Validation Agent reads the SQL as written, which is how it is used in the project.
- **Formatting check:** the agent also runs on the clean pairs in their original format. `cost.json`
  counts how many get another status, because `sqlglot` writes `a, b` as `a CROSS JOIN b`.
- **Structure errors** must fail to run. A copy that SQLite still accepts is not counted as fitting.
- **Wrong value:** only where a column is compared with `=` to a value, and the column's table is clear.
- **Missing condition:** parts that only join two columns are not removed.
- **Wrong calculation:** `max`/`min` and `avg`/`sum` are swapped, or `count` loses `distinct`.
- **Wrong questions:** the other question's own SQL must give another answer on the same database, so
  that a reworded version of the same question is not counted as wrong. Both types search 50
  candidates.
- **Drawing pairs:** a pair is skipped only if `sqlglot` cannot rewrite its SQL with the same outcome.
  Skipped pairs are counted.
