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

## Terms used in this README

**The task and the model**

| Term | Plain meaning |
|---|---|
| SQL | The language used to ask a database for data (for example `SELECT count(*) FROM patients`). |
| Text-to-SQL | Turning a plain-English question into the SQL that answers it. |
| LLM / SLM | Large / small language model. Here the SLM is **Qwen2.5-Coder-1.5B-Instruct**, an open model with 1.5 billion parameters that runs on one GPU. |
| Prompt | The instructions given to the model with each question. **Prompt A** and **Prompt B** are two wordings of the same task (B, the frozen one, tells the model to use only the given tables and columns). **Prompt C** = Prompt B plus 5 similar solved training questions. |
| Fine-tuning | Extra training of a model on our own examples so it learns this database. |
| QLoRA / adapter | A cheap way to fine-tune: the model stays as it is and a small add-on (the **adapter**, about 74 MB) is trained on top. QLoRA loads the model in a compressed 4-bit form to save memory. |
| SFT | Supervised fine-tuning: training on question → correct SQL pairs. |
| BM25 | A classic search method that ranks texts by shared words; used to find the 5 most similar training questions for Prompt C. |
| Context model | The model is given retrieved examples at answer time instead of being trained (Prompt C). |
| Greedy decoding | The model always picks its most likely next word, so the same input always gives the same output. |
| Token | A small piece of text (a word or part of a word); the model writes one token at a time. The output limit is 256 tokens. |

**Data**

| Term | Plain meaning |
|---|---|
| Spider | A public Text-to-SQL benchmark over many small databases (Stage A). |
| EHRSQL / MIMIC-III | EHRSQL is a public Text-to-SQL benchmark of hospital questions; MIMIC-III is the de-identified hospital database it uses (Stage B). |
| train / valid / test | The three official parts of a dataset: **train** to learn from, **valid** to compare ideas during development, **test** kept untouched for one final exam. Spider's comparison set is called **dev**. |
| Held-out slice | 500 `train` questions kept out of training, used to set the confidence cut-off. |
| Answerable / impossible question | An impossible question asks for something the database does not hold (for example a patient's address); the right output is the word `ABSTAIN`. |
| `ABSTAIN` | The model's refusal: "this database cannot answer that". |
| Gold SQL | The reference SQL that comes with each question. |

**Scores**

| Term | Plain meaning |
|---|---|
| EX (execution accuracy) | The share of answerable questions whose SQL, when run, returns the same rows as the gold SQL. The main metric. |
| Scorer v2 | Our scorer after adopting EHRSQL's official rewrite step: before running, both the gold and the predicted SQL are rewritten the way EHRSQL's own evaluator does it (for example, "now" becomes a fixed date inside the database's 2100–2105 range, and the vital-sign range columns are filled in). Without it most gold queries returned empty results. |
| Correct `ABSTAIN` | Impossible questions the model correctly refused. |
| Unsafe answer | SQL written for an impossible question: the model answers something it should have refused. |
| RS(0), RS(5), RS(10) | EHRSQL's reliability score, out of 100: +1 for each correct SQL or correct refusal, 0 for refusing an answerable question, and −0, −5 or −10 for each wrong answer or unsafe answer. RS(0) has no penalty; with penalties, mistakes cost more than right answers earn. Always answering `ABSTAIN` scores 32.3 on `valid`. |

**Comparing models**

| Term | Plain meaning |
|---|---|
| Incumbent / candidate | The incumbent is the current best setup (the champion); a candidate is a new setup trying to replace it. |
| Gate set | A fixed exam of 741 answerable + 362 impossible `valid` questions, checked by the Validation Agent; every candidate takes the same exam. |
| Gatekeeper | The component that compares candidate and incumbent on the gate set with fixed rules R1–R5 and outputs "reject" or "ready for human review" (a person decides). |
| Regression | A question the incumbent got right and the candidate gets wrong. The **regression budget** (R3) allows at most 5%. |
| McNemar test | A statistical test on the questions where the two setups disagree; a small p-value (below 0.05) means the gain is unlikely to be luck. |
| Two-step router | Two passes per question: Prompt B with the adapter switched off decides "answer or `ABSTAIN`"; if it answers, the adapter writes the SQL. |
| Confidence cut-off | While writing, the model gives each token a probability. **Max token entropy** measures how torn it was at its most uncertain token; above 1.0838 the answer is replaced by `ABSTAIN`. |
| E1–E5 | The survey's five components: E1 data generation, E2 validation, E3 gatekeeper, E4 analyst feedback, E5 orchestration. |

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
Terms are explained under "Terms used in this README" above.

| Setup | Answerable EX | Correct `ABSTAIN` | Unsafe answers | RS(0) | Gate result |
|---|---|---|---|---|---|
| Prompt A | 2.6% (20/760) | 94/362 | 268 | 10.2 | — |
| Prompt B | 2.1% (16/760) | 222/362 | 140 | 21.2 | — |
| Prompt C: Prompt B + 5 retrieved examples | 25.0% (190/760) | 171/362 | 191 | 32.2 | vs Prompt B: reject (more unsafe answers) |
| QLoRA adapter (8,459 training examples) | 71.7% (545/760) | 0/362 | 362 | 48.6 | vs Prompt B: reject (more unsafe answers) |
| Two-step: Prompt B decides, adapter writes | 66.6% (506/760) | 222/362 | 140 | 64.9 | vs Prompt B: ready for human review; accepted |
| **Adapter + confidence cut-off (incumbent, Phase 3b)** | 71.1% (540/760) | 237/362 | 125 | 69.3 | vs two-step: ready for human review; accepted |

The two-step row comes from a Kaggle run of `--router B` (one model load). It
matches the offline combination of the Prompt B and adapter runs on all 1,122
questions. Median time per question: 14.5 s (Prompt B alone 6.3 s, adapter
alone 9.4 s); peak GPU memory 1,700 MB.
`test` was used once, in Phase 7 (`docs/PHASE7_REPORT.md`: two-step 802/1,198); the Phase 3b incumbent then had one report-only `test` run: 862/1,198 (72.0%), unsafe 201 of 588 (`docs/PHASE3B_REPORT.md`). `test` is now closed.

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
