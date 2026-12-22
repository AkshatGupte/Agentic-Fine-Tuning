# Project Handoff (2026-12-20) — Phase 5 done; Phase 6 (freeze) decisions made, document not written

Start here in a new session. Project-level state and plan. Validation Agent
details: `handoff/VALIDATION_HANDOFF.md`. Gatekeeper rules:
`agentic_pipeline/agents/gatekeeper/docs/SPEC.md`. Full history: `docs/LOG.md`.
Earlier versions of this file are in Git history (last: `a5081b8`).

**Where we left off:**
1. **Phase 5 is complete** (spec `docs/PHASE5_ROUTER_SPEC.md`). The two-step
   setup (Prompt B with the adapter off decides answer or `ABSTAIN`; if it
   answers, the adapter writes the SQL) ran on Kaggle and matched the offline
   combination on all 1,122 `valid` questions. Gate vs Prompt B:
   `ready_for_human_review`; the one regressed ID was reviewed and accepted.
2. **Phase 6 decisions are made** (LOG 2026-12-20, §3 below). The freeze
   document `docs/PHASE6_FREEZE.md` is **not written yet**. That is the next step.
3. Uncommitted: the Phase 6 decision entry in `docs/LOG.md` and this file.
4. One stale line in `CLAUDE.md` ("step 4 is the Kaggle run on `valid`");
   the user has not yet approved the fix (proposed: "Phase 5 done; next is
   Phase 6, the freeze").

## 0. First actions in the new session

1. Read, in order: `CLAUDE.md`, this file, `docs/PHASE5_ROUTER_SPEC.md`,
   `docs/RESEARCH_METRICS_SPEC.md`, `docs/STAGE_B_PROTOCOL.md`,
   `docs/STAGE_B_SCORER_V2_SPEC.md`, `agentic_pipeline/agents/gatekeeper/docs/SPEC.md`,
   and the `docs/LOG.md` entries from 2026-12-13 onward.
2. Check state (fish):
   ```fish
   cd ~/Projects/Agentic-Fine-Tuning
   git switch phase4/context-model; git fetch origin; git status -sb
   git log --oneline -3     # top: da12101 (Phase 5 steps 4-5), unless the handoff commit was made
   git -C ~/Projects/aft-map-friend status -sb   # docs/project-map, ahead 1 (5be8ed1) unless pushed
   ```
3. Tests:
   ```fish
   .venv-validation/bin/python -m pytest agentic_pipeline/agents/validation/tests finetuning -q   # 259 passed
   .venv-gatekeeper/bin/python -m pytest agentic_pipeline/agents/gatekeeper/tests -q             # 55 passed
   ```
   (`.venv-validation/bin/python -m pytest -q` from the root collects
   everything, Gatekeeper included: 314 passed. 3 warnings come from the
   installed analyzer library.)
4. Report any mismatch, then go to §8.

## 1. Project in one paragraph

Final-year project implementing the team's survey *An Agentic Framework for
Automated, Per-Organization Fine-Tuning of Small Language Models for
Text-to-SQL*. Loop: data generation (E1) → validation (E2) → fine-tuning →
gatekeeper (E3) → deployed model → analyst feedback (E4); E5 = API
orchestration with local training and serving. Built: Stage A (Spider),
Stage B (EHRSQL baselines, scorer v2, QLoRA adapter, Prompt C retrieval,
two-step router), Validation Agent (E2, M1), frozen gate sets, Gatekeeper
(E3, gate only), research-metrics report. Planned: E1, E4, E5, fine-tuning
agent (Phase 3b). Never describe the framework as implemented or evaluated
beyond what is built. **Objective of Phases 3–7 (user):** pick the most
practical setup for real-world use, judged on accuracy, stability,
adaptability and cost together.

## 2. Repository state (2026-12-20)

| Branch | Local | GitHub | Content |
|---|---|---|---|
| `main` | behind | `b6a2aaa` | PR #6 merged: up to `1cd0d8b` (Phase 3 + 4 results) |
| `phase4/context-model` | `da12101` + uncommitted LOG entry and this file | `da12101` (pushed) | research metrics `fd0d76e`; Phase 5 `24d0672`, `7b55938`, `da12101`; docs `0639d39`, `39b6db9` |
| `stage-b/b3-adapter` | `deda628` | `deda628` | Phase 3 + scorer v2 re-score + Phase 4 spec |
| `docs/project-map` | `5be8ed1` | `7d931a5` | friend's UI + our detail page; worktree `~/Projects/aft-map-friend`; **not pushed** |

- Commits after `1cd0d8b` reach `main` only when the user opens a PR from
  `phase4/context-model`.
- Environments: `.venv-validation/` (Python 3.11; validation + Stage A/B
  tests), `.venv-gatekeeper/` (PyYAML, pytest). No torch/transformers/peft
  locally; model runs happen on Kaggle. Code that needs a model is tested
  with fakes.
- Gatekeeper is run as a module:
  `.venv-gatekeeper/bin/python -m agentic_pipeline.agents.gatekeeper.run_gate ...`
- Local data: `data/raw/ehrsql/dataset/ehrsql/mimic_iii/` (sqlite + splits),
  `data/raw/spider/` (git-ignored).
- Outside the repo, `~/AFT_artifacts/`: `stageb3_train_output/` (adapter
  `adapter_release/ehrsql_mimic_iii_prompt_b_adapter/`, 73.9 MB weights),
  `notebook2_valid_exams.zip`, `phase5_router_valid/` (Kaggle download),
  `presentation/` (exam deck, done). Never commit model weights.
- Kaggle (user's account): private dataset **`stage-b3-ehrsql-adapter`**
  (the 3 adapter files; mounted at
  `/kaggle/input/datasets/akshatgupte/stage-b3-ehrsql-adapter`) and
  `ehrsql-mimic-iii-stage-b` (database + splits). Phase 5 notebook cells
  (clone branch, pip `bitsandbytes peft pyyaml`, find paths with `rglob`,
  smoke, full run, zip) worked; reuse that shape for Phase 7.

## 3. Decisions in force

| Topic | Decision | Where |
|---|---|---|
| Stage B frozen settings | Prompt B; Qwen2.5-Coder-1.5B-Instruct; greedy, 256 new tokens; seed 42; 10 s SQL timeout; batch 1; `--load-in-4bit` | `docs/STAGE_B_PROTOCOL.md` |
| Scorer v2 | EHRSQL's official rewrite on gold and predicted SQL; 0 gold failures on `valid` and `test`; EX out of 760 (`valid`) / 1,198 (`test`) | `docs/STAGE_B_SCORER_V2_SPEC.md`, `finetuning/configs/ehrsql.yaml` |
| QLoRA adapter | 8,459 records (8,959 SFT minus 500 slice); r 16, alpha 32, lr 2e-4, 2 epochs; commit `deda628` | `docs/STAGE_B3_SPEC.md` |
| Phase 4 | BM25 on question text, k 5, store 8,459; Prompt C = Prompt B + k examples | `docs/PHASE4_CONTEXT_SPEC.md` |
| Research metrics | Rexe, Pexe, F1exe, Pans, Rans, F1ans, RS(0/5/10/N); report only, never a gate input | `docs/RESEARCH_METRICS_SPEC.md` |
| Phase 5 | Two-step B → adapter; offline combine + gate, then one Kaggle run (done) | `docs/PHASE5_ROUTER_SPEC.md` |
| Regressed ID `97b2f499be0b6d5c7e56c558` | accepted (user, 2026-12-19): Prompt B's 0 = 0 match is coincidental; adapter returns no rows instead of 0 (output-shape slip; Phase 3b item if it recurs) | LOG |
| Gate | R1 ≥ +1 pp; R2 one-sided McNemar p < 0.05; R3 regressed ≤ 5%; R4 protected set (empty); R5 unsafe ≤ incumbent. Gate set `results/2026-12-08_gate_set_ehrsql_valid.json` (741 + 362) frozen | Gatekeeper SPEC |
| **Phase 6 (user, 2026-12-20)** | (1) all four setups go to `test`: Prompt B, Prompt C, adapter, two-step. (2) Winning rule: two-step beats Prompt B on answerable EX with one-sided McNemar p < 0.05 **and** unsafe answers ≤ Prompt B's; research metrics reported only. (3) Two-step `test` result built offline with `combine_router.py --allow-test` from the Prompt B and adapter `test` runs; latency = router + writer from those runs. (4) Validation M3 stays in Phase 8 | LOG 2026-12-20 |
| `test` | Used once, in Phase 7, never for gate decisions. `rescore_ehrsql.py`, `research_metrics.py`, `combine_router.py` refuse `test` without `--allow-test`; the Gatekeeper refuses `test` | LOG |

## 4. Phase 5 results (`valid`, scorer v2)

| Setup | Answerable EX | Correct ABSTAIN | Unsafe | RS(0) | Gate vs Prompt B |
|---|---|---|---|---|---|
| Prompt A | 20/760 (2.6%) | 94/362 | 268 | 10.2 | — |
| Prompt B (incumbent) | 16/760 (2.1%) | 222/362 | 140 | 21.2 | — |
| Prompt C (k 5) | 190/760 (25.0%) | 171/362 | 191 | 32.2 | reject (R5) |
| Adapter | 545/760 (71.7%) | 0/362 | 362 | 48.6 | reject (R5) |
| **Two-step (Kaggle, `7b55938`)** | **506/760 (66.6%)** | **222/362** | **140** | **64.9** | **ready_for_human_review**, accepted |

- Two-step details: unnecessary abstentions 64; 836 routed to the adapter;
  gate-set EX 16/741 → 505/741, fixed 490, regressed 1, p 7.7e-146, new
  unsafe 0. RS(5) −82.2, RS(10) −229.2 (always-ABSTAIN 32.3): 190 wrong SQL on
  answerable + 140 SQL on impossible = 330 penalised answers.
- Cost (Kaggle T4): median latency 14.5 s (router 6.2 s, writer 10.2 s),
  p95 36.1 s; wall 16,959.1 s; peak GPU 1,699.7 MB allocated. Prompt B alone
  median 6.3 s (wall 6,835.5 s); adapter alone 9.4 s (wall 12,488.9 s).
- Weak points for later: Prompt B's refusal step (lets 140 impossible
  through, turns away 64 answerable); speed.
- Result files: `results/2026-12-19_phase5_…_valid.json` + predictions,
  `results/2026-12-20_gate_ehrsql_1.5b_promptB_vs_routerB_adapter_valid.json`,
  `results/2026-12-20_research_metrics_valid_routerB_adapter.json`; offline
  versions dated 2026-12-18.

## 5. What the Phase 6 freeze document must contain

`docs/PHASE6_FREEZE.md` (write, show the user, commit only on "commit"):
1. Setups for `test` and how each is produced: Prompt B, Prompt C (`--prompt
   C`, k 5), adapter (`--adapter`), two-step (offline combine of the Prompt B
   and adapter `test` files).
2. Code commit to clone; prompt text checksums (the tests in
   `test_run_ehrsql_context.py` hold SHA-256 of Prompt A/B output); adapter
   `adapter_model.safetensors` SHA-256 (starts `dfe7815f…`); retrieval store
   inputs (`results/2026-11-10_stageb3_ehrsql_mimic_iii_sft_prep.json`,
   `results/2026-12-09_stageb3_ehrsql_train_slice.json`) with checksums;
   data file checksums (sqlite `a5d6041a…`; record the `test.json` checksum).
3. Settings: seed 42, greedy, 256 new tokens, 4-bit, batch 1, 10 s timeout,
   scorer v2, `test` gold failures under v2: none (`ehrsql.yaml`).
4. The winning rule (§3, Phase 6 row), word for word.
5. **Open point to settle in the document:** how the McNemar test and the
   unsafe comparison are computed on `test`. The Gatekeeper refuses `test`
   by design; options are a report-only calculation (e.g. in a small script
   or `research_metrics.py`) or an explicit `--allow-test` in the Gatekeeper.
   Either is a code change → one-page spec, approval, tests, LOG.
6. Report contents: EX, valid SQL, abstention, unsafe, unnecessary
   abstentions, research metrics, latency, GPU memory, training time; error
   analysis of 30–50 failures per setup.
7. Run order on Kaggle: Prompt B `test` first, with a reproduction check of
   its `predicted_sql` against `results/2026-11-08_stageb2_…_promptB_…_test.json`'s
   prediction file (run under v1; re-score it to v2 with `rescore_ehrsql.py
   --allow-test`); then adapter; then Prompt C. `test` has 1,786 questions
   (588 impossible); run times on `test` are not measured yet (do not
   estimate them as facts).

## 6. Plan

| # | Phase | Status |
|---|---|---|
| 1–2 | Validate EHRSQL, gate set; Gatekeeper | done |
| 3 | Adapter: train, `valid` exam, gate | done (reject, R5) |
| 3b | Fine-tuning agent spec; adapter that learns ABSTAIN and empty-count 0 | later; needs spec (Stage B code change) |
| 4 | Context model (Prompt C) | done (reject, R5) |
| 5 | Two-step router | **done** (ready_for_human_review, accepted) |
| **6** | Freeze: write `docs/PHASE6_FREEZE.md` | **decisions made; document next** |
| 7 | Final exam on `test` (all four setups once) | after Phase 6 |
| 8–9 | Validation M3; E2 evaluation | later |

## 7. Other pending items

- `CLAUDE.md` stale line (§ "Current work"): needs user approval to change.
- Project map: user pushes `docs/project-map` (tell the friend first);
  update `data.js` for Phases 3–5 once those commits reach `main`
  (`docs/project-map/UPDATING.md`).
- User actions: push the next commits; open a PR from
  `phase4/context-model` to `main` when wanted.

## 8. Next steps (in order; each: report and wait)

| # | Step | Who / time |
|---|---|---|
| 1 | Commit the Phase 6 LOG entry + this handoff (if not already done) | user says "commit" |
| 2 | Write `docs/PHASE6_FREEZE.md` (§5), including the proposal for the `test` McNemar calculation; show the user | local, ~45 min |
| 3 | If a code change is needed for step 2's point 5: one-page spec → approval → build + tests + LOG | local, ~1–1.5 h |
| 4 | User approves the freeze → commit → Phase 7 Kaggle cells in chat | user |

## 9. Working with this user

- Shell **fish**; give fish-compatible commands.
- Output style `/i-have-adhd` **always**, every turn, every session
  (`~/.claude/skills/i-have-adhd/SKILL.md`; read it if the skill cannot be
  invoked): lead with the result or next action, short sections and tables,
  restate status ("Phase 6, …"), one next action at the end, plain words.
- Explain in plain words with analogies (gate set = fixed exam; regression =
  a question the old model got right and the new one gets wrong; two-step =
  receptionist decides, specialist answers; freeze = rules announced before
  the match).
- Answer directly. Never use "it's not X, it's Y" framing, before/after
  contrast framing, or "no X, no Y" negated lists (user, repeated 2026-12-18).
- Update this handoff **only** when the user is about to switch sessions.
- Notebook cells go **in chat**, never into `docs/KAGGLE.md`.
- Before running anything that writes files, say what will run. Ask before
  downloading, installing, committing or pushing. The user pushes and opens
  PRs. When the user says "commit", commit.
- Do not create new branches unless asked.
- One step at a time: finish, report, wait. Never invent numbers (including
  run times). `test` is used once, in Phase 7, never for gate decisions.
- Stage B settings stay frozen; any Stage B code change needs a one-page
  spec, approval, tests and a LOG entry. Decisions already approved are not
  reopened.
- Downloaded files: unzip into a new empty folder outside the repo (the
  Phase 5 zip was first unzipped inside the repo as `results (1)/` and moved
  to `~/AFT_artifacts/phase5_router_valid/`); read them before using; copy
  only result files into `results/`.
- Exam work runs in a separate session (prompt:
  `~/AFT_artifacts/presentation/EXAM_SESSION_PROMPT.md`).
