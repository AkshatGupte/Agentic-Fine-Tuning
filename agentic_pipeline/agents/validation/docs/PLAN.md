# Validation Agent — Implementation Plan (v2, 2026-12-06)

## 1. Objective

Implement the Validation component (E2) of the survey *An Agentic Framework for
Automated, Per-Organization Fine-Tuning of Small Language Models for
Text-to-SQL*. The survey proposes it; nothing in the survey has been
implemented or evaluated. This plan is the first implementation.

From the survey:

- Checks cover execution, consistency, and whether examples make sense,
  supported by analyst-corrected labels.
- Accepted examples feed training. Test examples receive the same validation
  but stay separate from training and agent-driven refinement.
- Execution alone cannot prove correctness: finite databases and incorrect
  reference labels can mislead (Qin et al. 2022; Jin et al. 2026).
- Planned evaluation (E2): noise injection comparing no filtering, confidence
  filtering, and execution filtering, with manually validated test labels and
  measured filtering time and cost.

## 2. Approach (approved 2026-12-06)

| Part | Source |
|---|---|
| SQL parsing, database schema checks, antipatterns, question–SQL consistency rules, safe execution, metrics, reports | **Reused**: Text2SQL Dataset Analyzer (`vsabadosh/text2sql-dataset-analyzer`, Apache-2.0), pinned commit `f6ff1cc`, installed in `.venv-validation/` |
| Dataset loading | **Reused**: `common/datasets/ehrsql.py`, Spider JSON files / `data/splits/` |
| Database existence and schema reading | **Reused**: `common/sql/schema.py` |
| Record integrity, impossible-question handling, train/test role, verdict, runner | **New**, thin layer in `agentic_pipeline/agents/validation/` |
| Label-noise reference for Spider | **Later**: SQLDriller's published corrected Spider labels (SIGMOD '25) |

The analyzer is used as a library. Our checks are registered through its
`@register_analyzer` plugin registry (tested 2026-12-06). The analyzer is not
forked or copied.

Known analyzer limitations, handled by the new layer:

1. Creates an empty database when one is missing and reports it valid
   → database check before running.
2. Connects read-write and needs a writable folder
   → run against a temporary copy of the databases.
3. Treats a missing SQL as a parse failure → impossible questions bypass it.
4. No duplicate-ID, empty-question, or multi-statement checks → integrity plugin.
5. No overall per-example status → verdict step.

## 3. Layout

```text
agentic_pipeline/agents/validation/
  README.md              # what it does, status, setup
  docs/
    PLAN.md              # this file
    DATA_CONTRACT.md     # input/output format, statuses, error codes
  requirements.txt       # pinned analyzer + pytest
  validation.yaml        # analyzer chain and settings
  adapters.py            # Spider/EHRSQL records -> input records (DATA_CONTRACT §1)
  integrity.py           # integrity checks + analyzer plugin
  verdict.py             # analyzer results -> output records (DATA_CONTRACT §2–5)
  run_validation.py      # CLI: DB check, temp DB copy, run pipeline, write report
  tests/                 # fixture SQLite DB and bad-record cases; no real data
```

The system-wide folder rules are in `agentic_pipeline/README.md`.

## 4. Milestones

### M1 — Deterministic validation (done 2026-12-08)

1. Docs revised (this file, data contract, workflow).
2. `adapters.py` + `integrity.py`, with tests.
3. `verdict.py` + `run_validation.py`, with tests.
4. Smoke run on a few Spider and EHRSQL records (local data or Kaggle).

Done when:

- [x] Unit tests cover accepted, rejected, needs_review, and impossible cases.
- [x] A small Spider sample and a small EHRSQL sample (including impossible
      questions) run end to end.
- [x] `results.jsonl` and `summary.json` are written; inputs are unchanged.
- [x] Results are logged in `docs/LOG.md` (2026-12-08).

### M2 — Label quality and leakage (after M1)

- **M2a (open):** Compare Spider labels with SQLDriller's published corrections to estimate
  label noise in `data/splits/`.
- **M2b (done 2026-12-25):** Detect train/test leakage: the same normalized
  question or SQL in both roles. Spec: `M2B_LEAKAGE_SPEC.md`; results: `docs/LOG.md`.

### M3 — Semantic validation (decision required first)

Options, to be chosen with the user:

- Execution-consistency check adapted from SQLDriller, local only: compare
  reference SQL results with candidates from our own models; disagreements
  become `needs_review`.
- The analyzer's LLM judge with a local model only.

No database rows or MIMIC-III data may be sent to external APIs. LLM checks
are used only where a method cited by the survey or the selected
implementation uses one, and they produce review signals, never verdicts.

## 5. Non-goals for M1

- Automatic SQL repair.
- LLM judges.
- Multi-agent orchestration frameworks (e.g. LangGraph).
- Changes to Stage A or Stage B code, configs, splits, or results.
