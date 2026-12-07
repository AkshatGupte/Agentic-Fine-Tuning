# Validation Agent Handoff (2026-12-06)

Start here when continuing Validation Agent development. Everything needed to
begin **build step 2** is in this file and the files it links. Research,
approach selection, the data contract, and environment setup are done and
approved by the user. Do not reopen them unless the user asks.

Stage A history is in `docs/LOG.md` and `docs/TASKS.md`; the project overview is `docs/PROJECT_OVERVIEW.md`.

## 0. First actions in the new session

1. Read, in order: `CLAUDE.md`, this file,
   `agentic_pipeline/README.md` (system map and folder rules),
   `agentic_pipeline/agents/validation/README.md`,
   `agentic_pipeline/agents/validation/docs/DATA_CONTRACT.md`,
   `agentic_pipeline/agents/validation/docs/PLAN.md`,
   `agentic_pipeline/docs/DEVELOPMENT_WORKFLOW.md`.
2. Check state: `git branch --show-current` (expect `feature/validation-agent`)
   and `git status` (expect a clean working tree; the files in section 2 are
   committed).
3. Check the environment: `.venv-validation/bin/text2sql --help` runs, and
   `~/nltk_data/corpora/wordnet.zip` exists.
4. Start **build step 2** (section 5). The user approved the layout and the
   contract; no further approval is needed to start writing step 2 code.
5. After step 2 is done and tested, **stop and report** before step 3
   (project rule: one step at a time).

The user has ADHD and may have the `/i-have-adhd` output style on: lead with
the next action, number steps, restate progress ("step 2 of 4 done"), give
concrete time estimates, end with one next action. The user uses the **fish**
shell; give fish-compatible commands.

## 1. What this is

The Validation component (E2) of the team's survey *An Agentic Framework for
Automated, Per-Organization Fine-Tuning of Small Language Models for
Text-to-SQL: A Survey and Proposal*. The survey proposes it; nothing from the
survey has been implemented or evaluated before this work. Never call this
work "Stage B" (that means the EHRSQL fine-tuning experiments).

Survey requirements that shape the design:

- Checks cover execution, consistency, and whether examples make sense,
  supported by analyst-corrected labels.
- Accepted examples feed training; test examples get the same validation but
  stay out of training and agent-driven refinement.
- Execution success is not proof of correctness; reference labels can be wrong
  (Qin et al. 2022; Jin et al. 2026: 52.8% BIRD, 66.1% Spider 2.0-Snow
  annotation errors).
- Evaluation E2 will compare no filtering, confidence filtering, and execution
  filtering with noise injection, measuring time and cost, so output keeps
  per-check results and `duration_ms`.

## 2. Repository state

Branch `feature/validation-agent`. All files below are **committed** on this
branch (commit "Validation agent: approach, data contract, folder structure,
handoff", 2026-12-06), **not pushed**. Ask the user before pushing.

| Path | State | Content |
|---|---|---|
| `CLAUDE.md` | new | Project rules for Claude Code; validation scope and decisions |
| `handoff/VALIDATION_HANDOFF.md` | new | This file |
| `agentic_pipeline/README.md` | new | System map: survey loop, which agent lives where, folder rules |
| `agentic_pipeline/docs/DEVELOPMENT_WORKFLOW.md` | new | Shared: Git and branches per agent, venv per agent (fish), tests, safety |
| `agentic_pipeline/agents/validation/README.md` | new | What the Validation Agent does, file list with status, setup |
| `agentic_pipeline/agents/validation/docs/DATA_CONTRACT.md` | new (v2) | Input/output format, statuses, roles, error codes. **Authoritative.** |
| `agentic_pipeline/agents/validation/docs/PLAN.md` | new (v2) | Approach, layout, milestones M1–M3 |
| `agentic_pipeline/agents/validation/requirements.txt` | new | Pinned analyzer commit + pytest |
| `.gitignore` | modified | Adds `.venv-*/` (one venv per agent), `.ruff_cache/`, `.coverage`, `htmlcov/`, `.env.*`, `!.env.example`, `validation_reports/` |
| `docs/LOG.md` | modified | Entry "2026-12-06 \| Validation Agent \| Approach selected …" |
| `walkthrough-validation-architecture.html` | new (2026-12-07) | Interactive diagram of the current architecture, with input and output per step (replaces the 6 Dec layout diagram) |
| `.venv-validation/` | new, ignored | Python 3.11.18 venv with the analyzer installed |

Earlier clean-up (user-approved): removed `validation-agent-starter.zip` and the
starter pack's empty folders; moved the starter docs into the agent folder
(`VALIDATION_AGENT_PLAN.md` became `docs/PLAN.md`) and
`requirements-validation.txt` became `agents/validation/requirements.txt`.

**Folder rules** (from `agentic_pipeline/README.md`): one agent per folder
`agentic_pipeline/agents/<component>/` holding its README, docs, requirements,
yaml, code, and tests; shared code in `agentic_pipeline/common/` only when a
second agent needs it; root `harness/`, `data/`, `train/`, `configs/`, `docs/`
(Stage A/B) are reused, never changed. Do not create folders for other agents.

Stage A and Stage B code, configs, splits, results, and docs are unchanged
(except the appended LOG entry). Keep it that way.

## 3. Approved decisions

1. **Approach:** Text2SQL Dataset Analyzer
   (`github.com/vsabadosh/text2sql-dataset-analyzer`, Apache-2.0, package
   `text2sql-pipeline`, module `text2sql_pipeline`) pinned at commit
   `f6ff1cc96905adf190efacf42c3319afcdb62300`, used **as a library**. Do not
   fork or vendor it. Our code is a thin layer in `agentic_pipeline/agents/validation/`.
2. **SQLDriller** (SJTU-IPADS, SIGMOD '25): not adopted now (needs Docker,
   Java, paid OpenAI calls, 10–15 h runs, Spider/BIRD/Beaver only). Later (M2),
   use only its published corrected Spider labels
   (`data/spider/opt/dev_fix.json`: 247 of 1,034 dev items with
   `original`/`fixed`/`note`).
3. **Consistency:** start with the analyzer's deterministic question–SQL rules.
4. **LLMs:** only where a method cited by the survey or the selected
   implementation uses one; review signal only; never send database rows or
   MIMIC-III data to external APIs. Not part of M1.
5. **Contract rules** (all approved, including these):
   - impossible question that has SQL → `needs_review` (`IMPOSSIBLE_HAS_SQL`);
   - empty result → warning (`EMPTY_RESULT`);
   - timeout → `needs_review` (`EXECUTION_TIMEOUT`);
   - `source: analyst_correction`: would-be `rejected` → `needs_review`;
   - unknown tables/columns are detected by SQLite execution errors, not a
     separate static resolver.

## 4. Layout (approved)

```text
agentic_pipeline/
  __init__.py                # add (empty)
  README.md                  # exists: system map
  docs/DEVELOPMENT_WORKFLOW.md   # exists
  agents/
    __init__.py              # add (empty)
    validation/
      __init__.py            # add (empty)
      README.md              # exists; update file statuses as steps finish
      docs/PLAN.md           # exists
      docs/DATA_CONTRACT.md  # exists
      requirements.txt       # exists
      adapters.py            # step 2
      integrity.py           # step 2
      verdict.py             # step 3
      run_validation.py      # step 3
      validation.yaml        # step 3
      tests/
        __init__.py          # add (empty): avoids test-name clashes with future agents' tests/
        conftest.py          # fixture SQLite DB(s) built in tmp_path
        test_adapters.py     # step 2
        test_integrity.py    # step 2
        test_verdict.py      # step 3
        test_run_validation.py  # step 3 (end-to-end on fixture DB)
```

Import path: `from agentic_pipeline.agents.validation import adapters`.

Run tests from the repository root:
`.venv-validation/bin/python -m pytest agentic_pipeline/agents/validation/tests -v`
(`python -m` puts the repo root on `sys.path`, so `harness`, `data`, and
`agentic_pipeline` import directly; verified for `harness.executor`,
`harness.schema`, `data.ehrsql` under Python 3.11).

## 5. Build steps (M1)

| Step | Content | Status | Estimate |
|---|---|---|---|
| 1 | Revise docs | **done** | — |
| 2 | `adapters.py` + `integrity.py` + tests | **done** (64 tests pass, 2026-12-07) | — |
| 3 | `verdict.py` + `run_validation.py` + `validation.yaml` + tests | **done** (114 tests pass, 2026-12-07) | — |
| 4 | Smoke run on small Spider and EHRSQL samples, log results | **next**, needs data | ~30 min |

### Step 2 specification

**`adapters.py`**: convert source records to input records
(DATA_CONTRACT §1). Pure functions, no analyzer imports.

- Spider: input is a JSON list (`train_spider.json`, `dev.json`, or
  `data/splits/train_sft.json` / `dev_eval.json`, which are committed). Spider
  records have `db_id`, `query`, `question` (plus token fields) and **no id**.
  Set `id = f"spider_{split}_{index}"`, `sql = record["query"]`,
  `is_impossible = False`, `source = "spider"`.
- Role from file name (DATA_CONTRACT §4): `train_spider.json`,
  `train_others.json`, `train_sft.json` → `train`; `dev.json`, `dev_eval.json`
  → `test`. Unknown file name → raise and require an explicit `role` argument.
- EHRSQL: records have `id`, `db_id`, `question`, `query`, `split`,
  `is_impossible`. Locate files with `data.ehrsql._split_path(data_root, split)`
  and `data.ehrsql.database_path(data_root)` (they handle both the official
  nested layout and the flat Kaggle layout). **Do not use
  `load_ehrsql_split`**: it raises on malformed records, but the validator must
  report them, not crash. Read the JSON directly. `id = f"ehrsql_{split}_{record id}"`.
  Role: `train` → `train`; `valid`, `test` → `test`.
- EHRSQL missing SQL: treat `None`, empty string, and the string `"null"`
  (case-insensitive) as no SQL (`sql = None`), matching `data/ehrsql.py`.
  The untouched record is kept in `original`, so this is not a label change.
- Never mutate the source record (copy it into `original`).
- Malformed records (not a dict, missing keys) must still produce an input
  record with what is available, so integrity can report `MISSING_FIELD` /
  `INVALID_FIELD_TYPE`. Do not raise per record.

**`integrity.py`**: record integrity (DATA_CONTRACT §5, check `integrity`).

- A pure function, e.g. `check_record(record) -> list[Issue]`, where an issue
  has `code`, `message`, and `severity` (error vs review). It checks:
  `MISSING_FIELD`, `INVALID_FIELD_TYPE`, `EMPTY_QUESTION`,
  `ANSWERABLE_MISSING_SQL`, `IMPOSSIBLE_HAS_SQL`, `MULTIPLE_STATEMENTS`,
  `UNSUPPORTED_SQL_STATEMENT`.
- Reuse `harness.executor._split_statements` and
  `harness.executor._is_allowed_query` for the multi-statement and
  SELECT/WITH-only checks. Do not write another SQL splitter. (Verified:
  `_split_statements("SELECT 1; SELECT 2")` → 2 statements;
  `_is_allowed_query("DELETE FROM t")` → `False`.) The analyzer's syntax check
  **accepts** `SELECT 1; SELECT 2`, so this check is needed.
- `find_duplicate_ids(records) -> set[str]`, a batch-level helper. Duplicates
  cannot be detected per streamed item. The verdict step (step 3) attaches
  `DUPLICATE_ID` to the `integrity` check of every record whose ID occurs more
  than once.
- A plugin class wrapping `check_record`, registered with the analyzer (see
  section 6), placed **first** in the analyzer chain. On any error-severity
  issue it sets step status `"failed"`, so the analyzer skips the later SQL
  checks for that item. It stores the issues in its own annotation step.
- Impossible questions are **not** sent to the analyzer. `run_validation.py`
  (step 3) calls `check_record` directly for them, and their SQL checks are
  `not_applicable`.

**Tests** (fixture only, no real data): Spider and EHRSQL adapter mapping and
roles; the `"null"` / `None` / `""` SQL cases; a malformed record not raising;
each integrity code; duplicate IDs; the plugin marking `failed` and the
analyzer skipping later steps. Use the end-to-end pattern in section 6 with a
tiny SQLite DB in `tmp_path`.

### Step 3 outline (for orientation; specify fully when reached)

- `validation.yaml`: based on the analyzer's
  `configs/pipeline.mini.ds.example.yaml` at the pinned commit, with these
  changes:
  - normalizers: `alias_mapper` only (drop `id_assign` and `db_identity_assign`);
  - drop `semantic_llm_analyzer`;
  - execution: `mode: select_only`, `timeout_seconds: 10` (project protocol);
  - put our integrity plugin first.
- `run_validation.py`:
  1. Database check with `harness.schema.get_schema`: an unopenable file gives
     `DB_MISSING`; an empty schema gives `DB_EMPTY`. Do not send those records
     to the analyzer. Records that never reach the analyzer (impossible
     questions, missing or empty databases) get their `integrity` check from
     `check_record` directly; their other checks are `not_applicable`
     (impossible) or `skipped` (database failed).
  2. Copy only the needed `<db_id>.sqlite` files into a
     `tempfile.TemporaryDirectory()` as `<tmp>/<db_id>/<db_id>.sqlite`. Point
     `sourceDb.endpoint` there; the analyzer opens read-write and needs a
     writable folder.
  3. Write the analyzer input as JSON with `id = str(row_index)` (unique join
     key) and the contract fields in metadata (`record_id`, `role`, `source`,
     `split`, `is_impossible`). Do **not** send `original`; rejoin it by row
     index.
  4. Call `run_pipeline` and build output records with `verdict.py`.
  5. Write `results.jsonl` and `summary.json` to
     `validation_reports/<run_name>/` (git-ignored). Set the analyzer's
     `output.base_dir` inside that folder.
  6. CLI arguments: `--source spider|ehrsql`, Spider `--input` file, EHRSQL
     `--data-root` + `--split`, `--db-root`, `--config`, `--output-dir`,
     `--limit`, `--smoke`.
  7. Follow `AGENTS.md` conventions: type hints, `pathlib`, `logging`, a
     docstring with run examples, a smoke mode, settings in yaml.
- `verdict.py`: map analyzer steps to contract checks using section 6;
  precedence `rejected` > `needs_review` > `accepted`; apply `DUPLICATE_ID`
  and the `analyst_correction` downgrade.

### Step 4 notes

- Raw data is **not local** (`data/raw/` is absent). Options: ask the user to
  place Spider (`data/raw/spider/`: `database/`, `train_spider.json`,
  `dev.json`) and EHRSQL (`data/raw/ehrsql/dataset/ehrsql/`) locally, or run
  on Kaggle (`/kaggle/input/datasets/akshatgupte/spider-data-2`,
  `/kaggle/input/ehrsql-mimic-iii-stage-b`). On Kaggle the analyzer needs
  Python ≥ 3.11, internet for the git install, and the WordNet download; its
  pinned dependencies may conflict with preinstalled packages. **Ask before
  downloading data.**
- Include EHRSQL `valid` records with impossible questions.
- Check how often `CONSISTENCY_UNRESOLVED` fires (see section 7.1) and report it.
- Save a small summary to `results/YYYY-MM-DD_validation_<source>_<split>_smoke.json`
  (project rule: runs write results) and add a `docs/LOG.md` entry.

### Step 3 notes (2026-12-07, from a probe run of the full chain)

- `SELEC name` **passes** the analyzer's syntax check; execution then fails
  it as `mode_rejected`. In our chain the integrity plugin catches it first
  (`UNSUPPORTED_SQL_STATEMENT`), so the analyzer never runs it.
- "older than 50" with SQL `age > 30`, and even "older than 100" with
  `age > 100`, come back `UNRESOLVED`
  (`COMPARISON_BOUNDARY_ROLE_UNRESOLVED`): a warning only. Relevant to 7.1.
- The first consistency item takes about 1 s (WordNet load); that time is in
  its `duration_ms`.
- Antipattern `failed` (its parser cannot read the SQL) is mapped to
  `CHECK_INCONCLUSIVE` (needs_review); this case is not in the table below.
- `schema_validation_metrics.jsonl` has one line per database
  (`item_id: null`); the runner matches it by `db_id`. Per record, the
  `database` check shows that database-level time; `summary.json` counts it
  once per database.

## 6. Analyzer facts (verified on the pinned commit)

**Plugin registration** (tested end to end on 2026-12-06):

```python
from text2sql_pipeline.pipeline.registry import register_analyzer
from text2sql_pipeline.pipeline.engine import run_pipeline   # run_pipeline(config_path: str) -> str (output dir)

@register_analyzer("record_integrity")
class RecordIntegrityAnalyzer:
    name = "record_integrity"
    # INJECT = ["db_manager"]  # optional dependency injection; not needed here
    def __init__(self, **params): ...          # receives the yaml `params`
    def analyze(self, items, sink, dataset_id):  # items: iterable of DataItem
        for item in items:
            item.metadata.setdefault("analysisSteps", []).append(
                {"name": "record_integrity", "status": "ok"})  # or "failed"
            yield item
```

The module defining the plugin must be imported before `run_pipeline` is
called. Writing a metric with `sink.write` is optional.

**Data item** (`text2sql_pipeline.core.models.DataItem`): `id`, `dbId`,
`question`, `sql`, `schema`, `metadata`, `dialect`. `alias_mapper` with mapping
`{question: question, sql: query, dbId: db_id, id: id}` maps those fields and
puts **every other input field into `metadata`** (verified).

**Skip rule:** if any earlier step has status `"failed"`, later analyzers
record `"skipped"` (`core/utils.py: has_previous_failure`). Only the syntax,
execution, and our integrity plugin produce `"failed"`. Antipattern and
consistency produce `"warns"` / `"errors"` / `"skipped"`, never `"failed"`.

**Database layout:** `<sourceDb.endpoint>/<db_id>/<db_id>.sqlite` (matches
Spider `database/` and EHRSQL's nested `mimic_iii/mimic_iii.sqlite`; not the
flat Kaggle EHRSQL layout, hence the temp copy). A missing file is silently
created empty and reported valid. The root must be writable (`.write_probe`).

**Output:** `<output.base_dir>/<dataset_name>_<unix_ts>/` containing
`annotatedOutputDataset.jsonl`, `<analyzer>_metrics.jsonl` per analyzer, and
`metrics.duckdb`. Metric lines have `item_id`, `status`, `err`, `features`,
and `stats.errors[].kind`.

**Annotation steps** (`metadata.analysisSteps`, one per analyzer per item),
observed on a toy DB:

| Step `name` | Statuses | Useful fields |
|---|---|---|
| `schema_analysis` | `ok` / `warns` / `errors` / `skipped` | database-level, repeated per item |
| `query_syntax` | `ok` / `failed` / `skipped` | message in `query_syntax_metrics.jsonl` `err` |
| `question_sql_consistency` | `ok` / `warns` (contradiction) / `errors` / `skipped` | `contradicted_count`, `unresolved_count`; details in metrics `features.findings[]` (`rule_id`, `status`, `reason_code`, `message`) |
| `query_antipattern` | `ok` / `warns` / `failed` (unparseable) / `skipped` | `defect_count`, `antipattern_count`; details in metrics `features.antipatterns[]` (`pattern`, `severity`, `status` = `defect`/remark, `message`) |
| `query_execution` | `ok` / `failed` / `skipped` | `row_count`, `determinism` (`DETERMINISTIC`, `SET_AMBIGUOUS` = ties at LIMIT, `SET_UNDEFINED`); failure kind in metrics `stats.errors[].kind` |

**Mapping to contract checks and codes:**

| Analyzer result | Contract check → code |
|---|---|
| `schema_analysis` `warns`/`errors` | `database` → warning `SCHEMA_DATABASE_ISSUE` |
| `query_syntax` `failed` | `sql_parse` → `SQL_PARSE_ERROR` |
| execution kind `missing_table` | `execution` → `UNKNOWN_TABLE` |
| kind `missing_column` | `UNKNOWN_COLUMN` |
| kind `ambiguous_column` | `AMBIGUOUS_COLUMN` |
| kind `syntax_error` | `SQL_PARSE_ERROR` |
| kind `timeout` | `EXECUTION_TIMEOUT` (needs_review) |
| kind `mode_rejected` / `blocked` | `UNSUPPORTED_SQL_STATEMENT` |
| kind `db_unavailable` | `DB_MISSING` |
| any other execution failure | `EXECUTION_ERROR` |
| execution ok, `row_count == 0` | warning `EMPTY_RESULT` |
| `determinism == "SET_AMBIGUOUS"` | warning `NONDETERMINISTIC_RESULT` |
| antipattern `defect_count > 0` | `antipattern` → `ANTIPATTERN_DEFECT` (needs_review) |
| antipattern `warns` with `defect_count == 0` | warning `ANTIPATTERN_REMARK` |
| consistency `contradicted_count > 0` | `consistency` → `CONSISTENCY_CONTRADICTION` (needs_review) |
| consistency `unresolved_count > 0` | warning `CONSISTENCY_UNRESOLVED` |
| any step status `errors` | `CHECK_INCONCLUSIVE` (needs_review) |
| step `skipped` after a failure | check status `skipped` |

Full execution error kinds (`_ERROR_SIGNATURES` in
`analyzers/query_execution/query_execution_analyzer.py`): `db_unavailable`,
`blocked`, `mode_rejected`, `empty_sql`, `timeout`, `missing_table`,
`missing_column`, `ambiguous_column`, `missing_function`, `type_error`,
`syntax_error`.

**Observed analyzer behaviour on toy records:**

| Record | Result |
|---|---|
| `WHERE age = NULL` | antipattern `defect_count 1` (`null_comparison_equals`, critical) |
| question says France, SQL says `'Spain'` | consistency **UNRESOLVED** (`SQL_LITERAL_UNLICENSED`), **not** contradicted |
| no matching rows | execution ok, `row_count 0` |
| `ORDER BY age DESC LIMIT 1` with a tie | `determinism SET_AMBIGUOUS`, `tie_at_cut True` |
| `SELECT nme` | execution failed, kind `missing_column` |
| `SELEC name` | syntax failed; later steps skipped |

**Other:**

- The analyzer CLI is `text2sql run --config <yaml>`.
- The consistency analyzer needs WordNet: `text2sql lexical-data` fetches it to
  `~/nltk_data` (already present on this machine).
- A pydantic `UserWarning` about `DataItem.schema` shadowing is harmless.

## 7. Open items (not blockers for step 2)

1. **Consistency strength:** an obvious literal mismatch came back UNRESOLVED,
   which the approved contract treats as a warning only. Measure how often it
   fires in the step 4 smoke run, then let the user decide whether
   `CONSISTENCY_UNRESOLVED` should become `needs_review`.
2. **Data for step 4:** local files or Kaggle; ask the user.
3. **MIMIC-III terms:** confirm whether the EHRSQL SQLite database derives from
   credentialed MIMIC-III (PhysioNet terms may forbid sharing with external
   LLMs). Relevant before any M3 LLM use, not M1.
4. **Push and shared layout on `main`:** the branch is committed locally, not
   pushed. Agreed plan, pending the user's go-ahead: push, then a small PR that
   puts only the shared layout (`agentic_pipeline/README.md`,
   `agentic_pipeline/docs/`, `CLAUDE.md`, `.gitignore`) on `main`, so future
   agent branches start from it.
5. **M2/M3:** see `agentic_pipeline/agents/validation/docs/PLAN.md` §4. Do not
   start them in M1.
