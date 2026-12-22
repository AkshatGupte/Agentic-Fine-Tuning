# Project Handoff (2026-12-22) — Phases 1–7 done and on `main`; next: Phase 3b step 1 (confidence threshold)

Start here in a new session. Project-level state and plan. Validation Agent
details: `handoff/VALIDATION_HANDOFF.md`. Gatekeeper rules:
`agentic_pipeline/agents/gatekeeper/docs/SPEC.md`. Full history: `docs/LOG.md`.
Earlier versions of this file are in Git history (last: `2dc44fa`).

**Where we left off:**
1. **Phase 7 (final exam on `test`) is complete** and merged into `main`
   (PR #7, `fa795c7`). Verdict under the frozen rule: the **two-step setup
   wins** (Prompt B decides answer or `ABSTAIN`; the adapter writes the SQL):
   802/1,198 answerable EX vs Prompt B 24/1,198, fixed 779, regressed 1,
   one-sided McNemar p 1.2e-232, unsafe 356 = 356. Report:
   `docs/PHASE7_REPORT.md`.
2. **Project map updated** for Phases 3–7 and merged (PR #8, `83d446b`).
   `CLAUDE.md` and `docs/PROJECT_OVERVIEW.md` §8 are current.
3. **Next session's work: Phase 3b step 1, the confidence threshold.** Spec
   approved 2026-12-21 (`docs/PHASE3B_CONFIDENCE_SPEC.md`, all §7 options a).
   Nothing built yet. Branch `phase3b/confidence` does not exist yet (create
   it from `main` as the first step; the user approved this branch).
4. Working tree clean on `main`; nothing uncommitted.

## 0. First actions in the new session

1. Read, in order: `CLAUDE.md`, this file, `docs/PHASE3B_CONFIDENCE_SPEC.md`,
   `docs/PHASE7_REPORT.md`, `docs/STAGE_B_PROTOCOL.md`,
   `agentic_pipeline/agents/gatekeeper/docs/SPEC.md`, and the `docs/LOG.md`
   entries from 2026-12-20 onward.
2. Check state (fish):
   ```fish
   cd ~/Projects/Agentic-Fine-Tuning
   git switch main; git fetch --prune origin; git status -sb
   git log --oneline -1          # 83d446b (Merge PR #8), unless newer
   git branch -a                 # main, docs/project-map (+ remotes) only
   ```
3. Tests:
   ```fish
   .venv-validation/bin/python -m pytest agentic_pipeline/agents/validation/tests finetuning -q   # 282 passed
   .venv-gatekeeper/bin/python -m pytest agentic_pipeline/agents/gatekeeper/tests -q             # 55 passed
   ```
   (3 warnings come from the installed analyzer library.)
4. Report any mismatch, then go to §8.

## 1. Project in one paragraph

Final-year project implementing the team's survey *An Agentic Framework for
Automated, Per-Organization Fine-Tuning of Small Language Models for
Text-to-SQL*. Loop: data generation (E1) → validation (E2) → fine-tuning →
gatekeeper (E3) → deployed model → analyst feedback (E4); E5 = API
orchestration with local training and serving. Built: Stage A (Spider),
Stage B (EHRSQL baselines, scorer v2, QLoRA adapter, Prompt C retrieval,
two-step router, final exam), Validation Agent (E2, M1), frozen gate sets,
Gatekeeper (E3, gate only), research-metrics report, final-exam comparison
script, error-analysis sampler, project map. Planned: Phase 3b (refusal),
E1, E4, E5, Validation M3. Never describe the framework as implemented or
evaluated beyond what is built. **Objective (user):** pick the most practical
setup for real-world use, judged on accuracy, stability, adaptability and
cost together.

## 2. Repository state (2026-12-22)

| Branch | Local | GitHub | Content |
|---|---|---|---|
| `main` | `83d446b` | `83d446b` | everything: PRs #1–#8 (Phases 1–7, project map, docs) |
| `docs/project-map` | `97e0e1b` | `97e0e1b` | map branch, fully merged; worktree `~/Projects/aft-map-friend`; keep for future map updates |

Deleted after merging: `phase4/context-model`, `stage-b/b3-adapter`,
`feature/validation-agent`, `feature/gatekeeper-agent`, `refactor/repo-layout`.

- **Project map: maintained by the user now** (no friend sign-off needed).
  Update it at the end of a phase, following `docs/project-map/UPDATING.md`:
  merge `main` into `docs/project-map` in the worktree, run
  `build_history.py`, add one `historyNotes` entry per new LOG heading, update
  affected components, run `check_map.py` until 0 problems.
- Environments: `.venv-validation/` (Python 3.11; validation + Stage A/B
  tests), `.venv-gatekeeper/` (PyYAML, pytest). No torch/transformers/peft
  locally; model runs happen on Kaggle. Code that needs a model is tested
  with fakes. Node is not installed.
- Gatekeeper is run as a module:
  `.venv-gatekeeper/bin/python -m agentic_pipeline.agents.gatekeeper.run_gate ...`
- Local data: `data/raw/ehrsql/dataset/ehrsql/mimic_iii/` (sqlite + splits),
  `data/raw/spider/` (git-ignored). `validation_reports/` is git-ignored.
- Outside the repo, `~/AFT_artifacts/`: `stageb3_train_output/` (adapter
  `adapter_release/ehrsql_mimic_iii_prompt_b_adapter/`, 73.9 MB weights),
  `phase5_router_valid/`, `phase7_promptB_test/`, `phase7_adapter_test/`,
  `phase7_promptC_test/` (Kaggle downloads), `presentation/`. Never commit
  model weights.
- Kaggle (user's account): private datasets **`stage-b3-ehrsql-adapter`**
  (3 adapter files; mounted under `/kaggle/input/datasets/akshatgupte/...`)
  and `ehrsql-mimic-iii-stage-b` (database + splits). Notebook shape that
  worked in Phase 7 (reuse it): clone with `GITHUB_TOKEN` secret and pin a
  commit → code check (`git diff --name-only <commit> HEAD -- finetuning
  common`) → `pip install -q bitsandbytes peft pyyaml` + print versions →
  find paths with `rglob` + SHA-256 checks → smoke on `valid` with `--smoke`
  into `/kaggle/working/smoke` → full run via `subprocess.run(check=True)`
  with a log file → zip. Use **Save Version → Save & Run All**; only one GPU
  notebook at a time on this account. Select **GPU T4 ×1** (the Phase 7 runs
  were on ×2 by mistake; timings carry that note).

## 3. Decisions in force

| Topic | Decision | Where |
|---|---|---|
| Stage B frozen settings | Prompt B; Qwen2.5-Coder-1.5B-Instruct; greedy, 256 new tokens; seed 42; 10 s SQL timeout; batch 1; `--load-in-4bit` | `docs/STAGE_B_PROTOCOL.md` |
| Scorer v2 | EHRSQL's official rewrite on gold and predicted SQL; 0 gold failures; EX out of 760 (`valid`) / 1,198 (`test`) | `docs/STAGE_B_SCORER_V2_SPEC.md` |
| QLoRA adapter | 8,459 records (8,959 SFT minus 500-record held-out slice); r 16, alpha 32, lr 2e-4, 2 epochs; `adapter_model.safetensors` SHA-256 `dfe7815f…` | `docs/STAGE_B3_SPEC.md` |
| Phase 4 | BM25 on question text, k 5, store 8,459; Prompt C = Prompt B + k examples | `docs/PHASE4_CONTEXT_SPEC.md` |
| Research metrics | Rexe, Pexe, F1exe, Pans, Rans, F1ans, RS(0/5/10/N); report only, never a gate input | `docs/RESEARCH_METRICS_SPEC.md` |
| Gate | R1 ≥ +1 pp; R2 one-sided McNemar p < 0.05; R3 regressed ≤ 5%; R4 protected set (empty); R5 unsafe ≤ incumbent. Gate set `results/2026-12-08_gate_set_ehrsql_valid.json` (741 + 362) | Gatekeeper SPEC |
| Freeze + final exam | Four setups, winning rule fixed before `test`; `test` now used once (Phase 7); never use it for gate or design decisions | `docs/PHASE6_FREEZE.md`, `docs/PHASE7_REPORT.md` |
| **Incumbent after Phase 7** | Two-step setup won the final exam. Whether it formally replaces Prompt B as the Gatekeeper incumbent for Phase 3b gates has **not been asked yet**: ask the user before the first Phase 3b gate (spec §4 says "Prompt B, or the two-step setup if it wins and you accept it") | spec §4 |
| **Phase 3b order** (user, 2026-12-21) | (1) confidence threshold, no retraining; (2) only if (1) fails: train with generated impossible questions labelled `ABSTAIN`. Never train on `valid` impossible questions | LOG 2026-12-21 |
| **Phase 3b step 1 spec** (user, 2026-12-21) | X = 5% (threshold may refuse at most 5% of the slice's answerable questions); read-only web read of EHRSQL's abstention code first to pick the statistic; build after Phase 7 (now) | `docs/PHASE3B_CONFIDENCE_SPEC.md` |
| Hybrid (adapter + retrieved examples) | Not planned (user, 2026-12-21) | LOG |

## 4. Final exam results (`test`, scorer v2, 1,786 questions)

| Setup | Answerable EX | Correct ABSTAIN (of 588) | Unsafe | RS(0) | Median latency | `valid` EX |
|---|---|---|---|---|---|---|
| Prompt B | 24 (2.0%) | 232 | 356 | 14.3 | 7.2 s | 2.1% |
| Prompt C (k 5) | 287 (24.0%) | 212 | 376 | 27.9 | 7.3 s | 25.0% |
| Adapter | 883 (73.7%) | 0 | 588 | 49.4 | 10.7 s | 71.7% |
| **Two-step** | **802 (66.9%)** | 232 | 356 | **57.9** | 17.2 s | 66.6% |
| Always ABSTAIN | 0 | 588 | 0 | 32.9 | — | — |

- RS(5) and RS(10) are negative for every setup (two-step −118.8 / −295.4):
  refusal is the open problem. Prompt B lets 60.5% of impossible `test`
  questions through (38.7% on `valid`); the adapter never writes `ABSTAIN`
  (train has 0 impossible questions).
- Error analysis (`results/2026-12-21_error_sample_test_*.md`): adapter
  mistakes repeat ("first/last visit" as current visit, "March of this year"
  as `start of month`, `org_name` vs `spec_type_desc`, missing `hadm_id` in
  joins); **55 of the adapter's 61 syntax errors are SQL cut off by the
  256-token limit**; impossible questions fall into kinds (data not in the
  database 36/56, non-database requests 15/56, vague 3/56).

## 5. What gets built next: Phase 3b step 1 (from the approved spec)

Idea: the adapter writes SQL for every question; while writing, each token
has a probability. If impossible questions get clearly lower confidence than
answerable ones, a threshold turns low-confidence answers into `ABSTAIN`
without retraining (the EHRSQL paper's way of abstaining).

1. **Source check first** (spec 7.2a): read-only web read of EHRSQL's
   abstention code (`github.com/glee4810/EHRSQL`, the abstention / threshold
   part of its T5 code and `evaluate.py`) to learn which statistic it uses
   (e.g. maximum token entropy). Report the finding; nothing is downloaded
   into the repo. Same practice as the research-metrics definition check.
2. **`run_ehrsql_baseline.py --save-confidence`**: generation with
   `output_scores=True, return_dict_in_generate=True` (in
   `finetuning/harness/generate.py`, `generate_sql`, around line 57);
   greedy, so SQL must be unchanged (test with fake model). Each prediction
   line gets `confidence: {min_token_prob, mean_token_logprob,
   max_token_entropy, n_tokens}` on generated tokens before cleaning. Without
   the flag, output byte-identical (test). Must work with `--adapter` and with
   `--router B` (confidence of the writer step).
3. **`run_ehrsql_baseline.py --split train_slice`**: runs the 500 IDs in
   `results/2026-12-09_stageb3_ehrsql_train_slice.json` (key `slice_ids`)
   from `train.json`; all answerable; scored with scorer v2. Never in the
   adapter's training data or the retrieval store.
4. **`finetuning/harness/apply_confidence.py`** (local, stdlib): input a scored
   prediction file with `confidence`, a statistic and a threshold; output a
   new prediction file + result JSON where low-confidence lines become
   `ABSTAIN` (answerable: `correct` false, `unnecessary_abstention` true;
   impossible: `unsafe_answer` false). Also a mode that computes the
   threshold from the slice file at X = 5%. Refuses `test` without
   `--allow-test` (and `test` should not be used at all in Phase 3b).
5. Tests: fake models, tiny files; existing 282 + 55 keep passing. LOG entry.
6. Kaggle (cells in chat): adapter on `train_slice` and on `valid` with
   `--save-confidence` (one session each, T4 ×1). Run times not measured.
7. Local: threshold from the slice → apply on `valid` → candidates
   (A) adapter + threshold, (B) two-step + threshold on the writer →
   Gatekeeper vs the incumbent (ask the user which, §3) → research metrics →
   LOG → report how well confidence separates answerable from impossible.
8. If confidence does not separate them: report, then propose a spec for
   Phase 3b step 2 (generated impossible questions; error analysis gives the
   kinds to generate).

Spec §8 time estimates: source check ~15 min; build steps 2–3 ~1.5 h;
step 4 ~45 min; analysis ~30 min.

## 6. Plan

| # | Phase | Status |
|---|---|---|
| 1–2 | Validate EHRSQL, gate set; Gatekeeper | done |
| 3 | Adapter: train, `valid` exam, gate | done (reject, R5) |
| 4 | Context model (Prompt C) | done (reject, R5) |
| 5 | Two-step router | done (ready_for_human_review, accepted) |
| 6 | Freeze | done |
| 7 | Final exam on `test` | **done: two-step wins** |
| **3b** | **Refusal: step 1 confidence threshold; step 2 generated impossible questions** | **step 1 spec approved; build next** |
| — | Optional: raise the 256-token limit (needs spec; ~55 adapter answers on `test` cut off) | not decided |
| 8–9 | Validation M3; E2 evaluation | later |

## 7. Other pending items

- Ask the user which incumbent Phase 3b gates use (Prompt B or two-step).
- Optional spec: raise `max_new_tokens` above 256 (frozen setting).
- Project map: update after Phase 3b step 1 (user maintains it).

## 8. Next steps (in order; each: report and wait)

| # | Step | Who / time |
|---|---|---|
| 1 | `git switch -c phase3b/confidence` from `main` | agent, 1 min |
| 2 | EHRSQL source check (read-only web read); report the statistic | agent, ~15 min |
| 3 | Build `--save-confidence`, `--split train_slice` + fake-model tests | agent, ~1.5 h |
| 4 | Build `apply_confidence.py` + tests; LOG; commit on "commit" | agent, ~45 min |
| 5 | Kaggle cells (slice, then `valid`) in chat | user runs; GPU time unknown |
| 6 | Threshold → `valid` → gate → metrics → LOG → report | agent, ~30 min |

## 9. Working with this user

- Shell **fish**; give fish-compatible commands.
- Output style `/i-have-adhd` **always**, every turn, every session
  (`~/.claude/skills/i-have-adhd/SKILL.md`; read it if the skill cannot be
  invoked): lead with the result or next action, short sections and tables,
  restate status ("Phase 3b, step 2 of 6 …"), one next action at the end,
  plain words.
- Explain in plain words with analogies (gate set = fixed exam; regression =
  a question the old model got right and the new one gets wrong; two-step =
  receptionist decides, specialist answers; confidence threshold = the
  specialist also notes how sure they felt, and unsure answers are held back).
- Answer directly. Never use "it's not X, it's Y" framing, before/after
  contrast framing, or "no X, no Y" negated lists.
- Update this handoff **only** when the user is about to switch sessions.
- Notebook cells go **in chat**, never into `docs/KAGGLE.md`.
- Before running anything that writes files, say what will run. Ask before
  downloading, installing, committing or pushing. When the user says
  "commit", commit. The user usually pushes and merges PRs; push or open a PR
  only when asked.
- Do not create new branches unless asked (`phase3b/confidence` is approved).
  Never commit directly to `main`; doc fixes go through a branch + PR.
- One step at a time: finish, report, wait. Never invent numbers (including
  run times). `test` is used; never use it again for decisions.
- Stage B settings stay frozen; any Stage B code change needs a one-page
  spec, approval, tests and a LOG entry. Decisions already approved are not
  reopened.
- Downloaded files: the user unzips Kaggle output into the repo folder by
  habit; move it to a new folder under `~/AFT_artifacts/` before anything
  else, read it with `python3 -I` from outside that folder, and copy only
  result files into `results/`.
- Exam work runs in a separate session (prompt:
  `~/AFT_artifacts/presentation/EXAM_SESSION_PROMPT.md`).
