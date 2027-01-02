# Validation Agent — Data Contract (v2, 2026-12-06)

Input and output format of the Validation Agent. Dataset adapters convert
Spider, EHRSQL, and (later) analyst-corrected examples into the input format, so
validation logic is shared across datasets.

## 1. Input record

```json
{
  "id": "ehrsql_valid_3cbeeac1a4b9e51d407aab16",
  "question": "How many patients were admitted last year?",
  "sql": "SELECT COUNT(DISTINCT admissions.subject_id) FROM admissions WHERE ...",
  "db_id": "mimic_iii",
  "is_impossible": false,
  "role": "test",
  "source": "ehrsql",
  "split": "valid",
  "original": { "...": "the untouched source record" }
}
```

| Field | Type | Required | Meaning |
|---|---|---|---|
| `id` | string | yes | Stable ID, unique within a run. Prefixed with source and split. |
| `question` | string | yes | Natural-language question. |
| `sql` | string or null | yes | Reference SQL. `null` only when `is_impossible` is true. |
| `db_id` | string | yes | SQLite database at `<db_root>/<db_id>/<db_id>.sqlite`. |
| `is_impossible` | bool | yes | True for questions the database cannot answer (EHRSQL). Always false for Spider. |
| `role` | `train` or `test` | yes | How the example will be used. See section 4. |
| `source` | string | yes | `spider`, `ehrsql`, `analyst_correction`, or `generated` (Data Generation agent, E1; added 2026-12-26). |
| `split` | string | yes | Source split name, e.g. `train`, `dev`, `valid`, `test`. |
| `original` | object | yes | The source record, unchanged, kept for auditing. |

Dialect is SQLite for all current datasets. The schema is **not** copied into
each record; it is read from the SQLite file (`common/sql/schema.py`).

## 2. Output record

One per input record, in the same order.

```json
{
  "id": "ehrsql_valid_3cbeeac1a4b9e51d407aab16",
  "status": "rejected",
  "role": "test",
  "source": "ehrsql",
  "checks": {
    "integrity":   {"status": "passed", "errors": [], "warnings": [], "duration_ms": 0.1},
    "database":    {"status": "passed", "errors": [], "warnings": [], "duration_ms": 2.0},
    "sql_parse":   {"status": "passed", "errors": [], "warnings": [], "duration_ms": 1.2},
    "antipattern": {"status": "passed", "errors": [], "warnings": [], "duration_ms": 3.4},
    "consistency": {"status": "passed", "errors": [], "warnings": [], "duration_ms": 9.8},
    "execution":   {"status": "failed",
                    "errors": [{"code": "UNKNOWN_COLUMN", "message": "no such column: T1.x"}],
                    "warnings": [], "duration_ms": 0.4}
  },
  "errors":   [{"code": "UNKNOWN_COLUMN", "message": "no such column: T1.x"}],
  "warnings": [],
  "record": { "...": "the input record, unchanged" }
}
```

- Check `status` is one of `passed`, `failed`, `warning`, `review`,
  `not_applicable` (e.g. SQL checks for impossible questions), or `skipped`
  (an earlier check failed).
- `errors` and `warnings` at the top level collect those of all checks.
- `duration_ms` per check supports the survey's E2 comparison of filtering cost.

A run also writes `summary.json`: counts by `status`, by `role`, by `source`,
and by error/warning code, plus total and per-check time.

## 3. Statuses and rules

| Status | Meaning |
|---|---|
| `accepted` | All mandatory checks passed. Warnings may be present. |
| `rejected` | A deterministic check failed (error code present). |
| `needs_review` | A check was inconclusive, or raised a semantic doubt. A person decides. |

Rules:

- Never discard or modify the input record. Never repair reference SQL.
- Execution success is **not** proof of correctness. Semantic doubts lead to
  `needs_review`, never to automatic acceptance or repair.
- Impossible questions (`is_impossible: true`) are checked for integrity only;
  SQL checks are `not_applicable`. A missing SQL is correct for them.
- For `source: analyst_correction`, an example that would be `rejected` becomes
  `needs_review`: analyst labels are trusted, so failures go back to a person.

## 4. Roles: training vs test

| Source | Split | Role |
|---|---|---|
| Spider | `train_spider.json`, `data/splits/train_sft.json` | `train` |
| Spider | `dev.json`, `data/splits/dev_eval.json` | `test` |
| EHRSQL | `train` | `train` |
| EHRSQL | `valid`, `test` | `test` |
| Data Generation agent (E1) | `generated` | `train` |

Both roles receive the same checks. Only `accepted` **train** examples may feed
fine-tuning. **Test** results are reported only: they are never used for
training, label repair, or agent-driven refinement.

## 5. Error and warning codes

Codes are stable; downstream code must use codes, not messages.

| Code | Check | Effect |
|---|---|---|
| `MISSING_FIELD` | integrity | rejected |
| `INVALID_FIELD_TYPE` | integrity | rejected |
| `EMPTY_QUESTION` | integrity | rejected |
| `DUPLICATE_ID` | integrity | rejected |
| `ANSWERABLE_MISSING_SQL` | integrity | rejected |
| `IMPOSSIBLE_HAS_SQL` | integrity | needs_review |
| `MULTIPLE_STATEMENTS` | integrity | rejected |
| `UNSUPPORTED_SQL_STATEMENT` | integrity / execution | rejected (not SELECT/WITH) |
| `DB_MISSING` | database | rejected |
| `DB_EMPTY` | database | rejected |
| `SQL_PARSE_ERROR` | sql_parse / execution | rejected |
| `UNKNOWN_TABLE` | execution | rejected |
| `UNKNOWN_COLUMN` | execution | rejected |
| `AMBIGUOUS_COLUMN` | execution | rejected |
| `EXECUTION_ERROR` | execution | rejected |
| `EXECUTION_TIMEOUT` | execution | needs_review |
| `ANTIPATTERN_DEFECT` | antipattern | needs_review (defect classes A–C; except patterns listed in `runner.antipattern_warning_patterns`, see below) |
| `CONSISTENCY_CONTRADICTION` | consistency | needs_review |
| `CHECK_INCONCLUSIVE` | any | needs_review (a check itself errored) |
| `EMPTY_RESULT` | execution | warning |
| `NONDETERMINISTIC_RESULT` | execution | warning (ties at a LIMIT) |
| `ANTIPATTERN_REMARK` | antipattern | warning (also listed defect patterns) |
| `CONSISTENCY_UNRESOLVED` | consistency | warning (confirmed 2026-12-08) |
| `SCHEMA_DATABASE_ISSUE` | database | warning (database-level, e.g. FK type mismatch) |
| `EMPTY_RESULT_REVIEW` | empty_result (version 2) | needs_review (no rows or only NULL) |
| `ROUND_TRIP_NO_MATCH` | round_trip (version 2) | needs_review |
| `NORMAL_RANGES_REPLACED` | empty_result (version 2) | warning (names such as `systolic_bp_lower` were replaced by numbers in the checked copy) |

Version 2 (`validation_v2.yaml`, `V2_SPEC.md`, approved 2027-01-02) adds the checks `empty_result` and
`round_trip` to `checks` of answerable records. `round_trip` also has `matches`: how many of the model's
attempts match (0 to 3), or null without attempts. Both are `skipped` if the SQL failed or timed out. With
`validation.yaml` (version 1) the output has neither check.

Decisions of 2026-12-08 (`docs/LOG.md`), from the M1 step 4 runs:

- `CONSISTENCY_UNRESOLVED` stays a warning: it fires on 54.7% of answerable
  EHRSQL `valid` records (6.0% of Spider `dev_eval`), mostly because the
  dataset gives no reference date for phrases like "last year".
- Antipattern defects whose pattern is listed in
  `runner.antipattern_warning_patterns` (`validation.yaml`) are reported as
  `ANTIPATTERN_REMARK` warnings, with "lowered to warning" in the message.
  The list holds `scalar_subquery_cardinality`: 187 of 760 answerable EHRSQL
  `valid` records were flagged, and 186 of their subqueries return at most
  one row on the real database.

Unknown tables and columns are detected by executing against SQLite (the
authority for its own schema), not by a separate static resolver.

## 6. Mapping to the dataset analyzer

The adapters pass `id`, `question`, `sql`, `db_id` to the analyzer's
`alias_mapper`; every other field is preserved in the analyzer item's
`metadata`. The verdict step reads each analyzer step from
`metadata.analysisSteps` and its metrics files, and maps them to the checks
above. Impossible questions are not sent to the analyzer.
