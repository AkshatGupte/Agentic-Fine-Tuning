# Stage B scorer v2 — EHRSQL's official SQL rewrite before execution (spec v1)

Status: **approved by the user, 2026-12-10**, with §7 points 1–3 as
recommended (defer `test` re-scoring to Phase 7; keep our comparison rule;
re-score the adapter run locally). Decision behind it:
user chose option b2 on 2026-12-10 (adopt EHRSQL's full rewrite).

## 1. Problem (measured locally, read-only, gold SQL only)

EHRSQL's gold SQL is written for the authors' evaluator, which rewrites every
query before running it (`evaluate.py`, `post_process_sql`, read on GitHub
2026-12-10). Our Stage B scorer runs the SQL unchanged, so `current_time`
becomes SQLite's wall-clock time (a date in 2000; the data covers 2100–2105),
`strftime('%y')` gives a 2-digit year, and the vital-range columns do not exist.

| Answerable gold queries | Scorer v1 (today) | With the rewrite |
|---|---|---|
| `valid` (760): fail to run | 4 (the configured gold failures) | 0 |
| `valid`: result empty, NULL or 0 | 455 | 32 |
| `test` (1,198): fail to run | 4 | 0 |
| `test`: result empty, NULL or 0 | 717 | 66 |

Any prediction that also returns nothing scored as correct on those questions,
and the gold results depended on the clock time of the scoring run.

## 2. The rewrite (EHRSQL's steps, in their order)

New module `finetuning/harness/ehrsql_rewrite.py`, function
`rewrite_ehrsql_sql(sql, current_time="2105-12-31 23:59:00")`, written from
EHRSQL's steps with attribution (EHRSQL, CC BY 4.0):

1. lowercase the query;
2. `current_time` → `'2105-12-31 23:59:00'`;
3. if the query has `<name>_lower` and `<name>_upper` for exactly one known
   vital, replace them with its range: temperature 35.5/38.1, sao2 95/100,
   heart rate 60/100, respiration 12/18, systolic bp 90/120, diastolic bp
   60/90, mean bp 60/110 (pattern: name preceded by a space or newline);
4. `''` → `'`, `< =` → `<=`;
5. `%y` → `%Y`, `%j` → `%J`;
6. `'now'` → `'2105-12-31 23:59:00'`.

## 3. Where it applies

- `score_ehrsql_example`: rewrite the gold SQL **and** the predicted SQL
  (EHRSQL does both) before `run_sql`. `ABSTAIN` is checked first and never
  rewritten or run. Read-only execution, single-statement check and the 10 s
  timeout stay as they are.
- Result comparison stays the Stage A/B rule (respect gold `ORDER BY`,
  multiset otherwise, floats to 6 places, `1` = `1.0`).
- `finetuning/configs/ehrsql.yaml`: new `evaluation.scorer_version: 2`; the
  v2 gold-failure lists are empty for both splits (0 failures measured). The
  v1 lists stay in the file, marked v1, for history. EX denominators become
  760 (`valid`) and 1,198 (`test`). **This replaces the frozen "4 gold
  failures per split excluded" setting.**
- Every result JSON records `scorer_version`. `check_ehrsql_gold.py` uses v2.

## 4. Re-scoring existing runs (local, no GPU)

New script `finetuning/harness/rescore_ehrsql.py --predictions <jsonl>
--split <split> --data-root <dir>`: takes `predicted_sql` per `id` from an
existing prediction file, gold SQL from the official split file, scores with
v2, writes a new result JSON and prediction file with `_scorer_v2` in the
name. Originals are never changed. Other fields (`latency_ms`, measurement)
are copied.

Re-scored now: Prompt A `valid`, Prompt B `valid`, then the Gatekeeper is
re-run (Prompt A → B) as a new gate result file. The adapter's `valid` run
(Notebook 2) gets re-scored the same way. Old and new numbers go side by side
in the LOG.

## 5. Not changed here

The gate set (1,103 IDs; the 4 vital questions stay outside it because the
Validation Agent rejected them), Prompt B, generation settings, training data,
the Gatekeeper's rules. The Validation Agent still runs gold SQL unrewritten;
using the same rewrite there is Phase 8 work (its 79 + 4 + 4 `UNKNOWN_COLUMN`
rejections come from step 3).

## 6. Tests

Each rewrite step on small strings (including a two-vital query, which is left
unchanged); `ABSTAIN` untouched; on a tiny database, a `current_time` gold
query returns rows under v2 and an empty prediction no longer matches it; a
`_lower/_upper` gold query runs under v2; re-score of a fake prediction file
keeps IDs, order and extra fields; v1 behaviour reproducible with
`scorer_version: 1` (so old results can be regenerated).

## 7. Open points for the user

1. **`test` re-scoring: defer to Phase 7 (recommended).** The Prompt B test
   file (107/1,194) is re-scored only when the final exam runs, so no `test`
   score is looked at during development.
2. **Keep our comparison rule (recommended).** EHRSQL compares the first 100
   rows as sorted strings and ignores `ORDER BY`; ours is the frozen Stage
   A/B rule. Only the rewrite is adopted.
3. Push the fix before Notebook 2 runs? Either way works: the adapter's
   predictions can be re-scored afterwards. **Recommended: no need to wait;
   re-score locally.**

Estimate after approval: build + tests about 1 hour; re-scoring and the gate
re-run about 15 minutes; LOG entry about 10 minutes.
