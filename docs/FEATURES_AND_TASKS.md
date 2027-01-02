# Features and Checklist

An overview of every feature in the project, with its status. The project
description is in [`PROJECT_OVERVIEW.md`](PROJECT_OVERVIEW.md); step-by-step
tasks stay in [`TASKS.md`](TASKS.md) (Stage A),
[`STAGE_B_TASKS.md`](STAGE_B_TASKS.md) (Stage B), and the Validation Agent's
[`PLAN.md`](../agentic_pipeline/agents/validation/docs/PLAN.md).

> Snapshot of 2026-12-07. Update a line when its status changes.

**Key:** `[x]` done · `[~]` in progress · `[ ]` to do

## Overview

| Part | What it delivers | Status |
|---|---|---|
| Stage A: Spider | A working fine-tuning and scoring pipeline, tested on a public benchmark | Complete |
| Stage B: EHRSQL MIMIC-III | The same pipeline on one realistic domain (hospital records), with safe refusals | In progress |
| Validation Agent (E2) | Checks every example and labels it accepted / rejected / needs_review | In progress |
| Data generation (E1) | Makes training examples from an organization's schema and SQL logs | Planned |
| Gatekeeper (E3) | Promotes a new model only if it is better; rolls back or retries | Planned |
| Analyst feedback (E4) | Turns user corrections into new examples | Planned |
| Orchestration (E5) | Runs the agents together, with training and serving kept local | Planned |

---

## Stage A: Spider pipeline test

- [x] **Fixed data samples:** 3,000 training and 300 scoring examples, chosen once with seed 42
- [x] **Schema reader:** reads table definitions straight from the SQLite file
- [x] **Safe SQL runner:** read-only, one SELECT/WITH statement, 10-second limit, error types
- [x] **EX scorer:** compares result rows (ordered only with ORDER BY; floats rounded); gold check at 100%
- [x] **Prompts and output cleaner:** Prompt A (plain) and Prompt B (with examples); B frozen
- [x] **Baseline runner:** model generates SQL for every example, scores it, writes result files
- [x] **QLoRA training:** training-data builder, trainer with resume and checkpoints, adapter metadata
- [x] **Adapter evaluation and comparison table**
- [x] **7B model support:** memory-saving settings; fits on a Kaggle GPU

## Stage B: EHRSQL MIMIC-III

- [x] **EHRSQL loader:** official splits, both nested and flat Kaggle layouts
- [x] **Safe refusals:** `ABSTAIN` for impossible questions; unsafe-answer and unnecessary-abstention metrics
- [x] **Gold-query exclusions:** four broken gold queries per split excluded the same way in every run
- [x] **Prompt choice:** two candidates compared on validation; Prompt B frozen
- [x] **Test baseline:** frozen prompt scored once on the untouched test split
- [x] **Training data:** 8,959 of 9,318 examples prepared with the frozen prompt
- [~] **QLoRA training:** trainer written; training run not yet done
- [ ] **Adapter evaluation on test:** compare with the test baseline
- [ ] **Optional 7B comparison:** only if approved after the 1.5B results

## Validation Agent (E2)

Milestone M1, deterministic checks:

- [x] **Dataset adapters:** Spider and EHRSQL rewritten into one shared record shape, with role train/test
- [x] **Integrity checks:** fields, types, empty question, missing or unexpected SQL, one read-only statement, duplicate IDs
- [x] **Database check:** missing, unreadable, or empty database
- [x] **SQL checks (reused analyzer):** schema, syntax, question–SQL consistency, antipatterns, execution
- [x] **Verdict:** one label per example; analyst-corrected examples go to review instead of rejection
- [x] **Report:** `results.jsonl` and `summary.json`, with time per check
- [x] **Command line and tests:** smoke mode; 119 tests on small test databases
- [x] **Real-data smoke run:** Spider `dev_eval` (300), `train_sft` (50), EHRSQL `valid` (1,122); results logged 2026-12-08

Later milestones:

- [ ] **Label quality (M2a):** estimate wrong reference labels in Spider using SQLDriller's published corrections
- [x] **Leakage check (M2b):** same question or SQL in both training and test data; report only, results logged 2026-12-25
- [ ] **Meaning checks (M3):** local-only semantic checks; approach to be chosen first
- [ ] **E2 evaluation:** noise-injection comparison of no filtering, confidence filtering, and execution filtering, with time and cost

Open decisions:

- [ ] Should `CONSISTENCY_UNRESOLVED` become `needs_review`? (after the real-data run)
- [ ] Do MIMIC-III terms forbid sending any of it to outside AI services? (before M3)

## Other agents (planned)

- [ ] **Data generation (E1)**
- [ ] **Fine-tuning as an automated agent step** (from the existing `finetuning/train/` code)
- [ ] **Gatekeeper with rollback and retry (E3)**
- [ ] **Analyst feedback loop (E4)**
- [ ] **Orchestration (E5)**
- [ ] **Deployed local model**
