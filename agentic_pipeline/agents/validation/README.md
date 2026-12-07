# Validation Agent (survey component E2)

Checks Text-to-SQL examples (Spider, EHRSQL) before they are used for
fine-tuning or evaluation, and labels each one `accepted`, `rejected`, or
`needs_review`, without changing the original.

It reuses the
[Text2SQL Dataset Analyzer](https://github.com/vsabadosh/text2sql-dataset-analyzer)
(Apache-2.0, pinned commit `f6ff1cc`) for SQL parsing, schema, antipattern,
consistency, and execution checks. This folder adds a thin layer for record
integrity, impossible questions, train/test roles, and the final verdict.

**Status:** milestone M1 done (2026-12-08): tested on fixture data and run end
to end on real Spider (`dev_eval`, `train_sft`) and EHRSQL (`valid`) data;
results in `docs/LOG.md` and `results/2026-12-08_validation_*.json`. Next:
M2 or M3, after a spec (see `docs/PLAN.md`).

## Files

| File | Purpose | Status |
|---|---|---|
| `docs/PLAN.md` | Approach, milestones M1–M3 | done |
| `docs/DATA_CONTRACT.md` | Input/output format, statuses, error codes (authoritative) | done |
| `requirements.txt` | Dependencies (pinned analyzer) | done |
| `adapters.py` | Spider/EHRSQL records → input records | done (step 2) |
| `integrity.py` | Record integrity checks (analyzer plugin) | done (step 2) |
| `verdict.py` | Analyzer results → accepted / rejected / needs_review | done (step 3) |
| `run_validation.py` | Command-line entry point | done (step 3) |
| `validation.yaml` | Analyzer checks and settings | done (step 3) |
| `tests/` | Tests on small fixture databases (114 tests) | done (steps 2–3) |

## Setup and tests (fish)

```fish
uv venv -p 3.11 .venv-validation
uv pip install --python .venv-validation -r agentic_pipeline/agents/validation/requirements.txt
.venv-validation/bin/text2sql lexical-data
.venv-validation/bin/python -m pytest agentic_pipeline/agents/validation/tests -v
```

## Run (fish)

```fish
# Spider: first 10 records (--smoke); use --limit N or neither for more
.venv-validation/bin/python -m agentic_pipeline.agents.validation.run_validation \
    --source spider --input data/splits/dev_eval.json \
    --db-root data/raw/spider/database --smoke

# EHRSQL: the database is found under --data-root (nested or flat layout)
.venv-validation/bin/python -m agentic_pipeline.agents.validation.run_validation \
    --source ehrsql --data-root data/raw/ehrsql/dataset/ehrsql --split valid --limit 200
```

Output in `validation_reports/<run_name>/` (git-ignored): `results.jsonl` (one
output record per input record), `summary.json` (counts and time), and
`analyzer/` (the analyzer's raw output). Inputs and databases are never changed.

Run from the repository root. More: `agentic_pipeline/docs/DEVELOPMENT_WORKFLOW.md`.
