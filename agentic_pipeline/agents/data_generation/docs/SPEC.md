# Data Generation (E1): Specification (v1, approved 2026-12-26)

Status: **approved by the user on 2026-12-26** (all §8 recommendations). Scope approval:
`CLAUDE.md` and `docs/LOG.md`, 2026-12-25.

## 1. What it does

The Data Generation agent writes new training pairs (question, SQL) for the MIMIC-III database.
It writes the SQL first, runs it, and then writes a question that the SQL answers. Teacher
analogy: write the answer key first, then the exam question.

Survey basis (§VI-B.1): "Schema metadata and logs become (question, schema, SQL) examples through
schema-based generation and reverse labeling." We have no SQL logs, so this version uses
schema-based generation only.

Method: the SQL synthesis and question synthesis steps of OmniSQL (Li et al. 2025), written as our
own code. Reference copy: `~/Projects/OmniSQL`, commit `a66d732`; it is read, never run.

**Scope of this spec:** from the database to a file of filtered pairs, plus a pilot report.
Retraining the adapter with these pairs is a separate phase with its own short spec (§7).

## 2. Inputs and outputs

| Input | Used for |
|---|---|
| `mimic_iii.sqlite` | schema, sampled values, running the SQL |
| The 8,459 training records (`ehrsql_retrieval.load_store`) | style examples in the prompts; duplicate check |
| `column_descriptions.yaml` (new, hand-written, names and meanings only) | question prompts; our schema has no column comments |
| `valid` and the 500-question train slice | leakage filter only (§3, step 7) |

`test` is closed and is never read. `run_leakage.py` loads `test`, so this agent calls
`leakage.prepare` and `leakage.compare` directly.

**Output:** `data/generated/<run_name>/`, git-ignored because the pairs contain MIMIC-III values.

- `pairs.jsonl`: the final pairs, in the Validation Agent's input format (`DATA_CONTRACT.md` §1),
  with `role: train`, `split: generated` and `id: generated_<run_name>_<n>`. The `original` field
  keeps the difficulty, style, seed, style-example IDs, explanation, row count and a
  `new_pattern` flag (true if no training record has the same masked SQL).
- `dropped.jsonl` (steps 1–5) and `dropped_filter.jsonl` (steps 6–7): every dropped item with the
  step and reason.
- `review.csv`: a random sample of 50 final pairs for the human reading in §5.
- `summary.json` (steps 1–5) and `summary_filter.json` (steps 6–7): counts per step, settings, model name and revision, seed, file hashes, git
  commit, GPU, time. They hold no questions, SQL or values, so copies may go in `results/`.

## 3. Steps

| # | Step | Where | Source |
|---|---|---|---|
| 1 | Build SQL prompts | Kaggle | OmniSQL, adapted |
| 2 | Model writes one SQL query per prompt, temperature 0.8 | Kaggle | OmniSQL |
| 3 | Filter the SQL | Kaggle | OmniSQL, adapted |
| 4 | Model writes several questions per query, temperature 0.8; keep the most typical | Kaggle | OmniSQL |
| 5 | Round-trip check: does the question lead back to the same answer? | Kaggle | **our addition** |
| 6 | Validation Agent (E2); keep `accepted` only | local | survey |
| 7 | Leakage and duplicate filter | local | M2b rules |

**Step 1, SQL prompt.** Schema, difficulty level, target column count, 0–2 suggested SQLite
functions and a few sampled rows, as in OmniSQL. Our changes:

- The target column count is 1, a setting. All 9,318 `train` queries select exactly one column;
  OmniSQL draws a random number (found in build step 1).
- Three style examples from the training records, each with a different masked pattern.
- An EHRSQL conventions block: `current_time` for "now", `hadm_id` for hospital stays,
  `icustay_id` for ICU stays, nested subqueries instead of `WITH`, lowercase text values. Added
  after the smoke run: "top N" includes ties (`dense_rank`), and only listed columns may be used. Added after the second small run: how to
  write years, months, days and relative periods.
- Difficulty is described with EHRSQL-style features in place of OmniSQL's employee examples.
- The model writes only the query. OmniSQL lets it reason step by step first; that took most of the
  generation time (changed 2026-12-28). The prompt also gives the years the database covers and
  suggests one of them.
- Prompts show SQLite's own time formats (`%Y`, `%J`); tidying turns them back into EHRSQL's `%y` and
  `%j`. The model read `%y` as a 2-digit year (changed 2026-12-29).
- Rows are sampled across each table with a fixed seed. OmniSQL always takes the first two.
- Functions that make no sense in a read-only query (such as `CHANGES`) are left out.
- The `<vital>_lower` / `<vital>_upper` placeholders are not requested. The Validation Agent
  rejects them today, and they appear in 79 of 9,318 `train` queries.

**Step 3, SQL filter, in order.** Keep the last SQL block; one `SELECT` statement; runs within 10 s
through `common/sql/executor.py` after EHRSQL's rewrite (`rewrite_ehrsql_sql`); returns at least one
row, and the result is not only NULL or 0, nor the single number 1 (added 2026-12-28); has the requested number of columns (added after the
smoke run); one query per masked pattern. The SQL is
tidied first: lowercase, one line, no comments or final semicolon (approved 2026-12-26). The stored
SQL is this text before the rewrite, because that is how EHRSQL's own training SQL looks.

OmniSQL keeps empty results and uses a 2 s limit. We drop empty results because the round-trip
check cannot tell two empty answers apart. This also removes some valid "none found" queries. A result of just 1 is dropped because unrelated
queries often share it. The price: 165 of 1,000 random training queries return 1, among them the
yes/no questions with the answer yes, so generated data will hold none of those.

**Step 4, questions.** Five samples per query. A sample counts only if it names every year in the SQL
(added 2026-12-29; true for all 2,352 `train` pairs with a year in the SQL). Six of OmniSQL's nine styles: formal, colloquial,
imperative, interrogative, descriptive, concise. Vague, metaphorical and dialogue are left out
because they add extra knowledge text or several turns, and EHRSQL uses single plain questions. The
prompt includes three real training questions as style examples. The question whose embedding is
closest to the others is kept (`all-mpnet-base-v2`, as in OmniSQL).

**Step 5, round-trip check.** OmniSQL has no check that the chosen question matches its SQL. We show
the model only the question, schema, conventions, required column count and the five training pairs
with the most similar questions (BM25, as in Prompt C), and let it write SQL three times. The pair
passes if at least one attempt returns the same result as the original SQL, using the Stage B
comparison of rows. Row order counts only if the outermost query has an `order by` (changed
2026-12-30; Stage B's rule also counts one inside `dense_rank() over (...)`). Two limits are known:

- It favours questions the model already finds easy.
- A matching result can be a coincidence, and the model can repeat its own mistake.

The pilot measures both error directions before we rely on it (§5).

**Step 6, Validation Agent.** `needs_review` and `rejected` pairs are dropped and counted.

**Step 7, leakage.** A pair is dropped if its question or its SQL (values kept) matches a `valid`
record, a slice record, a training record or an earlier generated pair. Shared patterns with
`valid` are counted, not dropped: 706 of 760 answerable `valid` questions already share a pattern
with the training data.

## 4. Privacy and safety

- Prompts contain database values, so the model runs only on our own Kaggle session, with internet
  used for installing packages and downloading models. No external LLM API is called.
- Generated SQL is untrusted. It runs only through the read-only executor.
- Terminal output, `summary.json`, the LOG and test fixtures hold counts and IDs. A person reviews
  pairs by opening the local file, and pairs are not pasted into an AI chat.

## 5. Pilot first

**Pilot:** 300 SQL prompts through all seven steps (200 until 2026-12-30; the last test gives 8 pairs
per 40 prompts, so 200 would leave fewer than the 50 pairs to read). It reports the pairs left after each step, time
per step, peak GPU memory and the share of new patterns.

Two checks of quality:

1. **Human reading.** The user reads 50 final pairs, or all of them if fewer remain, and marks each
   "question matches SQL": yes or no.
2. **Test of the round-trip check.** Run it on 100 real training pairs (it should pass them) and on
   the same 100 questions with SQL swapped from other records (it should fail them). The examples
   never include the record being tested. The test runs twice: with all examples, and with every
   example of the same SQL pattern hidden, which is the situation of a query with a new pattern. As an extra, reported only, each question is also paired
   with the SQL of its closest question that has another pattern. That swap is harder to catch, and
   some such pairs give the same answer: 14 of 98 do even for perfect SQL.

**Proposed rule for going to the full run, fixed before the pilot:** at least 45 of 50 pairs read as
matching (90%, same share if fewer), and at most 5 of 100 swapped pairs pass. If the check passes
few of the real pairs, it is too strict: report that and decide again before the full run.

## 6. Code and tests

```text
agentic_pipeline/agents/data_generation/
  README.md, requirements.txt, data_generation.yaml, column_descriptions.yaml
  prompts.py        # steps 1, 4, 5: build prompts
  llm.py            # llm_inference(): local Qwen, sampling, batches; the only file that needs torch
  sql_filter.py     # step 3
  questions.py      # step 4: parse answers, pick the most typical
  round_trip.py     # step 5
  run_generation.py # steps 1–5, saves after each step so a stopped session can resume
  run_filter.py     # steps 6–7
  tests/
```

Reused unchanged: `common/sql/`, `common/datasets/ehrsql.py`, `ehrsql_rewrite.py`,
`scorer.compare_results`, `ehrsql_retrieval.load_store`, `generate.load_model_and_tokenizer`,
`validate_records`, `leakage.py`.

Small changes to existing files, approved together with this spec:

- `validation/integrity.py`, its test and `DATA_CONTRACT.md`: accept `source: generated`.
- `.gitignore`: add `data/generated/`.
- `agentic_pipeline/README.md`: update the E1 row.

**Tests** use a small made-up database and a fake model, so they run locally without torch: same
seed gives the same prompts; no slice, `valid` or `test` record becomes a style example; each filter
drops what it should and records the reason; `current_time` queries run after the rewrite; malformed
model answers are handled; round-trip pass and fail; resume gives the same result as one run; leaked
pairs are dropped; `summary.json` contains no question or SQL text.

**Kaggle.** Same notebook shape as earlier runs, T4 ×1, with a smoke run of 5 prompts first. Extra
installs and downloads: `sentence-transformers`, `all-mpnet-base-v2`, and the generator model.
Cells are given in chat.

## 7. Judging E1 (next phase, own spec)

1. Train a new adapter from scratch with the frozen settings on 8,459 records plus the generated
   pairs.
2. Fix its confidence cut-off on the 500-question slice with the Phase 3b method (X = 5%), before
   any `valid` run.
3. Gate it against the incumbent: 535/741 correct, 125 unsafe answers.

**Honest expectation.** `valid` mostly tests patterns the adapter has already practised, so new
patterns may help real use without moving this score. The gate could reject a useful dataset.
Results on the 54 answerable `valid` questions with no shared pattern will be reported separately;
that group is too small for a firm conclusion.

**Training cost, estimated from the last run** (558 steps in 30,227.5 s on a T4, 16 records per step,
2 epochs): about 16 h for the current 8,459 records, plus about 1.9 h per 1,000 added pairs. This
needs more than one session with a resume, as last time.

The survey's comparisons with the base model, prompting and a general fine-tuned model are
evaluation work the team may split later.

## 8. Decisions (option (a) approved for all seven, 2026-12-26)

1. **Generator model.**
   **(a) Qwen2.5-Coder-7B-Instruct in 4-bit (recommended).** It ran on Kaggle in Stage A and scored
   higher than the 1.5B model there (Spider, Prompt B: 72.6% against 59.3%).
   (b) Qwen2.5-Coder-1.5B-Instruct: faster, but it scored 2.1% on EHRSQL `valid` with Prompt B.
   **Added 2026-12-29 (user):** Qwen3.5-9B can be chosen with `--model qwen3.5-9b` (4-bit, thinking
   off, same prompts, seeds and sampling settings) for a 40-prompt comparison.
   **Decided 2026-12-30 (user):** (a) stays. Qwen3.5-9B gave 1 final pair from the 40 prompts, (a) gave 8.
2. **EHRSQL style.**
   **(a) Conventions block plus three training examples per prompt (recommended).**
   (b) OmniSQL's generic prompt: more variety, more clashes with our data.
3. **SQL patterns already in the training data.**
   **(a) Keep one generated query per pattern and flag whether it is new (recommended).**
   (b) Keep new patterns only.
4. **Question-match check.**
   **(a) Round-trip check, tested in the pilot (recommended).**
   (b) No extra check, as in OmniSQL, relying on human reading of a sample.
5. **Amount.**
   **(a) Pilot of 200 prompts, then choose the full amount from the measured pass rate and speed
   (recommended).** (b) Fix a number of final pairs now.
6. **Pilot pass rule.**
   **(a) 45 of 50 pairs match and at most 5 of 100 swapped pairs pass (recommended; these numbers
   are a judgement call).** (b) Other numbers, chosen before the pilot.
7. **Impossible questions.**
   **(a) Leave them out (recommended).** Phase 3b step 2 is postponed, and mixing them in would hide
   which change caused a result. (b) Add `ABSTAIN` examples here.

## 9. Build order (report and wait after each)

1. Settings, column descriptions, prompt builder, tests.
2. SQL filter and question parsing, tests.
3. Model call, round-trip check, `run_generation.py`, tests with a fake model.
4. Validation and leakage filter, tests.
5. Kaggle smoke run and pilot (user runs), then the pilot report.
6. Full run, only if the pilot passes.

## 10. Repair try for failed SQL (approved 2026-12-30; switched off after its test)

**Result (2026-12-30).** 7 of 26 repaired queries passed the SQL filter and none became a final pair;
2 would have with the corrected row-order rule of step 5. Model time rose from 2,414 s to 4,131 s.
First tries give more pairs per hour, so the user chose to switch it off. The code stays, behind
`sql_filter.repair`.

**Why.** In the 40-prompt test with the 7B model (`yield40b`), the SQL filter dropped 27 of 40
queries, and 26 of those held readable SQL. The model never learns what went wrong. This step tells
it once and lets it try again.

**Where.** Between steps 3 and 4, on Kaggle, with the same local model. It is our addition.

1. Run the SQL filter as today.
2. For each dropped query with readable SQL, build a repair prompt: the original SQL prompt, the
   failed query and one sentence on the problem. Repeated patterns, and text that
   SQLite cannot read, are not repaired.
3. The model writes one new query, with the same sampling settings and token limit as step 2.
4. The new query goes through the same SQL filter. If it fails again, it is dropped for good.
5. Queries that passed the first time go first, so a repaired query with the same pattern is the one
   dropped.

| First problem | What the model is told |
|---|---|
| Unknown column or table, syntax error, other error | SQLite's error message |
| Empty, NULL or 0 result | the query finds nothing; use fewer conditions or other listed values |
| Result is only 1 | the answer is too general; ask for a name, a time or another value |
| Wrong number of columns | the number found and the number required |
| Timeout, or more than one statement | what the limit is |

**Privacy.** Error messages and SQL go only to the local model and the git-ignored run folder.
`summary.json` gains counts only: repairs tried and passed per first problem, final pairs that came
from a repair, and repair time.

**Settings and files.** `sql_filter.repair: true` and a `sql_repair` stage in `data_generation.yaml`;
changes in `prompts.py`, `sql_filter.py`, `run_generation.py` and their tests. First-try prompts and
seeds do not change, so the first tries can be compared with `yield40b`. No shared or Stage A/B file
changes.

**Tests (fake model).** Each problem gives the right message; a query is repaired at most once; a
repaired query passes every filter; first-try queries win over repaired ones with the same pattern;
a stopped and resumed run gives the same files; the summary holds no SQL.

**Measuring it.** The same 40 prompts, judged by the guide set on 2026-12-29:

| Final pairs | Next step |
|---|---|
| 12 or more, under 3 min each | pilot |
| 12 or more, slower | work on speed |
| under 12 | stop and bring options |

**Known limits.**

- Up to 26 extra model calls. At `yield40b`'s average of 26.1 s per query that is about 11 min more,
  plus questions and round trips for the queries that are saved.
- `yield40b` already took 2,414 s without repairs, so 12 pairs would take more than 3 min each. The
  likely good outcome is therefore the second row.
- The model may repair an empty result by writing an easier query than its difficulty label says.
  The person reading the pairs in the pilot should watch for this.

## 11. Speed test (approved 2026-12-30)

**What changes.** `model.compute_dtype: float16` makes the 4-bit layers calculate in float16. The
shared loader leaves them at float32, which bitsandbytes warns is slow for a float16 model. `llm.py`
sets it after loading, so the frozen loader does not change.

**Test.** The same 40 prompts, repair off, compared with `yield40b` (2,414 s of model time, 302 s per
final pair). Replies will differ from `yield40b`, because the rounding differs. float16 can also
overflow and produce unusable text, so the pairs are counted as well as the time.

**Result (2026-12-30).** The same 8 final pairs in 981 s of model time, 123 s each. Next is the pilot.

**Guide, proposed before the run:**

| Result | Next step |
|---|---|
| 5 or more final pairs, 3 min or less each | pilot |
| 5 or more final pairs, over 3 min each | faster engine, such as vLLM, or a slower pilot: the user decides |
| under 5 final pairs | look at the replies; go back to float32 if float16 is the cause |

The earlier limit of 12 pairs is dropped: a low pass rate is acceptable if each try is cheap.

## 12. Stricter checks after the first pilot (approved 2027-01-01)

**Why.** The first pilot failed: 30 of 50 pairs were marked as matching, 45 were needed. The user gave
each of the 20 wrong pairs a reason: 13 have a missing or wrong condition, 6 have SQL that nobody would
ask for, 1 asks for something else. The round-trip check compares answers only, and a question without
one of the conditions often leads to the same answer.

**Check 1, same conditions (step 5).** An attempt counts as a match only if it gives the same result
**and** has the same set of conditions as the original SQL. A condition is one part of a `where` or
`having`: its column names, its kind of comparison and its values. Conditions that only hold a subquery,
and join conditions without a value, are left out. A pair still passes with one matching attempt. New
drop reason: `conditions_differ`.

**Check 2, "what follows X" without X (step 3).** EHRSQL has queries that join two lists of events, such
as the drugs given after diagnosis X. The model copies the shape and leaves out X. A query that joins two
subqueries is dropped if neither names a diagnosis, procedure, drug, item or lab test. New drop reason:
`no_named_event`.

**Measured on saved data (no model run):**

| Data | Now | With both checks |
|---|---|---|
| 50 pairs read by the user | 50 kept, 30 correct (60%) | 20 kept, 19 correct (95%) |

| Check 1 on the 100 check records of the pilot | Answer only | Answer and conditions |
|---|---|---|
| Correct pairs accepted: all examples / pattern hidden | 89 / 80 of 100 | 82 / 64 of 100 |
| Random wrong pairs accepted | 0 / 0 of 100 | 0 / 0 of 100 |
| Similar wrong pairs accepted | 10 / 8 of 98 | 3 / 2 of 98 |

Check 2 drops 5 of the 6 pairs with strange SQL. In a sample of 1,500 training queries it drops none,
248 of which join two lists.

**Limits.** The checks were chosen with the same 50 pairs, so 95% is probably too high. Check 1 also
drops 11 of the 30 correct pairs, because the same condition can be written in different ways. It may
favour questions with few conditions; the report counts pairs by number of conditions.

**Files.** `round_trip.py`, `sql_filter.py`, `run_generation.py` and their tests. New option
`--first-prompt`, so that a run can use prompts no earlier run has used. No shared or Stage A/B file
changes.

**Second pilot.** 700 new prompts, numbers 300 to 999, without the GPU test of the check, because the saved
replies above already give its result. Expected from the first pilot: about 52 final pairs, about 5.7 h
of model time. The user reads 50 pairs, or all if fewer remain. **Pass: at least 90% correct** (45 of 50), as
before. The pairs of the first pilot are not used for training.

If the second pilot fails, or if the cost of about 6.5 min per pair is too high, the next idea is a better
question prompt that lists every condition for the model.
