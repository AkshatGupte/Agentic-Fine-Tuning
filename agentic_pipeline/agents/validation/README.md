# Validation Agent (survey component E2)

Checks Text-to-SQL examples (Spider, EHRSQL) before they are used for
fine-tuning or evaluation, and labels each one `accepted`, `rejected`, or
`needs_review`, without changing the original.

It reuses the
[Text2SQL Dataset Analyzer](https://github.com/vsabadosh/text2sql-dataset-analyzer)
(Apache-2.0, pinned commit `f6ff1cc`) for SQL parsing, schema, antipattern,
consistency, and execution checks. This folder adds a thin layer for record
integrity, impossible questions, train/test roles, and the final verdict.

**Status:** milestone M1 in development. Not yet usable.

## Files

| File | Purpose | Status |
|---|---|---|
| `docs/PLAN.md` | Approach, milestones M1–M3 | done |
| `docs/DATA_CONTRACT.md` | Input/output format, statuses, error codes (authoritative) | done |
| `requirements.txt` | Dependencies (pinned analyzer) | done |
| `adapters.py` | Spider/EHRSQL records → input records | done (step 2) |
| `integrity.py` | Record integrity checks (analyzer plugin) | done (step 2) |
| `verdict.py` | Analyzer results → accepted / rejected / needs_review | step 3 |
| `run_validation.py` | Command-line entry point | step 3 |
| `validation.yaml` | Analyzer checks and settings | step 3 |
| `tests/` | Tests on a small fixture database | step 2 done; step 3 todo |

## Setup and tests (fish)

```fish
uv venv -p 3.11 .venv-validation
uv pip install --python .venv-validation -r agentic_pipeline/agents/validation/requirements.txt
.venv-validation/bin/text2sql lexical-data
.venv-validation/bin/python -m pytest agentic_pipeline/agents/validation/tests -v
```

Run from the repository root. More: `agentic_pipeline/docs/DEVELOPMENT_WORKFLOW.md`.
