# Project Handoff (2026-12-13) — Phase 3 exam running, Phase 4 steps 1–3 done

Start here in a new session. Project-level state and plan. Validation Agent
details: `handoff/VALIDATION_HANDOFF.md`. Gatekeeper rules:
`agentic_pipeline/agents/gatekeeper/docs/SPEC.md`. Full history: `docs/LOG.md`.
Earlier versions of this file are in Git history (last: `219c2e5`).

**Where we left off:**
1. **Training finished** (Phase 3 step 5): 1,058/1,058 steps; adapter saved.
   Its LOG entry is not written yet (needs the Colab session times, §6).
2. **Notebook 2 is running in the background on Kaggle** (Save & Run All):
   `valid` exams for the adapter, a Prompt B re-run, and Prompt C (Phase 4).
   The user will attach its results (`valid_exams.zip`) in the new session.
3. **Phase 4 (context model)** steps 1–3 are built; step 3 is **uncommitted**.
4. Project map: the user's friend's UI update plus our detail-page layout are
   committed on `docs/project-map` (`5be8ed1`), **not pushed**.

## 0. First actions in the new session

1. Read, in order: `CLAUDE.md`, this file, `docs/PHASE4_CONTEXT_SPEC.md`,
   `docs/STAGE_B_SCORER_V2_SPEC.md`, `docs/STAGE_B3_SPEC.md`,
   `docs/STAGE_B_PROTOCOL.md`, `agentic_pipeline/agents/gatekeeper/docs/SPEC.md`,
   and the `docs/LOG.md` entries from 2026-12-12 onward.
2. Check state (fish):
   ```fish
   cd ~/Projects/Agentic-Fine-Tuning
   git switch phase4/context-model; git fetch origin; git status -sb
   git log --oneline -3                    # top: 9e38856 (Phase 4 steps 1-2), unless step 3 was committed
   git -C ~/Projects/aft-map-friend status -sb   # docs/project-map, ahead 1 (5be8ed1) unless pushed
   ```
   Expected uncommitted on `phase4/context-model` (Phase 4 step 3): modified
   `docs/LOG.md`, `finetuning/harness/test_ehrsql_retrieval.py`; new
   `finetuning/harness/retrieval_report.py`,
   `results/2026-12-13_phase4_retrieval_report.json`; plus this file.
3. Tests:
   ```fish
   .venv-validation/bin/python -m pytest agentic_pipeline/agents/validation/tests finetuning -q   # 215 passed
   .venv-gatekeeper/bin/python -m pytest agentic_pipeline/agents/gatekeeper/tests -q             # 55 passed
   ```
4. Report any mismatch, then go to §8 (next steps, in order).

## 1. Project in one paragraph

Final-year project implementing the team's survey *An Agentic Framework for
Automated, Per-Organization Fine-Tuning of Small Language Models for
Text-to-SQL*. Loop: data generation (E1) → validation (E2) → fine-tuning →
gatekeeper (E3) → deployed model → analyst feedback (E4); E5 = API
orchestration with local training and serving. Built: Stage A (Spider),
Stage B (EHRSQL baselines, SFT data, trainer, adapter evaluation, scorer v2),
Validation Agent (E2, M1), frozen gate sets, Gatekeeper (E3, gate only),
Phase 4 retrieval + Prompt C. Never describe the framework as implemented or
evaluated beyond what is built. **Objective of Phases 3–7 (user):** pick the
most practical setup for real-world use, judged on accuracy, stability,
adaptability and cost together.

## 2. Repository state (2026-12-13)

| Branch | Local | GitHub | Content |
|---|---|---|---|
| `main` | `cd13fdd` (behind) | `d0540c9` | PR #4 (project map) merged |
| `stage-b/b3-adapter` | `deda628` | `deda628` | Phase 3 + step B (scorer v2 re-score) + Phase 4 spec |
| `phase4/context-model` | `9e38856` + uncommitted step 3 | `9e38856` | from `stage-b/b3-adapter`; Phase 4 steps 1–2. **Notebook 2 clones this branch.** |
| `docs/project-map` | `5be8ed1` | `7d931a5` | friend's UI (`7d931a5`, adityatiw18) + our detail page (`5be8ed1`); worktree `~/Projects/aft-map-friend` |

- PR status for `stage-b/b3-adapter` / `phase4/context-model` not checked (user opens PRs).
- Environments: `.venv-validation/` (Python 3.11; validation + Stage A/B
  tests), `.venv-gatekeeper/` (PyYAML, pytest). No torch/transformers/peft
  locally; model runs happen on Kaggle (Colab used earlier). Code that needs a
  model is tested with fakes.
- Local data: `data/raw/ehrsql/dataset/ehrsql/mimic_iii/` (sqlite + splits),
  `data/raw/spider/`, `validation_reports/` (git-ignored).
  `survey_paper.pdf` local, git-ignored.
- Adapter files (73.9 MB) and the training notebook output were downloaded and
  moved **out of the repo** by the user (suggested `~/AFT_artifacts/`). Never
  commit model weights.
- Headless screenshots for page checks: `brave --headless --screenshot=...`
  (no Chrome/Node installed); use a fresh `--user-data-dir` to avoid stale cache.

## 3. Decisions in force

| Topic | Decision | Where |
|---|---|---|
| Stage B frozen settings | Prompt B; Qwen2.5-Coder-1.5B-Instruct; greedy, 256 new tokens; seed 42; 10 s SQL timeout; batch 1; `--load-in-4bit` | `docs/STAGE_B_PROTOCOL.md` |
| Scorer v2 (committed `4be525f`) | EHRSQL's official rewrite on gold and predicted SQL; 0 gold failures; EX out of 760 (`valid`) / 1,198 (`test`); our comparison rule kept; runner uses v2 by default | `docs/STAGE_B_SCORER_V2_SPEC.md`, protocol §5 |
| Baselines under v2 (`valid`) | Prompt A 20/760, Prompt B 16/760; gate A→B reject (fixed 2, regressed 6) | LOG 2026-12-12 |
| Training data | 8,459 = 8,959 SFT minus 500-record slice (seed 42) | `results/2026-12-09_stageb3_ehrsql_train_slice.json` |
| QLoRA | r 16, alpha 32, dropout 0.05, lr 2e-4, 2 epochs, batch 1 × 16, max length 2,048, NF4, fp16, seed 42; one GPU | `finetuning/configs/train_ehrsql_qlora.yaml` |
| Adapter evaluation | same 4-bit loader as Prompt B (FP4; known limitation); final checkpoint, no selection | `docs/STAGE_B3_SPEC.md` |
| Phase 4 (approved 2026-12-13) | BM25 on question text; k = 5 (fixed from slice recall); full schema as Prompt B; no glossary in v1; Prompt C = Prompt B + k examples; Prompt C + adapter refused (Phase 5) | `docs/PHASE4_CONTEXT_SPEC.md` |
| `test` | Not used until Phase 7 (all configs once). `rescore_ehrsql.py` refuses `test` without `--allow-test`; Gatekeeper refuses `test` | LOG |
| Gate | R1 ≥ +1 pp gate-set EX; R2 one-sided McNemar p < 0.05; R3 regressed ≤ 5% of N; R4 protected set (empty); R5 unsafe ≤ incumbent. Gate set `results/2026-12-08_gate_set_ehrsql_valid.json` (741 + 362) frozen | Gatekeeper SPEC |
| Phase 3b (fine-tuning agent) | spec only after the Phase 3 gate result | LOG 2026-12-10 |

## 4. Phase 3 training run — facts (for the LOG entry, §8 step 2)

From the downloaded `adapter_info.json`, `train_log.txt` and the Kaggle
notebook outputs (`stageb3-train`, user's Kaggle account):

- Steps 0 → 500: Colab (several sessions, timeouts). Checkpoint-500 uploaded
  as Kaggle dataset `aft-checkpoint-500`. **Colab session run times not
  received yet**; ask; if not available, log "not recorded" (never estimate).
- An interactive Kaggle session reached step 600; it was not used. The final
  run resumed from **checkpoint-500** (Kaggle, Save & Run All), steps 500 → 1,058.
- Checks in that run: SFT input `MATCH` (`eaad1940…`); filter
  input 8,959 / slice 500 / output 8,459, output `adc4dd6e…` (same as all
  sessions); checkpoint `global_step 500`, `max_steps 1058`, files present.
- `adapter_info.json`: `n_training_examples` 8459, `git_commit` `deda628`,
  GPU Tesla T4 ×1, `train_runtime_s` **30,227.5** (this session only = steps
  500 → 1,058, 8 h 24 min), peak GPU memory allocated 6,263.9 MB, reserved
  14,694.0 MB, `resumed_from` checkpoint-500. Versions: python 3.13.16, torch
  2.11.0+cu130, transformers 5.20.2, peft 0.21.2, bitsandbytes 0.51.0,
  accelerate 1.15.0 (bitsandbytes was installed by Cell 3).
- Training loss (this session): logged values 0.0003–0.002; session mean
  `train_loss` 0.0009429. Near-zero loss = the model reproduces training SQL;
  it says nothing about `valid` accuracy.
- `adapter_model.safetensors` SHA-256 starts `dfe7815f…` (identical in
  `adapter_release/` and `outputs/`); adapter_config r 16, alpha 32, dropout
  0.05, 7 target modules, PEFT 0.21.2.

## 5. Notebook 2 (Kaggle, running) and how to import its results

Notebook (user's Kaggle): inputs `ehrsql-mimic-iii-stage-b` and the notebook
output of `stageb3-train`; clones `phase4/context-model` (`9e38856`); GPU T4.
Cells: 1 clone, 2 versions, 3 pip (bitsandbytes), 4 find + checksums
(sqlite `a5d6041a…`, valid `b9e958a7…`, train `a63f7c17…`, adapter
`dfe7815f…`), 5 smoke (adapter, Prompt C), 6 adapter full `valid`,
7 Prompt B re-run, 8 Prompt C (k 5), 9 check (1,122 lines each) + zip
`valid_exams.zip` (folders `results_adapter_valid/`,
`results_promptB_valid_rerun/`, `results_promptC_valid/`, plus
`eval_*_log.txt`). The runner prints nothing between "Loading weights" and
the final summary line (no progress bar); this is normal. Run times unknown
until the files arrive.

**Import (local, ask before writing):**
1. Unzip into a new empty folder **outside the repo**; read the files; check
   each prediction file has 1,122 lines, `scorer_version: 2`,
   `git_commit` `9e38856`, and (Prompt C) `context.k` 5, `store_size` 8,459,
   `prompt_tokens`.
2. Copy into `results/` and `results/predictions/`. **Name clash:** the
   Prompt B re-run has the same run name as the original
   (`stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid`): import it as
   `…_valid_rerun_<run date>` (result JSON and prediction file); never
   overwrite the 2026-10-31 files. Adapter run:
   `stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_valid`;
   Prompt C: `phase4_ehrsql_mimic_iii_promptC_k5_qwen2.5-coder-1.5b_valid`.
3. Reproduction check: Prompt B re-run vs the v2 re-score
   (`results/predictions/stageb2_…_promptB_…_valid_scorer_v2.jsonl`, 16/760):
   compare EX, valid SQL, abstention, unsafe, and per-question
   `predicted_sql`. If they differ, report the differences (library versions
   differ from 2026-10-31) before gating; the user decides which incumbent
   to use (plan: same-session re-run if available).

## 6. Results so far worth remembering

- Phase 4 retrieval report (`results/2026-12-13_phase4_retrieval_report.json`):
  slice 500 → same template in top 1/3/5/10: 354/436/465/483, exact gold SQL
  in top 5: 48; `valid` gate answerable 741 → 433/585/635/686, exact gold SQL
  in top 5: **92** (IDs in the file; use them to split EX into "answer could be
  looked up" vs not); retrieval ~8 ms per question. Prompt C ≈ 8,650 chars
  median vs ≈ 6,150 for Prompt B (token counts come from Notebook 2).
- Research reference (EHRSQL paper, arXiv 2301.07695, Table 5, MIMIC-III test,
  T5-base fine-tuned): Rexe (answerable EX) 95.4% without refusal, 91.1% with
  percentile-threshold refusal; Pexe 64.0% → 88.8%; F1ans 80.3 → 91.4;
  F1exe 76.6 → 89.9. EHRSQL 2024 shared task: RS(10) winner 81.32 (its own
  data). RS on our `valid`: abstaining on everything scores 362/1,122 = 32.3%.
  Not directly comparable: EHRSQL's checker compares the first 100 rows as
  sorted strings and ignores ORDER BY; v1.5.0 split identity with the paper
  not confirmed.
- Main risk: `train` has 0 impossible questions, so neither the adapter nor
  Prompt C's examples show ABSTAIN; unsafe answers may rise (R5).
- Gate pass marks vs Prompt B v2 (16/741): candidate needs ≥ 24/741 (R1);
  at +8, at most 5 regressions pass R2 (13 fixed / 5 regressed p 0.048);
  regressed ≤ 37 (R3); unsafe ≤ 140 (R5).
- Other facts: 114 of 741 gate answerable questions have gold SQL identical
  to some train query; Prompt B failure causes (30 sampled): wrong
  table/column/join 25, current-time convention 19, misunderstood term 17.

## 7. Plan

| # | Phase | Status |
|---|---|---|
| 1–2 | Validate EHRSQL, gate set; Gatekeeper | done |
| **3** | Adapter: train on 8,459, `valid` exam, gate vs Prompt B | training done; **exam running** |
| 3b | Fine-tuning agent spec (Way A notebook-inside vs Way B Kaggle API; training-data rule; retry/rollback) | after the Phase 3 gate |
| **4** | Context model (Prompt C) | steps 1–3 done; step 4 = Notebook 2 (running); step 5 = gate + LOG |
| 5 | Hybrid: adapter + same retrieval | later (needs spec; runner refuses it today) |
| 6 | Freeze configs; write the winning rule before any `test` run | later |
| 7 | Final exam on `test` (Prompt B must reproduce its re-scored baseline; re-score Prompt B test v1 → v2 here) | later |
| 8–9 | Validation M3 (+ EHRSQL rewrite in validation); E2 evaluation | later |

## 8. Next steps (in order; each: report and wait)

| # | Step | Who / time |
|---|---|---|
| 1 | Commit Phase 4 step 3 (4 files in §0) + this handoff | user approves; 2 min |
| 2 | Training LOG entry (§4) + run-summary row; ask for Colab session times | local, ~15 min |
| 3 | Research-metrics report: one-page spec → approval → build + tests. Report-only script over prediction files: Rexe (= answerable EX), Pexe (correct / non-ABSTAIN predictions), F1ans (answerable detection), F1exe, RS(0)/RS(10)/RS(N) (+1 correct SQL or correct ABSTAIN, 0 ABSTAIN on answerable, −c wrong SQL or any SQL on impossible). Never a gate input. | spec ~20 min, build ~1 h |
| 4 | Import Notebook 2 results (§5), reproduction check of Prompt B | local, ~20 min |
| 5 | Gates: adapter vs Prompt B (Phase 3); Prompt C vs Prompt B (Phase 4). Run names e.g. `ehrsql_1.5b_promptB_vs_adapter_valid`, `ehrsql_1.5b_promptB_vs_promptC_k5_valid`. Extra reports: EX on the 92 "exact SQL retrieved" gate IDs vs the rest (Prompt C); research metrics (step 3) | local, ~30 min |
| 6 | LOG entries (Phase 3 exam + gate; Phase 4 step 5); human review of regressed IDs if `ready_for_human_review` | user + local |
| 7 | Phase 3b spec | local |
| — | Stale docs: `docs/PROJECT_OVERVIEW.md` §8 (Gatekeeper "not started"), `CLAUDE.md` names deleted branch `feature/validation-agent` and says "Current work: Validation Agent", root `README.md` lacks the map link | ~15 min, ask first |
| — | Project map: push `docs/project-map` (user; tell the friend first); update `data.js` for Phases 3–4 at phase end (`docs/project-map/UPDATING.md`) | later |

## 9. Working with this user

- Shell **fish**; give fish-compatible commands.
- Output style `/i-have-adhd` for the whole session (`~/.claude/skills/i-have-adhd/SKILL.md`;
  read it if the skill cannot be invoked): lead with the next action,
  numbered steps, restate status every turn ("Phase 3, …"), concrete time
  estimates, one next action at the end, plain words.
- Explain in plain words with analogies (exam analogy: gate set = fixed exam;
  regression = a question the old model got right and the new one gets wrong;
  Prompt C = open-book exam with worked examples). Avoid jargon-only tables.
- Never use "it's not X, it's Y" framing or before/after contrast framing.
- Update this handoff **only** when the user is about to switch sessions.
- Notebook cells go **in chat**, never into `docs/KAGGLE.md`.
- Ask before downloading, installing, committing or pushing. The user pushes
  and opens PRs. When the user explicitly says "commit", commit.
- Do not create new branches unless asked (user, 2026-12-13, for the map work:
  "dont add new branch").
- One step at a time: finish, report, wait. Never invent numbers (including
  run times). `test` is used once, in Phase 7, never for gate decisions.
- Stage B code changes need a one-page spec, approval, tests and a LOG entry.
- Downloaded files: unzip into a new empty folder outside the repo; read them
  before using; never commit them unless they are result files meant for
  `results/`.
