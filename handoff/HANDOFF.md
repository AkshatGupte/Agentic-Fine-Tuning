# Project Handoff (2026-12-09) — start of Phase 3

Start here in a new session. This file holds the **project-level** state and
the plan. Validation Agent details stay in `handoff/VALIDATION_HANDOFF.md`;
the Gatekeeper's rules are in `agentic_pipeline/agents/gatekeeper/docs/SPEC.md`.
The previous version of this file (Phase 1 start) is in Git history.

**Where we left off:** Phase 1 (gate set) and Phase 2 (Gatekeeper, PR #3) are
done and on `main`. A Project Map website was built (branch
`docs/project-map`, pushed, **PR not yet merged** on 2026-12-09). **Next:
Phase 3 — Stage B3: train the EHRSQL QLoRA adapter on Kaggle and gate it
against Prompt B.** Phase 3 step 1 (decisions) is done on branch
`stage-b/b3-adapter`; plan updated with Phases 4–9 (LOG 2026-12-09 plan
entry). No code, Kaggle run or training yet.

## 0. First actions in the new session

1. Read, in order: `CLAUDE.md`, this file, `docs/STAGE_B_PROTOCOL.md`,
   `docs/STAGE_B_TASKS.md` (Step B3), `agentic_pipeline/agents/gatekeeper/docs/SPEC.md`,
   `docs/KAGGLE.md`, and the `docs/LOG.md` entries from 2026-10-28 onward.
2. Check state (fish):
   ```fish
   cd ~/Projects/Agentic-Fine-Tuning
   git switch main; git fetch origin; git status -sb
   git log --oneline -3 origin/main     # cd13fdd (PR #3), unless the project-map PR was merged since
   git branch -a                        # docs/project-map: merged yet?
   ```
3. Run the tests and checks:
   ```fish
   .venv-validation/bin/python -m pytest agentic_pipeline/agents/validation/tests finetuning -q   # 146 passed
   .venv-gatekeeper/bin/python -m pytest agentic_pipeline/agents/gatekeeper/tests -q             # 54 passed
   python3 docs/project-map/check_map.py      # only if the project-map PR is merged: 0 problems
   ```
4. Report any mismatch, then raise the **open decisions in section 5.3** before
   any code or Kaggle work.

## 1. Project in one paragraph

Final-year project implementing the team's survey *An Agentic Framework for
Automated, Per-Organization Fine-Tuning of Small Language Models for
Text-to-SQL*. Loop: data generation (E1) → validation (E2) → fine-tuning →
gatekeeper (E3) → deployed local model → analyst feedback (E4); E5 = API
orchestration with local training and serving. Built so far: Stage A (Spider,
complete), Stage B (EHRSQL, baselines + training data + trainer; **no
training run yet**), Validation Agent (E2, M1), frozen gate sets, Gatekeeper
(E3, gate only). Never describe the framework as implemented or evaluated
beyond what is built.

## 2. Repository state (2026-12-09)

- `main` at `cd13fdd` (= `origin/main`): Phase 1 commits, LOG decision
  `e430da9`, Gatekeeper merged via PR #3.
- `docs/project-map` (4 commits, last `eb5d6f2`): pushed, PR not merged.
  Adds only `docs/project-map/` (no other file touched).
- Environments: `.venv-validation/` (Python 3.11; also runs the 27 Stage A/B
  tests), `.venv-gatekeeper/` (Python 3.11, PyYAML, pytest). No local
  training environment: training and model evaluation run on Kaggle.
- Local data: `data/raw/spider/`, `data/raw/ehrsql/dataset/ehrsql/`
  (`mimic_iii.sqlite`, train/valid/test.json) — official sources, git-ignored.
  `data/sft/` does **not** exist locally.
- `survey_paper.pdf` and `validation_reports/` are git-ignored on purpose.

## 3. Decisions in force

| Topic | Decision | Where |
|---|---|---|
| Stage B frozen settings | Prompt B; Qwen2.5-Coder-1.5B-Instruct; greedy, 256 new tokens; seed 42; 10 s SQL timeout; 4 gold failures per split excluded | `docs/STAGE_B_PROTOCOL.md`, `finetuning/configs/ehrsql.yaml` |
| Stage B3 training data | **8,459 records**: the 8,959 SFT records minus a 500-record held-out train slice (seed 42, from the 8,731 Validation-`accepted` ones). Replaces "all 8,959" (same day) | LOG 2026-12-09 plan entry |
| Tuning data | All tuning (retrieval, any adapter choice) on the train slice; `valid` for gating only; adapter = final checkpoint, no selection | LOG 2026-12-09 plan entry |
| `test` | Not run in Phase 3. Phase 7 runs all four configs once, Prompt B re-run must reproduce 107/1,194 | LOG 2026-12-09 plan entry |
| Adapter gate | Rules R1–R5 unchanged; abstention-credit question stays open in general | LOG 2026-12-09 plan entry |
| Branch | `stage-b/b3-adapter` | LOG 2026-12-09 plan entry |
| QLoRA settings | `finetuning/configs/train_ehrsql_qlora.yaml`: r 16, alpha 32, dropout 0.05, lr 2e-4, 2 epochs, batch 1 × accumulation 16, max length 2,048, 4-bit, fp16, seed 42 | config |
| Gate rules | R1 EX gain ≥ +1 pp · R2 one-sided exact McNemar p < 0.05 · R3 regressed ≤ 5% of answerable · R4 protected set (empty) · R5 unsafe answers must not increase | Gatekeeper SPEC |
| Gate set | `results/2026-12-08_gate_set_ehrsql_valid.json`: 741 answerable + 362 impossible; `test` never used for gate decisions | LOG 2026-12-08 |
| Human step | `ready_for_human_review` → a person reviews the regressed IDs before any "promote" | SPEC |
| Validation rules | `CONSISTENCY_UNRESOLVED` and `scalar_subquery_cardinality` are warnings | LOG 2026-12-08 |

## 4. Plan

| # | Phase | Status |
|---|---|---|
| 1 | Validate EHRSQL train + test; freeze the gate set | done 2026-12-08 |
| 2 | Gatekeeper (E3): spec → build → tests → real runs | done 2026-12-09 (PR #3) |
| — | Project Map website (docs only) | done 2026-12-09; PR pending |
| **3** | **Stage B3: train EHRSQL adapter on Kaggle, gate it against Prompt B on `valid`** | **in progress (step 1 done)** |
| 4 | Context model: base + retrieval (schema cards, glossary, example pairs); store from the 8,459 train records; tuned on the slice; retrieval recall logged | later |
| 5 | Hybrid: adapter + the same retrieval; `valid`; same Gatekeeper | later |
| 6 | Freeze all configs; write the winning rule before any `test` run | later |
| 7 | Final exam: Prompt B, adapter, context, hybrid each answer `test` once; EX, abstention, regressions vs Prompt B (report-only script), latency, GPU memory, training time; error analysis of 30–50 failures per config | later |
| 8 | Validation M3: meaning checks (local only). Runs before Phase 6 if it would change which records count | later |
| 9 | E2 evaluation experiment | later |

Objective (user, 2026-12-09): pick the most practical setup for real-world use,
judged on accuracy, stability, adaptability and cost together.

E1, E4, E5 and Gatekeeper rollback/retry: not before 1–9. Process for every
phase: user reads the matching survey section → one-page spec → approval →
small steps with tests → real run → LOG entry → report and wait.

## 5. Phase 3 in detail

### 5.1 Goal

Train one QLoRA adapter for Qwen2.5-Coder-1.5B-Instruct on 8,459 Prompt-B
EHRSQL training records (8,959 minus the 500-record held-out slice), then
score it on EHRSQL `valid` and **gate it** (incumbent = Prompt B base model).
The `test` run moves to Phase 7 (all configs together).

Survey reading for the user: §VI-B 3 (Model Fine-Tuning) and 5 (Gatekeeper).

### 5.2 What exists (verified 2026-12-09)

| Piece | File | State |
|---|---|---|
| SFT builder | `finetuning/train/make_ehrsql_sft_data.py` | ran on Kaggle 2026-11-10: 8,959 kept, 359 dropped (`results/2026-11-10_stageb3_ehrsql_mimic_iii_sft_prep.json` lists the dropped IDs) |
| Trainer | `finetuning/train/train_ehrsql_qlora.py` (`--config`, `--data-file`, `--output-dir`, `--resume`, `--smoke`) | unit-tested; **never run** |
| Incumbent predictions on `valid` | `results/predictions/stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid.jsonl` | 1,122 lines |
| Gatekeeper | `agentic_pipeline/agents/gatekeeper/run_gate.py` | built, 54 tests |

Reference numbers (from `results/`; the adapter must be compared with these):

| Run | Number |
|---|---|
| Prompt B, `valid`, full split | EX 70/756 (9.3%), valid SQL 159/760, correct abstention 222/362, unsafe 140 |
| Prompt B, `valid`, gate set | EX 70/741; unsafe 140 of 362 impossible (`results/2026-12-09_gate_ehrsql_1.5b_promptA_vs_promptB.json`) |
| Prompt B, `test` | EX 107/1,194 (9.0%), valid SQL 251/1,198, correct abstention 232/588, unsafe 356, unnecessary abstentions 119 |

### 5.3 Gaps and open decisions (raise before building)

1. **No code evaluates an EHRSQL adapter.** `finetuning/harness/run_ehrsql_baseline.py`
   has no `--adapter` option (its result records `"adapter": None`), and
   `finetuning/train/eval_adapter.py` is Spider-only. Phase 3 needs a small
   Stage B code addition (e.g. an `--adapter` option that loads base + adapter
   the way `eval_adapter.py` does, with identical prompt, generation, scoring
   and output format). This changes Stage B code → **spec + user approval +
   LOG entry**; Stage B settings stay frozen.
2. **Training data must be found or rebuilt.** The SFT JSONL was written on
   Kaggle (`data/sft/ehrsql_mimic_iii_prompt_b.jsonl`, git-ignored) and is not
   on this machine. On 2026-12-08 the Kaggle copies of the raw data were found
   gone. Ask the user to check which private Kaggle datasets still exist
   (EHRSQL `ehrsql-mimic-iii-stage-b`, the SFT data, `stage-a-sql-adapters`).
   If the SFT data is gone, rebuild it with `make_ehrsql_sft_data.py` and check
   that it reproduces 8,959 kept / the same 359 dropped IDs. Rebuilding needs
   the tokenizer (a model download): **ask first**.
3. **`valid` before `test`.** The B3 task list only names a test evaluation;
   the gate needs `valid` predictions. `docs/STAGE_B_PROTOCOL.md` §3 allows
   `valid` for "development evaluation". Suggested order: `valid` → gate →
   test once. Confirm with the user and record it in the LOG.
4. **Abstention credit (LOG open question, 2026-12-09).** The gate gives no
   credit for fewer unsafe answers (R5 only blocks an increase); Prompt A →
   Prompt B was rejected although unsafe answers fell 268 → 140. Decide
   before gating the adapter whether the rules stay as they are. Do not decide
   alone; any rule change needs a SPEC update, tests and a LOG entry.
5. **Kaggle instructions.** `docs/KAGGLE.md` has no Stage B training or
   evaluation cells. Notebook cells must use the 2026-12-08 paths
   (`finetuning/...`). Training run time on Kaggle has never been recorded;
   do not estimate it as a fact.
6. **Branch name.** Agent work uses `feature/<agent>-agent`; Stage B work has
   no branch convention yet. Ask (e.g. `stage-b/b3-adapter`).

### 5.4 Suggested steps (each: report and wait)

Decisions 5.3 (1–6) were answered on 2026-12-09 (LOG plan entry): 1 `--adapter`
option, 2 datasets still on Kaggle (checked: see step 4),
3 `valid` only in Phase 3, 4 rules unchanged, 5 complete Kaggle cells in step 4,
6 branch `stage-b/b3-adapter`.

| Step | Content | Who / where |
|---|---|---|
| 1 | Decisions 5.3 (1–6) | done 2026-12-09 |
| 2 | One-page spec: `--adapter`, measurement (GPU type, median/p95 latency without warm-up, peak GPU memory, training time), held-out slice + 8,459-record SFT file → approval | local |
| 3 | Build it with tests and a CPU smoke run; LOG entry | local |
| 4 | Kaggle prep: data checked 2026-12-09 (checksums match; SFT file `dataset-json` has 8,959 lines; checkpoint-700 is an unlogged partial run on 8,959 records, not used). Filter the SFT file to 8,459 and verify; complete `KAGGLE.md` Stage B cells | user + local |
| 4b | Sort 20–30 Prompt B `valid` failures by cause; LOG the breakdown (diagnostic only) | local |
| 5 | Training run on Kaggle (fresh, final checkpoint); save adapter + `adapter_info.json` as a private Kaggle dataset; record settings and time | user on Kaggle |
| 6 | Adapter on `valid` (Kaggle) → result JSON + predictions into `results/` | user on Kaggle |
| 7 | Gate locally (command below); person reviews the regressed IDs | local |
| 8 | **On hold until Phase 7** (adapter on `test`) | — |

Gate command for step 7 (fish; fill in the candidate file name):

```fish
.venv-gatekeeper/bin/python -m agentic_pipeline.agents.gatekeeper.run_gate \
    --source ehrsql --split valid \
    --incumbent results/predictions/stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid.jsonl \
    --candidate results/predictions/<adapter valid predictions>.jsonl \
    --gate-set results/2026-12-08_gate_set_ehrsql_valid.json \
    --run-name ehrsql_1.5b_promptB_vs_adapter
```

The candidate file must have the same line format as the Stage B prediction
files (`id`, `question`, `correct`, `is_impossible`, `gold_failed`,
`unsafe_answer`, ...) and all 1,122 `valid` IDs, or the gate refuses it.

## 6. Known discrepancies (not fixed; user's call)

- `docs/PROJECT_OVERVIEW.md` §8 still lists the Gatekeeper as not started.
- `CLAUDE.md` still names the deleted branch `feature/validation-agent` under
  "Current work".
- The one-off script that generated the gate sets is not in the repository
  (each gate-set file records its source run).
- The root `README.md` does not link the Project Map.

## 7. Working with this user

- Shell is **fish**; give fish-compatible commands.
- Output style: the `/i-have-adhd` skill (`~/.claude/skills/i-have-adhd`).
  Invoke it at session start if the user asks; it persists for the session.
  Lead with the next action, numbered steps, restate status ("phase 3, step 2
  of 8"), concrete time estimates, end with one next action, plain words.
- State things directly; never phrase answers as "it is not X, it is Y".
- Ask before downloading data or models, installing packages, committing,
  pushing. The user pushes and opens PRs themselves (or asks you to).
- One step at a time: finish, report, wait.
- Never invent numbers; every number comes from a run or a file.
- Explain new terms with simple analogies (the user liked the exam analogy:
  gate set = fixed exam, regression = a question the old model got right and
  the new one gets wrong).
