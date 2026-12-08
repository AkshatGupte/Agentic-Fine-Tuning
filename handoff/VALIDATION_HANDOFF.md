# Validation Agent Handoff (updated 2026-12-08)

**For the current project state and next phase, start with
`handoff/HANDOFF.md`** (2026-12-08); this file keeps the Validation Agent
details.

Start here when continuing Validation Agent development. **Milestone M1 is
done** (2026-12-08): steps 1–3 built and tested, step 4 run on real Spider and
EHRSQL data (section 5.5). **The next session starts with the decisions in
section 6.** Section 7 holds the context for later milestones.

Research, approach, data contract, folder layout, and the step 1–3 code are
approved. Do not reopen them unless the user asks.

## 0. First actions in the new session

1. Read, in order: `CLAUDE.md`, this file, `docs/PROJECT_OVERVIEW.md`,
   `agentic_pipeline/README.md`, `agentic_pipeline/agents/validation/README.md`,
   `agentic_pipeline/agents/validation/docs/DATA_CONTRACT.md`,
   `agentic_pipeline/agents/validation/docs/PLAN.md`,
   `agentic_pipeline/docs/DEVELOPMENT_WORKFLOW.md`.
2. Check state:
   - `git branch --show-current` → `feature/validation-agent`;
   - `git log --oneline -3` → the M1-close commit (if the user approved it),
     then `60f9156` (handoff), `b11f6c4` (step 3 + docs);
   - `git status` → clean (`survey_paper.pdf` in the repo root is git-ignored).
3. Check the environment:
   - `.venv-validation/bin/text2sql --help` runs;
   - `~/nltk_data/corpora/wordnet.zip` exists;
   - `.venv-validation/bin/python -m pytest agentic_pipeline/agents/validation/tests -q`
     → **119 passed**.
4. Local data is in place (`data/raw/spider/`,
   `data/raw/ehrsql/dataset/ehrsql/mimic_iii/`); check it exists before runs.
5. Ask the user which section 6 decision to take first. One step at a time:
   finish, report, wait.

## 1. What this is

The Validation component (E2) of the team's survey *An Agentic Framework for
Automated, Per-Organization Fine-Tuning of Small Language Models for
Text-to-SQL: A Survey and Proposal*. The survey proposes it; nothing from the
survey has been implemented or evaluated before this work. Never call this
work "Stage B" (that means the EHRSQL fine-tuning experiments).

It checks Text-to-SQL examples (Spider, EHRSQL) before they are used for
training or evaluation and labels each one `accepted`, `rejected`, or
`needs_review`, without changing the original.

Survey requirements that shape the design:

- Checks cover execution, consistency, and whether examples make sense,
  supported by analyst-corrected labels.
- Accepted examples feed training; test examples get the same validation but
  stay out of training and agent-driven refinement, and are never repaired.
- Execution success is not proof of correctness; reference labels can be wrong
  (Qin et al. 2022; Jin et al. 2026: 52.8% BIRD, 66.1% Spider 2.0-Snow
  annotation errors).
- Evaluation E2 will compare no filtering, confidence filtering, and execution
  filtering with noise injection, measuring time and cost, so output keeps
  per-check results and `duration_ms`.

## 2. Repository state (2026-12-07)

Branch `feature/validation-agent`. Commits:

| Commit | Content | Pushed |
|---|---|---|
| `8403f2c` | Approach, data contract, folder structure, first handoff | yes |
| `5e94549` | Step 2: `adapters.py`, `integrity.py`, tests | yes |
| `b11f6c4` | Step 3: `verdict.py`, `run_validation.py`, `validation.yaml`, tests; `docs/PROJECT_OVERVIEW.md`, `docs/FEATURES_AND_TASKS.md`, `walkthrough-validation-architecture.html`; removed `handoff/HANDOFF.md` and the old layout walkthrough | yes |
| `60f9156` | Handoff for step 4; `.gitignore` for the survey PDF | yes |
| `4e7fd96` | M1 close: step 4 results in `results/`, `docs/LOG.md`, status updates | yes |
| `324feb6` | Rule decisions (`CONSISTENCY_UNRESOLVED`, `scalar_subquery_cardinality`) | yes |
| merge | Merge of `refactor/repo-layout` (new repository layout, see below) | no |

Ask the user before committing or pushing.

**Repository layout (2026-12-08, branch `refactor/repo-layout`, commit
`6221277`):** shared code in `common/` (`sql/executor.py`, `sql/schema.py`,
`datasets/ehrsql.py`); Stage A/B code in `finetuning/` (`harness/`, `train/`,
`configs/`, `scripts/`, `data/`, `requirements.txt`); `data/` holds data only.
The agent imports `common.*`. That branch must be merged into `main` (its own
PR) before the Validation Agent PR. Tests: `.venv-validation/bin/python -m
pytest agentic_pipeline/agents/validation/tests finetuning` → 146 passed.

Files of the agent (`agentic_pipeline/agents/validation/`):

| File | Purpose |
|---|---|
| `README.md` | What it does, file status, setup, how to run |
| `docs/PLAN.md` | Approach, milestones M1–M3 |
| `docs/DATA_CONTRACT.md` | Input/output format, statuses, error codes (**authoritative**) |
| `requirements.txt` | Pinned analyzer commit + pytest |
| `adapters.py` | Spider/EHRSQL source records → input records |
| `integrity.py` | `check_record`, `find_duplicate_ids`, analyzer plugin `record_integrity` |
| `verdict.py` | Analyzer steps/metrics → six checks → final status |
| `run_validation.py` | CLI: load, integrity, DB check, temp DB copy, analyzer, verdict, report |
| `validation.yaml` | `runner:` settings + analyzer chain |
| `tests/` | 119 tests (114 at M1 step 3): `test_adapters.py`, `test_integrity.py`, `test_verdict.py`, `test_run_validation.py`, `conftest.py` (fixture DBs `toy`, `empty`) |

Project-level files from this work: `docs/PROJECT_OVERVIEW.md` (problem
statement → high-level design), `docs/FEATURES_AND_TASKS.md` (feature
checklist), `walkthrough-validation-architecture.html` (interactive diagram),
`docs/LOG.md` entries of 2026-12-06 and 2026-12-07.

Stage A and Stage B code, configs, splits, and results are unchanged. Keep it
that way.

## 3. Approved decisions

1. **Approach:** Text2SQL Dataset Analyzer
   (`github.com/vsabadosh/text2sql-dataset-analyzer`, Apache-2.0, package
   `text2sql-pipeline`, module `text2sql_pipeline`) pinned at commit
   `f6ff1cc96905adf190efacf42c3319afcdb62300`, used **as a library** in
   `.venv-validation/` (Python 3.11). Do not fork or vendor it.
2. **SQLDriller** (SIGMOD '25): not adopted as a tool (Docker, Java, paid
   OpenAI calls, 10–15 h runs). In M2, use only its published corrected Spider
   labels (`data/spider/opt/dev_fix.json` in its repo: 247 of 1,034 dev items
   with `original` / `fixed` / `note`).
3. **Consistency:** the analyzer's deterministic question–SQL rules.
4. **LLMs:** only where a method cited by the survey or the selected
   implementation uses one; review signal only; never send database rows or
   MIMIC-III data to external APIs. Not part of M1.
5. **Contract rules:** impossible question with SQL → `needs_review`
   (`IMPOSSIBLE_HAS_SQL`); empty result → warning; timeout → `needs_review`;
   `source: analyst_correction` would-be `rejected` → `needs_review`; unknown
   tables/columns come from SQLite execution errors.
6. **No per-feature markdown files** (2026-12-07). Development specs for later
   milestones are written only after the user studies the matching survey
   section (see 7.4).

## 4. How it works now (implemented behaviour)

Run from the repository root (fish):

```fish
.venv-validation/bin/python -m agentic_pipeline.agents.validation.run_validation \
    --source spider --input data/splits/dev_eval.json \
    --db-root data/raw/spider/database --smoke

.venv-validation/bin/python -m agentic_pipeline.agents.validation.run_validation \
    --source ehrsql --data-root data/raw/ehrsql/dataset/ehrsql --split valid --limit 200
```

Arguments: `--source spider|ehrsql`; Spider `--input` (+ `--role` if the file
name is unknown) and `--db-root`; EHRSQL `--data-root` and `--split
train|valid|test` (`--db-root` defaults to `--data-root`); `--config`
(default `validation.yaml`); `--output-dir` (default `runner.output_dir` =
`validation_reports`); `--run-name`; `--limit N` (first N records);
`--smoke` (`runner.smoke_limit` = 10).

Flow inside `run_validation.run()`:

1. `adapters.load_spider` / `load_ehrsql` → input records (DATA_CONTRACT §1).
   Spider `id = spider_<file stem>_<index>`; EHRSQL `id = ehrsql_<split>_<id>`;
   EHRSQL `None` / `""` / `"null"` SQL → `None`. A source record missing a key
   gives an input record missing that field (integrity reports it); a missing
   EHRSQL `id` gives no `id` (output `id` is then `null`).
2. `integrity.check_record` on every record (timed) + `find_duplicate_ids`.
3. Database check per `db_id` (not for impossible questions): name must match
   `^[A-Za-z0-9_-]+$`; file at `<root>/<db_id>/<db_id>.sqlite` or
   `<root>/<db_id>.sqlite`; `common.sql.schema.get_schema` must open it and return
   tables. Else `DB_MISSING` / `DB_EMPTY`.
4. Records that are not impossible and whose database passed are written as
   analyzer rows (`id` = row index; `record_id`, `role`, `source`, `split`,
   `is_impossible` as metadata; `original` not sent). Their databases are
   copied to a `tempfile.TemporaryDirectory`; the analyzer config gets
   `sourceDb.endpoint`, `load.params.path`, `output.base_dir =
   <run_dir>/analyzer`. Chain: `record_integrity` → schema → syntax →
   consistency → antipattern → execution (`select_only`, 10 s).
5. `verdict.build_output` per record → checks `integrity`, `database`,
   `sql_parse`, `antipattern`, `consistency`, `execution`. Impossible → all
   but integrity `not_applicable`; no usable `db_id` or failed DB → `skipped`.
   Check status: `failed` (rejecting code) > `review` > `warning` > `passed`.
   Record status: rejected > needs_review > accepted; then the
   analyst-correction downgrade. Review codes are listed under `errors`.
6. `<output_dir>/<run_name>/results.jsonl`, `summary.json`, `analyzer/`.
   `run_dir` must not exist (`FileExistsError`; never overwrites).
   `summary.json`: `records`, `by_status`, `by_role`, `by_source`, `by_check`,
   `error_codes`, `warning_codes`, `databases`, `time_ms.total`,
   `time_ms.per_check` (database time counted once per database), plus run
   info (`source`, `split`, `records_in_file`, `limit`, `smoke`, `config`,
   `db_root`, `created_at`).

Implementation notes found while building (probe run, 2026-12-07):

- `SELEC name` **passes** the analyzer's syntax check; execution then fails it
  as `mode_rejected`. In our chain the integrity plugin catches it first, so
  it is rejected as `UNSUPPORTED_SQL_STATEMENT` (not `SQL_PARSE_ERROR`).
- "older than 50" with `age > 30`, and even "older than 100" with
  `age > 100`, come back `UNRESOLVED` (`COMPARISON_BOUNDARY_ROLE_UNRESOLVED`,
  `SQL_LITERAL_UNLICENSED`): warning only. A SQL literal absent from the
  question is also UNRESOLVED. Expect this warning to be common (see 6.1).
- The first consistency item takes about 1 s (WordNet load); it is inside
  that item's `duration_ms`.
- Antipattern `failed` (its parser cannot read the SQL) → `CHECK_INCONCLUSIVE`
  (needs_review). Schema `failed` (analysis crashed) → `CHECK_INCONCLUSIVE`.
- Execution error messages are trimmed to the SQLite message
  (`verdict.clean_message`).
- `alias_mapper` turns question/SQL/db_id into strings, so inside the analyzer
  some type errors are invisible; the authoritative integrity result is the
  runner's own `check_record` on the input record.
- `schema_validation_metrics.jsonl` has one line per database
  (`item_id: null`), matched by `db_id`.

## 5. Step 4: smoke run on real samples (done 2026-12-08)

| Step | Content | Status |
|---|---|---|
| 1 | Revise docs | done |
| 2 | `adapters.py` + `integrity.py` + tests | done (`5e94549`) |
| 3 | `verdict.py` + `run_validation.py` + `validation.yaml` + tests | done (`b11f6c4`) |
| 4 | Smoke run on small Spider and EHRSQL samples, log results | done (2026-12-08, 5.5) |

Goal: prove the validator runs end to end on real data, and measure the
label distribution, check times, and how often `CONSISTENCY_UNRESOLVED` fires.
**Code changes are not expected.** If a real-data run exposes a bug, fix it
with a test, and tell the user.

### 5.1 Ask the user first: where is the data?

`data/raw/` is **not on this machine**. **Ask before downloading anything.**

- **Option A, local:** the user places
  - Spider at `data/raw/spider/` (`database/`, `train_spider.json`, `dev.json`);
  - EHRSQL at `data/raw/ehrsql/dataset/ehrsql/` (nested: `mimic_iii/` with
    `mimic_iii.sqlite`, `train.json`, `valid.json`, `test.json`; the runner
    also accepts the flat layout).
  Fastest; no install work.
- **Option B, Kaggle:** datasets already exist:
  Spider `DATA_ROOT=/kaggle/input/datasets/akshatgupte/spider-data-2`
  (contains `database/`, `train_spider.json`, `dev.json`, `tables.json`);
  EHRSQL `/kaggle/input/ehrsql-mimic-iii-stage-b` (`docs/LOG.md` 2026-10-28:
  `mimic_iii.sqlite` sits at the dataset root; list the folder to see where
  the split files are; the runner accepts nested and flat layouts). Needs: branch pushed,
  Internet ON, `GITHUB_TOKEN` secret (see `docs/KAGGLE.md` for the clone
  cell), then `git checkout feature/validation-agent`. **Not tried on Kaggle
  yet.** Kaggle's Python may be older than 3.11 and its preinstalled packages
  may clash with the analyzer's pins, so install into a separate environment:

  ```python
  !pip install -q uv
  !uv venv -p 3.11 /kaggle/working/venv-val        # uv downloads Python 3.11 if needed
  !uv pip install --python /kaggle/working/venv-val -r agentic_pipeline/agents/validation/requirements.txt
  !/kaggle/working/venv-val/bin/text2sql lexical-data
  !/kaggle/working/venv-val/bin/python -m pytest agentic_pipeline/agents/validation/tests -q
  ```

  Use `--output-dir /kaggle/working/validation_reports`; download the report
  folder before the session ends (`/kaggle/working` is cleared).

### 5.2 Runs

All databases are read-only for us; the runner copies them to a temp folder.

1. **Spider dev sample (test role):**
   `--source spider --input data/splits/dev_eval.json --db-root <spider>/database --limit 50`
   (`data/splits/` is committed, so only the databases are needed).
2. **Spider train sample (train role):**
   `--source spider --input data/splits/train_sft.json --db-root <spider>/database --limit 50`.
3. **EHRSQL valid sample, including impossible questions:**
   `--source ehrsql --data-root <ehrsql root> --split valid --limit 200`.
   Check `summary.json` → `by_check.execution.not_applicable > 0`. If it is 0,
   the first 200 records have no impossible question: rerun with a larger
   limit or the full split (1,122 records; 362 impossible).
4. Optional, if time allows: full `dev_eval.json` (300) and full EHRSQL
   `valid` (1,122); report wall time from `time_ms.total`.

Expectations to verify, not assume:

- Spider gold SQL passed the Stage A gold check (100% EX on `dev_eval`), so
  execution errors there would be surprising: inspect any before reporting.
- EHRSQL has **four known gold failures per evaluation split** (missing
  columns `systolic_bp_lower`, `temperature_lower` ×2, `sao2_lower`; IDs in
  `finetuning/configs/ehrsql.yaml` → `evaluation.gold_failure_ids_by_split`; in our
  output they appear as `ehrsql_valid_<id>`). In `valid`, those records should come out
  `rejected` with `UNKNOWN_COLUMN` if they fall inside the limit. This is an
  independent cross-check of the validator against Stage B; report whether
  the IDs match.
- Impossible EHRSQL questions should be `accepted` with SQL checks
  `not_applicable` (their `query` is `"null"`).

### 5.3 What to report and save

For each run, from `summary.json` and `results.jsonl`:

- counts by status and by check status;
- error and warning codes with counts; **`CONSISTENCY_UNRESOLVED` share of
  answerable records** (for decision 6.1), with 3–5 example messages;
- `ANTIPATTERN_DEFECT` patterns seen;
- time: total and per check;
- anything surprising, with record IDs.

Save (project rule: runs write results; never invent numbers):

- `results/YYYY-MM-DD_validation_<source>_<split>_smoke.json` per run: the
  run's `summary.json` content plus `git_commit` (`git rev-parse --short HEAD`),
  `analyzer_commit` (`f6ff1cc`), and the exact command. Only the summary is
  committed; `validation_reports/` stays git-ignored (it contains copies of
  questions and SQL).
- A `docs/LOG.md` entry `YYYY-MM-DD | Validation Agent | M1 step 4 smoke runs`
  (format at the top of `docs/LOG.md`), plus run-summary lines if useful.

### 5.4 Close M1 after step 4 (ask before committing)

- Tick the M1 "Done when" boxes in `docs/PLAN.md` §4 that the runs satisfy.
- Update `agentic_pipeline/agents/validation/README.md` status,
  `docs/FEATURES_AND_TASKS.md` (Validation "Real-data smoke run" line),
  `docs/PROJECT_OVERVIEW.md` §8, and this handoff (step table, next step).
- Report to the user, then ask: commit? push?

### 5.5 Step 4 results (2026-12-08, local data)

Data came from the official sources (Kaggle copies were gone): Spider zip from
yale-lily.github.io/spider; EHRSQL `mimic_iii.sqlite` from the EHRSQL README's
Google Drive link; split JSONs from `glee4810/EHRSQL` `main` (counts match
Stage B). Details: `docs/LOG.md` 2026-12-08 entry and
`results/2026-12-08_validation_*.json`. No code changes were needed.

| Run | accepted | needs_review | rejected | time |
|---|---|---|---|---|
| Spider `dev_eval` full (300) | 290 | 10 | 0 | 8.4 s |
| Spider `train_sft` first 50 | 49 | 1 | 0 | 4.3 s |
| EHRSQL `valid` full (1,122) | 926 | 192 | 4 | 26.0 s |

- The 4 EHRSQL rejections are exactly the 4 Stage B `valid` gold failures
  (`UNKNOWN_COLUMN`). All 362 impossible questions `accepted`, SQL checks
  `not_applicable`. Impossible questions start at index 760 of `valid.json`,
  so `--limit 200` contains none.
- `CONSISTENCY_UNRESOLVED` share of answerable records: Spider `dev_eval`
  6.0% (18/300), EHRSQL `valid` 54.7% (416/760).
- EHRSQL `ANTIPATTERN_DEFECT`: 192/760 records to needs_review, mostly
  `scalar_subquery_cardinality` (207 hits on the `icd9_code = (SELECT ...
  WHERE short_title = ...)` template).
- Spider defects look like real gold problems: `spider_dev_eval_58`
  (cartesian product), `_85`, `_161` (missing GROUP BY), 5 `not_in_nullable`.

## 6. Decisions waiting for the user after step 4

1. ~~**`CONSISTENCY_UNRESOLVED`: warning or `needs_review`?**~~ Decided
   2026-12-08: stays a warning (`docs/LOG.md`, DATA_CONTRACT §5). Original note: show the measured
   share and examples. If it fires on most records, `needs_review` would flood
   reviewers; if rare and meaningful, promote it. A change edits
   `verdict.CODE_EFFECTS`, DATA_CONTRACT §5, tests, and gets a LOG entry.
2. **PRs (updated 2026-12-08).** The user chose to restructure the repository
   first. Plan: (a) PR `refactor/repo-layout` → `main` (layout only, Stage A/B
   behaviour verified identical); (b) after it merges, PR
   `feature/validation-agent` → `main` (contains the merge of (a), so only the
   agent and its docs remain as new changes). This replaces the earlier
   "shared layout" PR. PR bodies end with the attribution line from the
   session's system reminder.
3. ~~**`scalar_subquery_cardinality` on EHRSQL**~~ Decided 2026-12-08:
   lowered to a warning through `runner.antipattern_warning_patterns` in
   `validation.yaml`. EHRSQL `valid` is now 1,103 accepted / 15 needs_review /
   4 rejected. 119 tests.
4. **What next:** M2 (section 7.1–7.2), M3 (7.3), the E2 evaluation (7.5),
   another agent (7.6), or Stage B3 training (outside this branch).

## 7. After M1: context for later work

The user wants to **study the matching survey section before each new
feature** and write the spec from it. Do not start M2, M3, or another agent
until the user has done that and asked. Then write a short spec first
(goal, input/output, rules, reuse, tests, done-when), get approval, build in
small steps.

### 7.1 M2a: label quality (Spider)

- Source: SQLDriller's published corrections, `data/spider/opt/dev_fix.json`
  in the SQLDriller repository (SJTU-IPADS): 247 of 1,034 Spider dev items,
  fields `original`, `fixed`, `note`. **Ask before downloading or cloning.**
  Check its license first.
- Our `data/splits/dev_eval.json` is a 300-item random sample of Spider dev
  **without IDs**; match records by `(db_id, query)` (and `question` as a
  tie-break), and report unmatched ones.
- Output idea: how many `dev_eval` items have a published correction, and how
  our validator labelled them (does `accepted` hide wrong labels?). This
  measures label noise in the Stage A evaluation set; it must **not** change
  `dev_eval` or any Stage A result (frozen).
- Possible new contract code (needs approval): e.g. `KNOWN_LABEL_CORRECTION`
  → `needs_review`.

### 7.2 M2b: train/test leakage

- Find the same normalized question or SQL in both roles (`train` vs `test`).
- Spider: train and dev use different databases (`docs/PROTOCOL.md` §2), so
  exact leakage should be rare; check anyway.
- EHRSQL: all splits share one database (`mimic_iii`) and its questions come
  from templates, so SQL-level similarity across splits may be high. Define
  the normalization (case, whitespace, literals) with the user before judging
  any overlap as leakage.
- Batch-level check (like `find_duplicate_ids`); report only, never move
  records between splits (splits are frozen).

### 7.3 M3: semantic checks (decision first)

Options to choose with the user (PLAN.md §4):

- Execution-consistency adapted from SQLDriller, local only: run our own
  models' SQL (Stage A/B adapters and baselines; predictions already exist in
  `results/predictions/*.jsonl`) and compare results with the reference SQL;
  disagreements become `needs_review`.
- The analyzer's `semantic_llm_analyzer` with a **local** model only (e.g.
  Ollama); it is removed from `validation.yaml` now.

Before any LLM use: resolve 9.3 (MIMIC-III terms). Never send database rows or
MIMIC-III data to external APIs.

### 7.4 Development specs

Agreed 2026-12-07: one spec per milestone or agent (not per small feature),
written before coding, in the component's `docs/` folder, after the user has
studied the survey section. No template file yet.

### 7.5 E2 evaluation from the survey

Noise injection: corrupt a known share of examples (e.g. wrong column, wrong
literal, missing condition), then compare **no filtering**, **confidence
filtering**, and **execution filtering** with manually validated test labels,
measuring time and cost (`time_ms` in `summary.json` exists for this). Design
it from the survey text with the user; nothing is built yet.

### 7.6 Other agents

E1 data generation, E3 gatekeeper (rollback/retry), E4 analyst feedback, E5
orchestration are **out of scope on this branch**. Each gets its own folder
`agentic_pipeline/agents/<component>/` (README, docs, requirements, yaml,
code, tests), its own venv `.venv-<component>/`, and its own branch
`feature/<component>-agent` from an up-to-date `main`. Shared code goes to
`common/` (repository root) only when a second user needs it. The analyst
feedback agent will produce `source: analyst_correction` records, which the
validator already handles.

## 8. Analyzer facts (verified on the pinned commit)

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
record `"skipped"` (`core/utils.py: has_previous_failure`). `"failed"` comes
from our integrity plugin, syntax, execution, antipattern (its parser cannot
read the SQL), and schema (the analysis itself crashed). Consistency produces
`"ok"` / `"warns"` / `"errors"` / `"skipped"`, never `"failed"`, and can be
`"skipped"` without an earlier failure (unparseable SQL or empty question).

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
| `SELEC name` | syntax **ok** (corrected 2026-12-07); execution failed, kind `mode_rejected`. Our integrity plugin rejects it first |

**Other:**

- The analyzer CLI is `text2sql run --config <yaml>`.
- The consistency analyzer needs WordNet: `text2sql lexical-data` fetches it to
  `~/nltk_data` (already present on this machine).
- A pydantic `UserWarning` about `DataItem.schema` shadowing is harmless.

## 9. Open items

1. ~~Step 4 data location~~: resolved 2026-12-08, local (5.5).
2. **`CONSISTENCY_UNRESOLVED` effect:** decide after step 4 (6.1).
3. **MIMIC-III terms:** confirm whether the EHRSQL SQLite database derives from
   credentialed MIMIC-III (PhysioNet terms may forbid sharing with external
   LLMs). Needed before any M3 LLM use.
4. **Push and PRs:** `60f9156` and the M1-close commit are local only (6.2).
5. **Problem statement wording:** section 1 of `docs/PROJECT_OVERVIEW.md` was
   written from repo docs; the user may replace it with the official text.
6. **`survey_paper.pdf`** (repo root): the team's survey, git-ignored by the
   user's choice (2026-12-07), so it exists only on this machine. Read it only
   when the user asks (e.g. while writing specs, 7.4).

## 10. Working with this user

- Shell is **fish**; give fish-compatible commands.
- The user may use the `/i-have-adhd` output style: lead with the next action,
  number steps, restate progress ("step 4 of 4"), give time estimates, end
  with one next action.
- State things directly; do not phrase answers as "it is not X, it is Y".
- Use simple words and explain technical terms when explaining architecture.
- Ask before downloading data, installing packages, committing, or pushing.
- One step at a time: finish, report, wait.
