# Agentic Fine-Tuning for Text-to-SQL

Final-year project (Pune Institute of Computer Technology, Computer
Engineering). It builds and tests parts of the framework proposed in the
team's survey, *An Agentic Framework for Automated, Per-Organization
Fine-Tuning of Small Language Models for Text-to-SQL: A Survey and Proposal*.
Part of the framework is built; the rest is planned (see the status column
below). Project rules: `AGENTS.md`, `CLAUDE.md`.

## Problem

Text-to-SQL lets people who cannot write SQL ask a database questions in plain
English. Large closed models do this well but cost money per query, send the
organization's data to an outside service, and do not know its schema or
business rules. A small language model (SLM) running locally avoids cost and
data exposure, but it must be adapted to each organization, and adapted again
whenever the schema or the questions change. Doing that by hand (building
data, checking it, training, testing for regressions) does not scale.

## Solution

An automated loop that keeps a local SLM adapted to one organization:

1. **Generate** training questions and SQL from the schema and query logs.
2. **Validate** them by execution, so bad examples never reach training.
3. **Fine-tune** the SLM (QLoRA) on the validated data, or give it retrieved
   examples at answer time (context model).
4. **Gate** the new model: it replaces the current one only if it is better on
   a fixed exam and breaks few questions the old model got right.
5. **Deploy** it locally; **analyst corrections** feed the next round.

External LLM APIs would coordinate the loop; training and serving stay local.

## Architecture

```mermaid
flowchart LR
    S[Schema + SQL logs] --> G[E1 Data generation<br/>planned]
    G --> V[E2 Validation Agent<br/>built]
    V --> F[Fine-tuning QLoRA<br/>built]
    V --> C[Context model<br/>retrieval, built]
    F --> K[E3 Gatekeeper<br/>built]
    C --> K
    K -- pass + human review --> D[Deployed local SLM]
    K -- reject --> D
    D --> A[E4 Analyst feedback<br/>planned]
    A --> G
    O[E5 API orchestration<br/>planned] -.-> G & V & F & K
```

A rejected candidate leaves the deployed model unchanged.

## Parts

| Part | Status | What it does | Where |
|---|---|---|---|
| Stage A: Spider pipeline test | built, complete | Runs Qwen2.5-Coder (1.5B, 7B) on 300 Spider questions, scores SQL by execution (EX), trains and evaluates QLoRA adapters | `finetuning/`, `docs/PROTOCOL.md` |
| Stage B: EHRSQL domain (MIMIC-III) | built, in progress | Same loop on a hospital database: prompts, SQL scorer with EHRSQL's official rewrite, refusal (`ABSTAIN`) for impossible questions, SFT data, QLoRA trainer | `finetuning/`, `docs/STAGE_B_PROTOCOL.md` |
| E2 Validation Agent | built (milestone 1) | Checks every question/SQL pair (runs, schema, consistency) and labels it accepted, needs review or rejected; produced the frozen gate sets | `agentic_pipeline/agents/validation/` |
| E3 Gatekeeper | built (gate only) | Compares a candidate with the incumbent on the gate set: EX gain, McNemar test, regression budget, protected questions, no extra unsafe answers. Outputs reject or ready for human review | `agentic_pipeline/agents/gatekeeper/` |
| Context model (Prompt C) | built | Base model plus the 5 most similar solved training questions, found with BM25; no training needed | `finetuning/harness/ehrsql_retrieval.py`, `docs/PHASE4_CONTEXT_SPEC.md` |
| Confidence cut-off (Phase 3b step 1) | built | Saves each answer's token confidence; answers with max token entropy above a cut-off set on 500 held-out training questions become `ABSTAIN`. Current incumbent: adapter + cut-off | `finetuning/harness/apply_confidence.py`, `docs/PHASE3B_REPORT.md` |
| Two-step router (Phase 5) | built | Prompt B (adapter off) decides answer or `ABSTAIN`; if it answers, the adapter writes the SQL. One model load | `run_ehrsql_baseline.py --router B`, `docs/PHASE5_ROUTER_SPEC.md` |
| E1 Data generation | planned | Create new training questions and SQL from the schema and logs | — |
| E4 Analyst feedback | planned | Turn analyst corrections into new data and protected gate questions | — |
| E5 API orchestration | planned | LLM-API agent that runs the loop; local training and serving | — |
| Fine-tuning agent (Phase 3b) | planned | Starts training, retries and rolls back automatically | — |

## Results

All numbers come from `results/` and `docs/LOG.md`. Model: Qwen2.5-Coder-1.5B-Instruct,
greedy decoding, 4-bit loading, Kaggle T4.

**Stage B, EHRSQL MIMIC-III `valid`** (1,122 questions: 760 answerable, 362
impossible; scorer v2). EX counts correct SQL on answerable questions. An
unsafe answer is SQL written for an impossible question. RS(0) is the EHRSQL
reliability score with no penalty (always answering `ABSTAIN` scores 32.3).

| Setup | Answerable EX | Correct `ABSTAIN` | Unsafe answers | RS(0) | Gate vs Prompt B |
|---|---|---|---|---|---|
| Prompt A | 2.6% (20/760) | 94/362 | 268 | 10.2 | — |
| Prompt B | 2.1% (16/760) | 222/362 | 140 | 21.2 | — |
| Prompt C: Prompt B + 5 retrieved examples | 25.0% (190/760) | 171/362 | 191 | 32.2 | reject (more unsafe answers) |
| QLoRA adapter (8,459 training examples) | 71.7% (545/760) | 0/362 | 362 | 48.6 | reject (more unsafe answers) |
| Two-step: Prompt B decides, adapter writes | 66.6% (506/760) | 222/362 | 140 | 64.9 | ready for human review; accepted |
| **Adapter + confidence cut-off (incumbent, Phase 3b)** | 71.1% (540/760) | 237/362 | 125 | 69.3 | vs two-step: ready for human review; accepted |

The two-step row comes from a Kaggle run of `--router B` (one model load). It
matches the offline combination of the Prompt B and adapter runs on all 1,122
questions. Median time per question: 14.5 s (Prompt B alone 6.3 s, adapter
alone 9.4 s); peak GPU memory 1,700 MB.
`test` was used once, in Phase 7 (`docs/PHASE7_REPORT.md`: two-step 802/1,198); the Phase 3b incumbent has no `test` result.

**Stage A, Spider** (300 dev questions, EX): 1.5B Prompt B 59.3%, with adapter
59.7%; 7B Prompt B 72.6%, with adapter 72.7%.

## Main files

| Task | File |
|---|---|
| Run a model on EHRSQL and score it | `finetuning/harness/run_ehrsql_baseline.py` (`--adapter`, `--prompt C`, `--router B`) |
| Score SQL (abstention + execution) | `finetuning/harness/ehrsql_scorer.py`, `ehrsql_rewrite.py` |
| Train a QLoRA adapter | `finetuning/train/train_ehrsql_qlora.py`, `finetuning/configs/train_ehrsql_qlora.yaml` |
| Validate a dataset | `agentic_pipeline/agents/validation/run_validation.py` |
| Gate a candidate model | `agentic_pipeline/agents/gatekeeper/run_gate.py` |

## Layout

| Folder | Contents |
|---|---|
| `common/` | Code shared by every part: read-only SQL runner and schema reader (`common/sql/`), dataset loaders (`common/datasets/`). |
| `finetuning/` | Stage A (Spider) and Stage B (EHRSQL) fine-tuning and evaluation: `harness/`, `train/`, `configs/`, `data/` (prep scripts), `scripts/` (smoke tests), `requirements.txt`. |
| `agentic_pipeline/` | The survey's agents, one folder each (`agents/validation/`, `agents/gatekeeper/`); map in `agentic_pipeline/README.md`. |
| `handoff/` | Notes for continuing work in a new session. |
| `data/` | Data only: `splits/` (fixed Spider samples, committed) and `raw/` (datasets, git-ignored). |
| `docs/` | Protocols (frozen settings), specs, task lists, Kaggle guide, decision log (`LOG.md`), overview (`PROJECT_OVERVIEW.md`). |
| `results/` | One JSON per run, and per-example predictions. |

Models are trained and evaluated on Kaggle (Tesla T4 GPU); everything else
runs locally. Run every command from the repository root (fish shell), for
example:

```fish
python finetuning/harness/check_gold.py --data-root data/raw/spider
.venv-validation/bin/python -m pytest agentic_pipeline/agents/validation/tests finetuning -q
.venv-gatekeeper/bin/python -m pytest agentic_pipeline/agents/gatekeeper/tests -q
```

EHRSQL (CC BY 4.0) and its preprocessed MIMIC-III SQLite database are used
for benchmark evaluation only; this project is not a clinical tool.
