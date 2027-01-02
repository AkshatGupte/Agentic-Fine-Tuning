# M2b: Train/Test Leakage Check — Specification (v1, approved 2026-12-25)

Status: **approved by the user on 2026-12-25**, including the §3 rules and the
optional EX split (§5). No overlap had been measured with these rules at
approval. **Done 2026-12-25**; results are in `docs/LOG.md`.

## 1. Goal

Measure how many evaluation questions also appear in the training data, so a
reader can judge how far the reported scores reflect unseen questions.

Survey basis: test examples "stay separate from training and agent-driven
refinement" (Section VI-B item 2, Validation, E2). The survey does not name a
leakage check; this is our way of measuring that separation.

M2b is **report only**: splits, records, statuses and past results stay as they
are, and DATA_CONTRACT needs no new code.

## 2. Input

Record sets:

| Set | Content |
|---|---|
| `train_full` | EHRSQL `train.json`, 9,318 records |
| `train_used` | The 8,459 records the adapter trained on. The Prompt C store is defined from the same IDs, so one set covers both. |
| `valid` | 1,122 records (760 answerable, 362 impossible) |
| `test` | 1,786 records (1,198 answerable, 588 impossible) |
| Spider | `data/splits/train_sft.json` (3,000) and `data/splits/dev_eval.json` (300) |

`train_used` is rebuilt from the recorded ID lists (`dropped_ids` and
`slice_ids` in `results/`) with `load_store`. The training JSONL is not stored
locally, so its checksum cannot be compared here.

Comparisons, each reported separately:

| Comparison | Training side |
|---|---|
| train ↔ valid | `train_used` (main number) and `train_full` |
| train ↔ test | `train_used` (main number) and `train_full` |
| valid ↔ test | none: both are evaluation sets |
| Spider train ↔ dev | `train_sft` |

## 3. Match rules

Records are compared only when they have the same `db_id`.

| Level | Two records match when | Label |
|---|---|---|
| 1 | The normalized question is the same | **Leakage** |
| 2 | The normalized SQL is the same, values kept | **SQL overlap** |
| 3 | The normalized SQL is the same, values masked | **Shared template** (context) |

**Question (level 1):** lowercase; turn each run of whitespace into one space;
trim the ends; remove trailing `.`, `?` and `!`. Everything else is kept.

**SQL (level 2):** split into tokens with `sqlglot`'s SQLite tokenizer and
compare the token lists.

- Keywords, table names and column names are lowercased.
- Spacing, line breaks and a final `;` are ignored.
- Values keep their exact text and case: `'Aspirin'` and `'aspirin'` differ.
- Double-quoted text counts as a value, because Spider writes strings that way
  (628 of 3,000 `train_sft` queries contain double quotes).

**SQL (level 3):** as level 2, with every string and number replaced by `?`.
This also masks time values, so "last month" and "last year" versions of a
query can match.

Different SQL with the same meaning (reordered conditions, renamed aliases)
does not match. The counts are therefore lower bounds on true overlap.

Impossible questions have no SQL, so only level 1 applies to them.

## 4. Output

`results/YYYY-MM-DD_leakage_<source>.json`, never overwritten. For each
comparison and level:

- evaluation records with at least one match, as `count / total`. Level 1 uses
  all records, also split into answerable and impossible; levels 2 and 3 use
  answerable records. For valid ↔ test, both sides are counted;
- for level 1, how many matches have different level 2 SQL: the same question
  with two different reference queries;
- the matching ID pairs for levels 1 and 2. Level 3 gets counts only, since its
  pair list could be very large.

The file also holds the input paths with SHA-256 hashes, the rule version, the
git commit and the date. It stores IDs and counts, with no question text, SQL or
database rows.

Levels are counted independently, so one record can appear in several.

## 5. Optional: EX on overlapping and other questions

Uses `train_used` and existing prediction files for `valid` and `test`. For
levels 1 and 2, it reports EX (`correct / N`) on answerable questions with a
match and on those without, for four setups: Prompt B, adapter, Prompt C, and
adapter + confidence cut-off (the incumbent).

- Prompt B saw no training examples from us, so it is the baseline: if its EX is
  also higher on matching questions, those questions are partly just easier.
- The result is descriptive. It cannot prove that overlap caused a difference.
- Groups under 30 questions are marked as too small to interpret.
- `test` numbers are for reporting only. They never feed the gate, a threshold
  or a model choice.

## 6. Reuse and new code

| Need | Reused |
|---|---|
| Load records | `adapters.load_spider`, `adapters.load_ehrsql` |
| Rebuild `train_used` | `finetuning/harness/ehrsql_retrieval.py` (`load_store`) |
| SQL tokens | `sqlglot`, already installed in `.venv-validation` with the analyzer |
| Correct / wrong per question | the `correct` field in `results/predictions/*.jsonl` |

New files, all in `agentic_pipeline/agents/validation/`:

- `leakage.py`: normalization, matching and counting (pure functions)
- `run_leakage.py`: command line and report file
- `run_leakage_ex.py`: the EX split (§5) and its report file
- `tests/test_leakage.py`, `tests/test_run_leakage.py`,
  `tests/test_run_leakage_ex.py`

## 7. Tests

Small made-up records only:

1. Questions differing in case, spacing or end punctuation match; a different
   patient number does not.
2. SQL differing in keyword case, spacing or a final `;` matches at level 2; a
   different value or value case matches only at level 3.
3. Double-quoted strings are kept at level 2 and masked at level 3.
4. The same text under a different `db_id` does not match.
5. Impossible questions are counted at level 1 and left out of levels 2 and 3.
6. Several matches for one evaluation record count once.
7. SQL that cannot be tokenized is listed in the report and does not stop the run.
8. Inputs are unchanged, and an existing report is never overwritten.

## 8. Done when

- [x] All tests pass, including the existing validation tests.
- [x] `train_used` has exactly 8,459 records.
- [x] Reports exist for EHRSQL and Spider, with every comparison in §2.
- [x] A person has read a sample of level 1 and level 2 matches and confirmed
      that the rules behave as intended.
- [x] Results are in `docs/LOG.md`, and M2b is ticked in
      `docs/FEATURES_AND_TASKS.md`.

Build steps, with a report and a wait after each: (1) `leakage.py` and its
tests; (2) `run_leakage.py` and the real runs; (3) the optional EX split;
(4) the LOG entry.

## 9. Decision (approved 2026-12-25)

The optional EX split (§5) is included. The prediction files already exist, and
it shows whether overlap goes along with higher scores.
