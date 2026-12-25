# Project Overview

An agentic framework that fine-tunes a small language model to turn questions
into SQL for one organization's database.

> Written 2026-12-07 from the repository's own documents (`AGENTS.md`,
> `CLAUDE.md`, `docs/PROTOCOL.md`, `docs/STAGE_B_PROTOCOL.md`, `docs/LOG.md`,
> `agentic_pipeline/`). All numbers come from `docs/LOG.md` and `results/`.
> The task list is in [`FEATURES_AND_TASKS.md`](FEATURES_AND_TASKS.md).
> Updated 2026-12-19 (Stage B results, status).

---

## 1. Problem statement

People in an organization (analysts, managers, clinicians) need answers that sit
in a database, but most of them cannot write SQL. Large language models can
turn a question into SQL ("Text-to-SQL"), but using a large hosted model has
three problems for an organization:

1. **Privacy:** the database structure and sometimes its data must be sent to
   an outside company.
2. **Cost:** every question is a paid API call.
3. **Fit:** a general model does not know the organization's own tables,
   column names, and habits, so it makes mistakes on them.

A **small language model** (under 10 billion parameters) can run on the
organization's own hardware, which solves privacy and cost. But out of the box
it is much weaker. It needs to be **fine-tuned** (trained further) on examples
from that organization's database. Doing that by hand for every organization
is slow and error-prone: someone has to make training examples, check that
they are correct, train, test, decide whether the new model is better, and
keep improving it from user feedback.

**The project's question:** can this whole cycle be automated by a set of
cooperating software agents, so each organization gets its own accurate,
private Text-to-SQL model?

## 2. Proposed solution

The team's survey, *An Agentic Framework for Automated, Per-Organization
Fine-Tuning of Small Language Models for Text-to-SQL: A Survey and Proposal*,
proposes a loop of agents. **The survey proposes this framework; it has not
been fully implemented or evaluated.** This repository is the first
implementation, built one piece at a time.

```text
Schema + SQL logs -> Data generation (E1) -> Validation (E2) -> Fine-tuning
        ^                                                          |
        |                                                          v
 Analyst feedback (E4) <- Deployed local SLM <- promote <- Gatekeeper (E3)
```

| Part | What it does (simple words) |
|---|---|
| **Data generation (E1)** | Makes training examples (question + SQL) from the organization's schema and past SQL. |
| **Validation (E2)** | Checks every example before it is used; rejects broken ones and flags doubtful ones for a person. |
| **Fine-tuning** | Trains the small model on the accepted examples (QLoRA, see section 3). |
| **Gatekeeper (E3)** | Tests the new model and only promotes it if it is better; can roll back or retry. |
| **Analyst feedback (E4)** | Collects corrections from real users and feeds them back as new examples. |
| **E5** | How the agents are run: cloud-API agents coordinate, while training and serving stay local. |

**Main measure of success:** execution accuracy (EX), defined below.

## 3. Words used in this project

| Word | Meaning |
|---|---|
| **Text-to-SQL** | Turning a question in plain language into an SQL query that answers it. |
| **SLM** | Small language model; here under 10B parameters, e.g. Qwen2.5-Coder 1.5B or 7B. |
| **Schema** | The structure of a database: its tables, columns, and links between tables. |
| **Prompt** | The text given to the model: instructions, the schema, and the question. |
| **Prompt-only baseline** | The base model with a good prompt and no training; what fine-tuning must beat. |
| **Fine-tuning** | Training an existing model further on new examples. |
| **LoRA / QLoRA** | A cheap way to fine-tune: train a small add-on (an *adapter*) instead of the whole model. QLoRA also stores the base model in 4-bit to save memory. |
| **Adapter** | The small trained add-on file produced by LoRA; loaded on top of the base model. |
| **Gold SQL** | The reference (correct) SQL that comes with each dataset example. |
| **EX (execution accuracy)** | Share of questions where running the model's SQL gives the same rows as running the gold SQL. |
| **Valid SQL rate** | Share of model outputs that run without an error (right or wrong). |
| **Split** | A fixed part of a dataset: train (to learn from), dev/validation (to choose settings), test (final, untouched score). |
| **Frozen setting** | A setting fixed on purpose so results stay comparable; changed only with a written reason. |
| **Impossible question** | A question the database cannot answer (EHRSQL); the model must answer `ABSTAIN`. |
| **Abstention** | The model refusing with `ABSTAIN` instead of guessing SQL. |
| **Smoke test** | A tiny, fast run (a few examples, on a laptop CPU) to check code works before a real GPU run. |
| **Kaggle** | Free cloud notebooks with GPUs, where the real training and evaluation runs happen. |

## 4. How it is being built: three parts so far

The work is split into stages. Each stage finishes, is recorded in
`docs/LOG.md`, and keeps its settings frozen.

### 4.1 Stage A: pipeline test on Spider (complete)

**Goal:** prove the whole fine-tuning pipeline works end to end on a standard
benchmark before any agent is built.

- **Data:** Spider (Yale, CC BY-SA 4.0), a public Text-to-SQL benchmark with
  many small SQLite databases. Fixed samples: `train_sft` (3,000 training
  examples) and `dev_eval` (300 scoring examples), drawn once with seed 42.
- **Models:** Qwen2.5-Coder-1.5B-Instruct (development) and 7B (larger try).
- **What was compared:** two prompts (A plain, B with three fixed examples),
  then a QLoRA adapter trained with the chosen prompt.

**Results** (300 dev examples):

| Run | EX | Valid SQL |
|---|---|---|
| 1.5B, Prompt A | 12.7% (38/300) | 15.0% |
| 1.5B, Prompt B (frozen) | 59.3% (178/300) | 77.7% |
| 1.5B, Prompt B + adapter | 59.7% (179/300) | 85.0% |
| 7B, Prompt B | 72.6% (217/299) | 95.3% |
| 7B, Prompt B + adapter | 72.7% (218/300) | 94.0% |

**What it showed:** the pipeline works, and the 7B model fits on a Kaggle GPU.
The prompt made the largest difference. The adapters raised valid SQL (1.5B)
but the EX gains are one example and not conclusive.

### 4.2 Stage B: one realistic domain, EHRSQL / MIMIC-III (in progress)

**Goal:** test whether prompting and fine-tuning help in a single realistic
domain: hospital records.

- **Data:** EHRSQL v1.5.0, MIMIC-III subset (CC BY 4.0), with its official
  splits unchanged: train 9,318; validation 1,122 (362 impossible); test
  1,786 (588 impossible). Benchmark use only; not for clinical decisions.
- **New rule:** impossible questions must get exactly `ABSTAIN`. SQL for them
  counts as an **unsafe answer**; `ABSTAIN` for an answerable question counts as
  an **unnecessary abstention**. These are reported separately from EX.
- **Gold problems found:** four gold queries per evaluation split fail on the
  supplied database (missing columns); they are excluded the same way in every
  run (`finetuning/configs/ehrsql.yaml`).

**Results so far** (1.5B model), scorer v1 (before 2026-12-12):

| Run | Answerable EX | Valid SQL | Correct abstention | Unsafe answers |
|---|---|---|---|---|
| Prompt A, validation | 9.1% (69/756) | 22.0% (167/760) | 26.0% (94/362) | 268 |
| Prompt B, validation (frozen) | 9.3% (70/756) | 20.9% (159/760) | 61.3% (222/362) | 140 |
| Prompt B, test | 9.0% (107/1,194) | 21.0% (251/1,198) | 39.5% (232/588) | 356 |

Since 2026-12-12 every run is scored with **scorer v2**, which applies
EHRSQL's official SQL rewrite before comparing results. Validation, scorer v2
(1.5B model):

| Run | Answerable EX | Correct abstention | Unsafe answers |
|---|---|---|---|
| Prompt A | 2.6% (20/760) | 94/362 | 268 |
| Prompt B (frozen) | 2.1% (16/760) | 222/362 | 140 |
| Prompt C (Prompt B + 5 retrieved train examples, no training) | 25.0% (190/760) | 171/362 | 191 |
| Adapter (QLoRA, Prompt B) | 71.7% (545/760) | 0/362 | 362 |
| Two-step: Prompt B decides, adapter writes (offline) | 66.6% (506/760) | 222/362 | 140 |

The adapter was trained in Phase 3 (8,459 records, 1,058 steps). The two-step
setup is the first candidate to pass the Gatekeeper; a Kaggle confirmation run
is in progress.

### 4.3 Validation Agent: survey component E2 (in development)

**Goal:** the first agent of the survey's loop. It checks Text-to-SQL examples
before they are used for training or evaluation, and gives each one a label:

| Label | Meaning |
|---|---|
| `accepted` | All required checks passed (warnings allowed). Training may use it if its role is `train`. |
| `rejected` | A definite error: missing field, broken SQL, unknown column, missing database, etc. |
| `needs_review` | The tools are unsure or found a possible meaning problem; a person decides. |

Principles from the survey that shape it:

- Running without error does **not** prove SQL is correct, and reference
  labels themselves can be wrong; doubtful cases go to `needs_review`.
- Test examples get the same checks as training examples but are never used
  for training or automatically repaired.
- It reports; it never changes the input or "fixes" reference SQL.
- No database rows or MIMIC-III data are sent to outside AI services.

Built on the open-source **Text2SQL Dataset Analyzer** (Apache-2.0, pinned
version), used as a library, with a thin layer of our own code. Status:
milestone M1 done (2026-12-08): tested on small test databases and run on
real Spider and EHRSQL data. On EHRSQL validation it rejected exactly the four
known broken gold queries and accepted all 362 impossible questions.

## 5. How it works (high level)

### 5.1 Evaluation pipeline (Stages A and B)

```text
question + database
   -> read the schema from the SQLite file      (common/sql/schema.py)
   -> build the frozen prompt                    (finetuning/harness/prompts.py, ...)
   -> model writes SQL (greedy, max 256 tokens)  (finetuning/harness/generate.py)
   -> clean the output (strip fences, first statement, or ABSTAIN)
   -> run predicted and gold SQL read-only, 10 s limit   (common/sql/executor.py)
   -> compare the rows -> correct / wrong / error type   (finetuning/harness/scorer.py, ...)
   -> result JSON in results/ + one line per example in results/predictions/
```

Rows are compared in order only when the gold SQL has `ORDER BY`; otherwise as
an unordered list. Floats are rounded to 6 decimals, and `1` equals `1.0`.

### 5.2 Training pipeline

```text
training split
   -> build {prompt, SQL} pairs with the frozen prompt; drop examples that are too long
      (finetuning/train/make_sft_data.py, ...)
   -> QLoRA training on Kaggle: 4-bit base model, LoRA rank 16, loss on SQL tokens only
      (finetuning/train/train_qlora.py, ...)
   -> adapter + adapter_info.json saved as a private Kaggle dataset
   -> evaluate the adapter with the same pipeline as 5.1   (finetuning/train/eval_adapter.py)
```

### 5.3 Validation Agent pipeline

```text
dataset file (Spider / EHRSQL)
   -> Adapter: rewrite into one shared record shape, set role train/test   (adapters.py)
   -> Integrity check: fields, types, empty question, SQL present, one read-only statement,
      duplicate IDs                                                         (integrity.py)
   -> Database check: file exists, opens, has tables                       (run_validation.py)
   -> Analyzer on a temporary copy of the databases:
        our integrity guard -> schema -> syntax -> question/SQL consistency
        -> antipatterns (known SQL mistakes) -> run the query (read-only, 10 s)
   -> Verdict: six checks -> accepted / rejected / needs_review             (verdict.py)
   -> validation_reports/<run>/results.jsonl + summary.json
```

An interactive diagram is in `walkthrough-validation-architecture.html`.

## 6. Repository map

| Folder / file | Contents |
|---|---|
| `AGENTS.md`, `CLAUDE.md` | Rules for coding assistants working on the project. |
| `docs/` | Protocols (frozen settings), task lists, Kaggle guide, decision log, this overview. |
| `common/` | Code shared by every part: read-only SQL runner and schema reader (`sql/`), dataset loaders (`datasets/`). |
| `finetuning/` | Stage A/B: `harness/` (prompts, generation, scorers, baselines), `train/` (data builders, QLoRA trainers, adapter evaluation), `configs/`, `scripts/`, `data/` (prep scripts). |
| `data/` | Data only: `splits/` holds the fixed Spider samples; `raw/` (datasets) is not in Git. |
| `results/` | One JSON per run, and per-example predictions. |
| `agentic_pipeline/` | The survey's agents, one folder each. Now: `agents/validation/`, `agents/gatekeeper/`. |
| `handoff/` | Notes for continuing work in a new session. |

## 7. Working rules

- **Frozen settings:** prompts, metric, seeds (42), splits, and timeouts stay
  fixed; any change is written in `docs/LOG.md` with a reason.
- **Fair comparisons:** same split, prompt, and generation settings; counts
  shown next to percentages; small gaps are not over-claimed.
- **Safe SQL:** read-only database access, one `SELECT`/`WITH` statement, 10 s
  limit.
- **Reproducible:** every run writes a result file with its settings and Git
  commit. Every script has a smoke-test mode.
- **Environment:** code is written and smoke-tested locally; real GPU runs
  happen on Kaggle. Each agent has its own Python environment
  (`.venv-<agent>/`) and its own Git branch (`feature/<agent>-agent`).
- **Honesty:** no invented results; the survey framework is described as
  proposed until it is built and measured.

## 8. Current status and next steps (2026-12-24)

| Part | Status | Next |
|---|---|---|
| Stage A (Spider) | Complete | — |
| Stage B (EHRSQL) | Phases 3–7 done; final exam on `test`: two-step setup 802/1,198 vs Prompt B 24/1,198, wins (`PHASE7_REPORT.md`). Phase 3b step 1: adapter + confidence cut-off is the incumbent (valid 540/760, unsafe 125; `PHASE3B_REPORT.md`) | Optional: raise the 256-token output limit; Phase 3b step 2 (generated impossible questions) postponed |
| Validation Agent (E2) | M1 done (2026-12-08) | M3 (meaning checks) is Phase 8 |
| Gatekeeper (E3) | Built (55 tests); gates every candidate against the incumbent (now adapter + confidence cut-off) | — |
| Data generation (E1), Feedback (E4) | Planned | Not started; each gets its own folder and branch when work starts |

## 9. Sources in this repository

- Stage A: [`PROTOCOL.md`](PROTOCOL.md), [`TASKS.md`](TASKS.md)
- Stage B: [`STAGE_B_PROTOCOL.md`](STAGE_B_PROTOCOL.md), [`STAGE_B_TASKS.md`](STAGE_B_TASKS.md)
- Runs and decisions: [`LOG.md`](LOG.md), `results/`
- Kaggle: [`KAGGLE.md`](KAGGLE.md)
- Agents: [`../agentic_pipeline/README.md`](../agentic_pipeline/README.md)
- Validation Agent: [`../agentic_pipeline/agents/validation/docs/PLAN.md`](../agentic_pipeline/agents/validation/docs/PLAN.md),
  [`DATA_CONTRACT.md`](../agentic_pipeline/agents/validation/docs/DATA_CONTRACT.md)
