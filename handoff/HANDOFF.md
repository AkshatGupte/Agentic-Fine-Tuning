# Project Handoff (2026-12-12) — Phase 3 in progress

Start here in a new session. Project-level state and plan. Validation Agent
details: `handoff/VALIDATION_HANDOFF.md`. Gatekeeper rules:
`agentic_pipeline/agents/gatekeeper/docs/SPEC.md`. Full history: `docs/LOG.md`.
Earlier versions of this file are in Git history.

**Where we left off:**
1. Phase 3 (Stage B3, EHRSQL adapter) is on branch `stage-b/b3-adapter`.
   Steps 1–4 and 4b are done and committed.
2. **Training is running on Colab** (step 5) and has been interrupted by
   timeouts: checkpoints 100 and 200 of 1,058 steps are saved on Google Drive;
   it continues with `--resume latest` (§6).
3. During the session a **scoring error affecting every Stage B EX number**
   was found and fixed ("scorer v2", §4). The fix is built and tested but
   **not committed yet**, and its result files are not written yet.

## 0. First actions in the new session

1. Read, in order: `CLAUDE.md`, this file, `docs/STAGE_B3_SPEC.md`,
   `docs/STAGE_B_SCORER_V2_SPEC.md`, `docs/STAGE_B_PROTOCOL.md`,
   `agentic_pipeline/agents/gatekeeper/docs/SPEC.md`, and the `docs/LOG.md`
   entries from 2026-12-09 onward.
2. Check state (fish):
   ```fish
   cd ~/Projects/Agentic-Fine-Tuning
   git switch stage-b/b3-adapter; git fetch origin; git status -sb
   git log --oneline -3          # top: 99a88d6 (step 4b); origin is at 971e977 unless pushed since
   git branch -a --no-merged origin/main   # docs/project-map and stage-b/b3-adapter (unless merged since)
   ```
   Expected uncommitted (scorer v2 + Phase 3b LOG entry): modified
   `docs/LOG.md`, `finetuning/configs/ehrsql.yaml`,
   `finetuning/harness/check_ehrsql_gold.py`, `finetuning/harness/ehrsql_scorer.py`,
   `finetuning/harness/run_ehrsql_baseline.py`; new
   `docs/STAGE_B_SCORER_V2_SPEC.md`, `finetuning/harness/ehrsql_rewrite.py`,
   `finetuning/harness/rescore_ehrsql.py`, `finetuning/harness/test_ehrsql_rewrite.py`;
   plus this file.
3. Tests:
   ```fish
   .venv-validation/bin/python -m pytest agentic_pipeline/agents/validation/tests finetuning -q   # 192 passed
   .venv-gatekeeper/bin/python -m pytest agentic_pipeline/agents/gatekeeper/tests -q             # 55 passed
   python3 docs/project-map/check_map.py      # only if the project-map PR is merged: 0 problems
   ```
4. Report any mismatch, then ask the user about training progress and start
   with §8 step A.

## 1. Project in one paragraph

Final-year project implementing the team's survey *An Agentic Framework for
Automated, Per-Organization Fine-Tuning of Small Language Models for
Text-to-SQL*. Loop: data generation (E1) → validation (E2) → fine-tuning →
gatekeeper (E3) → deployed model → analyst feedback (E4); E5 = API
orchestration with local training and serving. Built: Stage A (Spider,
complete), Stage B (EHRSQL baselines, SFT data, trainer, adapter evaluation),
Validation Agent (E2, M1), frozen gate sets, Gatekeeper (E3, gate only). Never
describe the framework as implemented or evaluated beyond what is built.
**Objective of Phases 3–7 (user):** pick the most practical setup for
real-world use, judged on accuracy, stability, adaptability and cost together.

## 2. Repository state (2026-12-12)

- `main` = `origin/main` = `cd13fdd` (PR #3, Gatekeeper).
- `docs/project-map` (`eb5d6f2`): pushed, **PR not merged** (only
  `docs/project-map/`; no file overlap with Phase 3).
- `stage-b/b3-adapter`: local `99a88d6`, origin `971e977` (user pushes).
  Commits: `d297c6f` decisions/plan, `e9a7ae7` B3 spec, `0f8805d` slice,
  `b8a7918` filter, `fa140d0` `--adapter`, `87d0ec0` measurement, `971e977`
  LOG step 3, `ce50ed4` KAGGLE.md section, `99a88d6` step 4b.
- Environments: `.venv-validation/` (Python 3.11; validation + Stage A/B
  tests), `.venv-gatekeeper/` (Python 3.11, PyYAML, pytest). **No torch /
  transformers / peft locally**; training and model runs happen on Colab or
  Kaggle. Code that needs a model is tested with fakes.
- Local data: `data/raw/ehrsql/dataset/ehrsql/mimic_iii/` (sqlite + splits,
  SHA-256 verified identical to the Kaggle copies), `data/raw/spider/`,
  `validation_reports/` (git-ignored; holds the per-record Validation results).
  `survey_paper.pdf` is local and git-ignored (`pdftotext` works on it).

## 3. Decisions in force

| Topic | Decision | Where |
|---|---|---|
| Stage B frozen settings | Prompt B; Qwen2.5-Coder-1.5B-Instruct; greedy, 256 new tokens; seed 42; 10 s SQL timeout; batch size 1; `--load-in-4bit` | `docs/STAGE_B_PROTOCOL.md`, `finetuning/configs/ehrsql.yaml` |
| **Scorer v2** (pending commit) | EHRSQL's official SQL rewrite on gold and predicted SQL; **no gold failures**; EX out of 760 (`valid`) / 1,198 (`test`); replaces "4 gold failures per split excluded". Our comparison rule stays. | `docs/STAGE_B_SCORER_V2_SPEC.md` (approved 2026-12-10) |
| Training data | 8,459 records = 8,959 SFT records minus a 500-record held-out slice (seed 42, from Validation-`accepted`) | LOG 2026-12-09 plan entry; `results/2026-12-09_stageb3_ehrsql_train_slice.json` |
| QLoRA settings | `finetuning/configs/train_ehrsql_qlora.yaml` (r 16, alpha 32, dropout 0.05, lr 2e-4, 2 epochs, batch 1 × 16, max length 2,048, 4-bit NF4, fp16, seed 42); one GPU | config |
| Tuning | All tuning on the slice, never `valid`; adapter = final checkpoint, no selection | LOG 2026-12-09 |
| Adapter evaluation | same 4-bit loader as Prompt B (FP4 default; training uses NF4: known limitation); 5 warm-up queries excluded from latency; `latency_ms` per prediction line | `docs/STAGE_B3_SPEC.md` |
| `test` | Not used until Phase 7 (all configs once, together). Re-scoring the `test` baseline is deferred to Phase 7 too (`rescore_ehrsql.py` refuses `test` without `--allow-test`) | LOG; scorer v2 spec §7 |
| Gate | R1–R5 unchanged; gate set `results/2026-12-08_gate_set_ehrsql_valid.json` (741 + 362) frozen | Gatekeeper SPEC |
| Human step | `ready_for_human_review` → a person reviews the regressed IDs | SPEC |
| Fine-tuning agent | Phase 3b, after the Phase 3 gate result | LOG 2026-12-10 (uncommitted entry) |
| Branch | `stage-b/b3-adapter` | LOG |

## 4. Scorer v2 — what happened (2026-12-10)

**Problem.** EHRSQL's gold SQL is written for the authors' evaluator, which
rewrites every query before running it (`post_process_sql` in their
`evaluate.py`, read on GitHub): lowercase; `current_time` →
`'2105-12-31 23:59:00'`; `<vital>_lower/_upper` → normal ranges (7 vitals);
`''`→`'`, `< =`→`<=`; `%y`→`%Y`, `%j`→`%J`; `'now'` → the timestamp. Our v1
scorer ran SQL unchanged: `current_time` became today's clock time (year 2000;
data covers 2100–2105) and `%y` a 2-digit year, so most gold answers came out
empty and empty predictions "matched".

**Measured locally (gold SQL only):** `valid` gold empty/NULL/0: 455 of 760
(v1) → 32 (v2); gold failures 4 → 0. `test`: 717 of 1,198 → 66; 4 → 0.
v2 gold check: 760/760 and 1,198/1,198.

**Re-scored `valid` (measured in scratch on 2026-12-10; files NOT saved yet):**

| | v1 (logged) | v2 |
|---|---|---|
| Prompt A EX | 69/756 | **20/760** |
| Prompt B EX | 70/756 | **16/760** |
| Prompt B valid SQL / abstention / unsafe / unnecessary abstentions | 159/760 / 222/362 / 140 / 61 | 159/760 / 222/362 / 140 / 64 |
| Gate A → B | 69/741 → 70/741, reject | 20/741 → 16/741, fixed 2, regressed 6, p 0.96484375, reject (R1, R2 fail) |

- v1 re-score reproduced the logged numbers exactly (Prompt B: 0 per-question
  differences; Prompt A: 1 label difference, `9812fa85dbeb72e88cd9cf42`
  `other` vs `syntax_error`, both wrong; probably a SQLite version difference).
- Known side effect, inherited from EHRSQL: `current_time` is replaced inside
  `CURRENT_TIMESTAMP` too, breaking that query (4 Prompt A, 2 Prompt B
  predictions; 0 train gold queries). Kept faithful to EHRSQL.
- 117 answerable `valid` gold queries without `current_time` returned no rows
  under v1; v2 leaves 32 empty/NULL/0. Listed only; the gate set stays frozen.
- Unaffected: Stage A (no `current_time` in Spider), Validation statuses
  (`EMPTY_RESULT` is a warning), gate set IDs, Gatekeeper code, training data.
- For Phase 8: the Validation Agent still runs gold SQL unrewritten; its
  79 + 4 + 4 `UNKNOWN_COLUMN` rejections come from the vital placeholders.

## 5. Plan

| # | Phase | Status |
|---|---|---|
| 1 | Validate EHRSQL; freeze gate set | done |
| 2 | Gatekeeper (E3) | done (PR #3) |
| **3** | **Adapter: train on 8,459, `valid` exam, gate vs Prompt B** | **in progress** |
| 3b | Fine-tuning agent (thin controller in `agentic_pipeline/agents/finetuning/`: build data → train → exam → gate → keep/retry) | spec after the Phase 3 gate |
| 4 | Context model: base + retrieval (schema cards, glossary, example pairs); store from the 8,459; tuned on the slice; retrieval recall logged | spec draft can start any time |
| 5 | Hybrid: adapter + same retrieval; `valid`; same Gatekeeper | later |
| 6 | Freeze all configs; write the winning rule before any `test` run | later |
| 7 | Final exam: Prompt B (re-run must reproduce its re-scored baseline), adapter, context, hybrid each answer `test` once; EX, abstention, regressions vs Prompt B (report-only script, spec needed), latency, GPU memory, training time; error analysis 30–50 failures per config | later |
| 8 | Validation M3 meaning checks (+ the EHRSQL rewrite in validation); runs before 6 if it changes which records count | later |
| 9 | E2 evaluation (survey: noise injection; no / confidence / execution filtering; time and cost) | later |

E1, E4, E5, Gatekeeper rollback/retry: after 9. Process per phase: one-page
spec → approval → small steps with tests → real run → LOG entry → report and wait.

### Phase 3 steps

| Step | Content | Status |
|---|---|---|
| 1 | Decisions | done |
| 2 | Spec `docs/STAGE_B3_SPEC.md` | done |
| 3 | Slice, filter, `--adapter`, measurement | done (tests, LOG) |
| 4 | Kaggle/Colab prep; data checked | done |
| 4b | Prompt B failure sort (30 of 686, by cause) | done (`results/2026-12-10_stageb3_promptB_valid_failure_sort.json`) |
| **5** | **Training on Colab** | **running; 200/1,058 steps checkpointed** |
| 6 | Colab Notebook 2: adapter on `valid` (+ Prompt B re-run, same session) | after training |
| 7 | Re-score with v2, gate, human review of regressed IDs | local |
| 8 | `test` | moved to Phase 7 |

## 6. Training run (Colab) — facts and how to continue

- Drive layout `MyDrive/AFT/`: `ehrsql/mimic_iii.sqlite`, `ehrsql/valid.json`,
  `sft/ehrsql_mimic_iii_prompt_b.jsonl`, `outputs/ehrsql_mimic_iii_prompt_b_adapter/`
  (checkpoints), `train_log.txt`, later `adapter_release/`.
- Filter checksums (Kaggle run, 2026-12-10): input
  `eaad1940dcca3235b8c2d6164bcf20cbdc27f0ef34be87a2a56b572edc062fde`, slice
  `cf5bb647b6f51e93bd1751fb0cbdab9665b92d028e1d49e69ac35e1bd0b0a32e`, output
  (8,459) `adc4dd6e3cec420acc7f0d74d87ef48d0e94f8f06b390d6d424e4da9810a95a5`.
  Every resumed session must reproduce the output checksum.
- Expected `Total optimization steps = 1,058` (ceil(8,459/16) × 2; same rule
  gave the old run's 1,120).
- **Resume:** new Colab session (T4) → Cells 1–5 (Appendix A) → Cell 7b
  (`--resume latest`). Before resuming, check the newest checkpoint folder has
  `adapter_model.safetensors`, `optimizer.pt`, `scheduler.pt`,
  `trainer_state.json` (else resume from the previous one).
- Record each session's run time from its progress bar (`adapter_info.json`
  holds only the last session's `train_runtime_s`). No run time has been
  recorded yet; never estimate one.
- A separate Kaggle training run (from scratch) was told to be stopped; only
  the Colab run counts. TPU is unusable (4-bit `bitsandbytes` needs CUDA).
- Kaggle `stage-b-ehrsql-checkpoint-700`: an unlogged older run on all 8,959
  records; **never use or attach it**.

## 7. Open items and known discrepancies

- Scorer v2 is uncommitted; `docs/STAGE_B_PROTOCOL.md` §5/§7 still describe
  the 4 excluded gold failures and 756/1,194 denominators → update with the
  v2 commit and LOG entry.
- Phase 3b LOG entry (fine-tuning agent placement) is written but uncommitted.
- Project-map PR unmerged; after merge run `check_map.py`; update the map at
  the end of Phase 3 (`docs/project-map/UPDATING.md`).
- The Notebook 2 Prompt B re-run writes a prediction file with the **same name**
  as `results/predictions/stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid.jsonl`
  → import under a distinct name; never overwrite the original.
- If the branch on GitHub lacks scorer v2 when Notebook 2 runs, its numbers
  are v1; re-score locally with `rescore_ehrsql.py` either way.
- Older: `docs/PROJECT_OVERVIEW.md` §8 lists the Gatekeeper as not started;
  `CLAUDE.md` names the deleted branch `feature/validation-agent`; the gate-set
  generator script is not in the repo; root `README.md` does not link the map.

## 8. Next steps (each: report and wait)

| Step | Content | Who |
|---|---|---|
| A | Ask the user to commit scorer v2 + Phase 3b LOG entry; update `STAGE_B_PROTOCOL.md` for v2 in the same change | local |
| B | Write real files: `rescore_ehrsql.py --split valid` for Prompt A and B (with `--result` of the 2026-10-31 JSONs) → `results/<date>_..._scorer_v2.json` + predictions; gate re-run A → B on the v2 files (`--run-name ehrsql_1.5b_promptA_vs_promptB_scorer_v2`); check the numbers equal §4; LOG entry with old vs new side by side | local, ~15 min |
| C | Training resumes/finishes → user pastes Notebook 1 Cell 8 output (`n_training_examples: 8459`, measurement) → LOG | user (Colab) |
| D | Notebook 2 (Appendix B) → user downloads files to a temp folder → import with distinct names | user + local |
| E | Re-score the adapter (and the Prompt B re-run) with v2; gate: incumbent = Prompt B v2 (same-session re-run if available, else the 2026-10-31 file re-scored), candidate = adapter v2; R1 needs ≥ +1 pp over the incumbent's gate-set EX; LOG | local |
| F | If `ready_for_human_review`: person reviews regressed IDs | user + local |
| G | Phase 3b spec (fine-tuning agent): Way A (agent runs inside a GPU notebook) vs Way B (agent pushes a notebook via Kaggle API); scope line in `CLAUDE.md`; training data rule (survey: accepted examples; Phase 3: all 8,459); retry/rollback | local |
| — | While waiting on training: Phase 4 spec draft (`docs/PHASE4_CONTEXT_SPEC.md`): store, schema cards, glossary sources (schema, docs, slice; never `valid` failures), retrieval method (word overlap vs embedding model: download needs approval), k, prompt length, recall measured by `q_tag` template match (all 741 gate answerable questions use a template seen in train; 167 train templates); `q_tag` only for measuring, never as retrieval input | local |

Facts useful for later phases: 114 of 741 answerable gate questions have gold
SQL identical to some train query, 2 identical question texts, 0 shared IDs.
Prompt B failure causes (30 sampled): wrong table/column/join 25, current-time
convention 19, misunderstood term 17, MySQL date functions 7, output format 5,
unnecessary ABSTAIN 4 (diagnostic only).

## 9. Working with this user

- Shell **fish**; give fish-compatible commands.
- Output style `/i-have-adhd` (`~/.claude/skills/i-have-adhd/SKILL.md`; read
  it if the skill cannot be invoked): lead with the next action, numbered
  steps, restate status ("Phase 3, step 5"), concrete time estimates, one next
  action at the end, plain words.
- **Explain in plain words first, with analogies** (exam analogy: gate set =
  fixed exam; regression = a question the old model got right and the new one
  gets wrong; scorer v2 = "the answer key was in shorthand"). The user asked
  for simpler explanations several times; avoid jargon-heavy tables as the
  only explanation.
- Never phrase answers as "it is not X, it is Y", "does / doesn't" sections,
  or before/after contrast tables used as framing.
- Update this handoff **only** when the user is about to switch sessions.
- Notebook cells go **in chat**, never into `docs/KAGGLE.md` (which has only a
  short description of the notebooks).
- Ask before downloading data or models, installing packages, committing,
  pushing. The user pushes and opens PRs.
- One step at a time: finish, report, wait. Never invent numbers (including
  run times). `test` is used once, in Phase 7, never for gate decisions.
- Stage B code changes need a one-page spec, approval, tests and a LOG entry.

## Appendix A — Colab Notebook 1 (training)

Runtime T4 GPU; secret `GITHUB_TOKEN` with notebook access.

```python
# Cell 1
import os
os.environ["CUDA_VISIBLE_DEVICES"] = "0"
from google.colab import drive, userdata
drive.mount("/content/drive")
token = userdata.get("GITHUB_TOKEN")
!git clone -b stage-b/b3-adapter https://{token}@github.com/AkshatGupte/Agentic-Fine-Tuning.git /content/repo
!git -C /content/repo remote set-url origin https://github.com/AkshatGupte/Agentic-Fine-Tuning.git
%cd /content/repo
!git log --oneline -1
```
```python
# Cell 2
import importlib.metadata as md
for p in ["torch", "transformers", "peft", "bitsandbytes", "accelerate", "datasets", "PyYAML"]:
    try: print(f"{p:14} {md.version(p)}")
    except md.PackageNotFoundError: print(f"{p:14} MISSING")
```
```python
# Cell 3 (only for MISSING packages)
!pip install -q bitsandbytes peft
```
```python
# Cell 4
import hashlib
from pathlib import Path
BASE        = "/content/drive/MyDrive/AFT"
DATA_ROOT   = f"{BASE}/ehrsql"
SFT_IN      = f"{BASE}/sft/ehrsql_mimic_iii_prompt_b.jsonl"
SFT_OUT     = "/content/sft/ehrsql_mimic_iii_prompt_b_minus_slice.jsonl"
ADAPTER_DIR = f"{BASE}/outputs/ehrsql_mimic_iii_prompt_b_adapter"
SLICE       = "results/2026-12-09_stageb3_ehrsql_train_slice.json"
EXPECTED = {
    f"{DATA_ROOT}/mimic_iii.sqlite": "a5d6041a3f6e9d09de7236d763d459b3480de3a10ef058812ab709a9743b908a",
    f"{DATA_ROOT}/valid.json":       "b9e958a79a6739f2d13b3131ac3d5eafe19f9f66da94854f6b68b030c4088a4b",
    SFT_IN:                          "eaad1940dcca3235b8c2d6164bcf20cbdc27f0ef34be87a2a56b572edc062fde",
}
for path, want in EXPECTED.items():
    print("MATCH   " if hashlib.sha256(Path(path).read_bytes()).hexdigest() == want else "MISMATCH", path)
!nvidia-smi --query-gpu=name,memory.total --format=csv
```
```python
# Cell 5  (expect input=8959 slice=500 output=8459, output sha256 adc4dd6e...)
!python finetuning/train/filter_ehrsql_sft_data.py --data-file {SFT_IN} --slice {SLICE} --output {SFT_OUT}
```
```python
# Cell 6 (smoke exam, first session only)
!python finetuning/harness/run_ehrsql_baseline.py --prompt B --split valid --data-root {DATA_ROOT} \
    --load-in-4bit --smoke --results-dir /content/smoke_results
```
```python
# Cell 7 (first session) / Cell 7b (every later session: add --resume latest)
!python finetuning/train/train_ehrsql_qlora.py --data-file {SFT_OUT} --output-dir {ADAPTER_DIR} --resume latest 2>&1 | tee -a {BASE}/train_log.txt
```
```python
# Cell 8 (after training finishes)
import json, shutil, hashlib
from pathlib import Path
src = Path(ADAPTER_DIR)
rel = Path(f"{BASE}/adapter_release/ehrsql_mimic_iii_prompt_b_adapter"); rel.mkdir(parents=True, exist_ok=True)
for name in ["adapter_config.json", "adapter_model.safetensors", "adapter_info.json"]:
    shutil.copy2(src / name, rel / name)
    print(hashlib.sha256((rel / name).read_bytes()).hexdigest(), name)
info = json.loads((rel / "adapter_info.json").read_text())
print("n_training_examples:", info["n_training_examples"], "| git_commit:", info["git_commit"])
print(json.dumps(info["measurement"], indent=2))
```

## Appendix B — Colab Notebook 2 (`valid` exam)

Cells 1–3 as Appendix A. Then:

```python
# Cell 4
import hashlib, json, glob
from pathlib import Path
BASE        = "/content/drive/MyDrive/AFT"
DATA_ROOT   = f"{BASE}/ehrsql"
ADAPTER     = f"{BASE}/adapter_release/ehrsql_mimic_iii_prompt_b_adapter"
OUT_ADAPTER = f"{BASE}/results_adapter_valid"
OUT_PROMPTB = f"{BASE}/results_promptB_valid_rerun"
print(sorted(p.name for p in Path(ADAPTER).iterdir()))
print("n_training_examples:", json.loads(Path(ADAPTER, "adapter_info.json").read_text())["n_training_examples"])
```
```python
# Cell 5 (smoke with adapter)
!python finetuning/harness/run_ehrsql_baseline.py --prompt B --split valid --data-root {DATA_ROOT} \
    --load-in-4bit --adapter {ADAPTER} --smoke --results-dir /content/smoke_results
```
```python
# Cell 6 (full valid, adapter)
!python finetuning/harness/run_ehrsql_baseline.py --prompt B --split valid --data-root {DATA_ROOT} \
    --load-in-4bit --adapter {ADAPTER} --results-dir {OUT_ADAPTER} 2>&1 | tee -a {BASE}/eval_adapter_log.txt
```
```python
# Cell 7 (check: 1122 lines)
pred = glob.glob(f"{OUT_ADAPTER}/predictions/*.jsonl")[0]; print(pred, len(open(pred).read().splitlines()))
print(json.dumps(json.load(open(glob.glob(f"{OUT_ADAPTER}/*.json")[0]))["measurement"], indent=2))
```
```python
# Cell 8 (Prompt B re-run, same session, approved as recommended)
!python finetuning/harness/run_ehrsql_baseline.py --prompt B --split valid --data-root {DATA_ROOT} \
    --load-in-4bit --results-dir {OUT_PROMPTB} 2>&1 | tee -a {BASE}/eval_promptB_log.txt
```
```python
# Cell 9 (check: 1122 lines)
pred = glob.glob(f"{OUT_PROMPTB}/predictions/*.jsonl")[0]; print(pred, len(open(pred).read().splitlines()))
print(json.dumps(json.load(open(glob.glob(f"{OUT_PROMPTB}/*.json")[0]))["measurement"], indent=2))
```
