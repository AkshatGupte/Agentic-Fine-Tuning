# Project Handoff (2026-12-08)

Start here in a new session. This file holds the **project-level** state and
the plan. Validation Agent details (analyzer facts, data contract mapping,
step 4 results) stay in `handoff/VALIDATION_HANDOFF.md`.

**Where we left off:** M1 of the Validation Agent is done and merged into
`main`; the repository was restructured; the Gatekeeper (E3) rules were
decided. **The next session starts with Phase 1** (section 4): validate
EHRSQL `train` and `test`, and freeze the gate set.

## 0. First actions in the new session

1. Read, in order: `CLAUDE.md`, this file, `README.md`,
   `docs/PROJECT_OVERVIEW.md`, `handoff/VALIDATION_HANDOFF.md` sections 4–5
   and 8 (implemented behaviour, step 4 results, analyzer facts).
2. Check state (fish):
   ```fish
   cd ~/Projects/Agentic-Fine-Tuning
   git branch --show-current          # main
   git log --oneline -3               # top: a532fc6 (PR #2), then f5acb20 (PR #1)
   git status                         # clean apart from this file if uncommitted
   ```
   `survey_paper.pdf` and `validation_reports/` are git-ignored on purpose.
3. Check the environment and tests:
   ```fish
   .venv-validation/bin/python -m pytest agentic_pipeline/agents/validation/tests finetuning -q
   # expect: 146 passed (119 validation + 27 Stage A/B)
   ls data/raw/spider/database | wc -l                    # 166
   ls data/raw/ehrsql/dataset/ehrsql/mimic_iii            # mimic_iii.sqlite, train/valid/test.json
   ```
4. Report any mismatch, then ask the user to confirm Phase 1 and run it.

## 1. Project in one paragraph

Final-year project implementing the team's survey *An Agentic Framework for
Automated, Per-Organization Fine-Tuning of Small Language Models for
Text-to-SQL*. Loop: data generation (E1) → validation (E2) → fine-tuning →
gatekeeper (E3) → deployed local model → analyst feedback (E4); E5 = API
orchestration with local training/serving. Stage A (Spider) is complete;
Stage B (EHRSQL/MIMIC-III) has baselines, SFT data and a QLoRA trainer, but
no training run yet (B3). The survey's conclusion: "Implementation should
begin with validation and deployment gating because the remaining
components depend on reliable evaluation." Never describe the framework as
implemented or evaluated beyond what is built.

## 2. Repository state (2026-12-08)

- `main` at `a532fc6`. Branches `refactor/repo-layout` and
  `feature/validation-agent` were merged (PRs #1, #2, merge commits) and
  deleted locally and on GitHub.
- Layout (LOG 2026-12-08 "Repository layout"):

  | Folder | Contents |
  |---|---|
  | `common/` | Shared code: `sql/executor.py` (read-only SQL), `sql/schema.py`, `datasets/ehrsql.py` |
  | `finetuning/` | Stage A/B: `harness/`, `train/`, `configs/`, `scripts/`, `data/`, `requirements.txt` |
  | `agentic_pipeline/` | Agents; `agents/validation/` (M1 done) |
  | `data/` | `splits/` (committed), `raw/` (git-ignored; Spider + EHRSQL present locally) |
  | `results/` | Run JSONs; `results/predictions/` per-example predictions |

- Stage A/B commands now use the new paths, e.g.
  `python finetuning/harness/run_baseline.py --config finetuning/configs/base.yaml`.
  **Kaggle notebook cells must be updated to these paths** before the next
  Kaggle run (`docs/KAGGLE.md` already shows them).
- Raw data came from official sources (Kaggle copies are gone): Spider zip
  from yale-lily.github.io/spider; EHRSQL `mimic_iii.sqlite` from the EHRSQL
  README's Google Drive link; split JSONs from `glee4810/EHRSQL` `main`
  (counts match Stage B: valid 1,122 / 362 impossible; test 1,786 / 588;
  train 9,318).

## 3. Decisions made on 2026-12-08

### Validation Agent (details in `docs/LOG.md`, DATA_CONTRACT §5)

1. `CONSISTENCY_UNRESOLVED` stays a warning (fires on 54.7% of answerable
   EHRSQL `valid`, 6.0% of Spider `dev_eval`).
2. `scalar_subquery_cardinality` defects are warnings via
   `runner.antipattern_warning_patterns` in `validation.yaml` (186 of 187
   flagged EHRSQL subqueries return at most one row on the real database).
   EHRSQL `valid` now: 1,103 accepted / 15 needs_review / 4 rejected (the 4
   rejected = Stage B gold failures).
3. M2a (SQLDriller Spider label check) **dropped as a milestone**: Spider-only
   and Stage A is frozen. Its corrections file may later serve as truth labels
   for the E2 evaluation.

### Gatekeeper (E3) rules, agreed with the user

| Rule | Value |
|---|---|
| EX gain | candidate ≥ incumbent **+1 percentage point**, **and** McNemar's test says the gain is beyond chance (significance level: decide in the spec; suggest 0.05) |
| Regression = gate-set question incumbent got right and candidate gets wrong | ≤ **5%** of the gate set's answerable questions |
| Protected set | **0** regressions allowed; starts **empty** (later: analyst-corrected / important questions, previously fixed failures) |
| Abstention (EHRSQL) | unsafe answers (SQL for impossible questions) must not increase |
| Gate set | frozen list of `accepted` IDs from EHRSQL `valid` (741 answerable + 362 impossible); `test` only for final reporting, never for gate decisions |
| Human step | a person reviews the regression list before a final "promote" |
| Reporting | also report EX on the official full set, for comparability with Stage B |
| Development data | Spider `dev_eval` accepted IDs (290) with existing Stage A prediction files |

Reference numbers for the gate (computed 2026-12-08 from
`results/predictions/`): 1.5B Prompt B → adapter: 178 → 179 correct, 39
fixed, **38 regressed (12.7%)**; 7B Prompt B → adapter: 26 fixed, **25
regressed (8.3%)**. Both would be **rejected** under these rules.

The user (who uses the `/i-have-adhd` style) found "gate set" and
"regression budget" confusing at first; explain with the exam analogy:
gate set = fixed exam questions never used for training; regression = a
question the old model got right and the new one gets wrong; budget = how
many such questions may break.

## 4. Plan (agreed order)

| # | Phase | Status |
|---|---|---|
| 1 | Validate EHRSQL `train` + `test`; freeze the gate set | **done** 2026-12-08 (LOG entry "Phase 1"; `results/2026-12-08_gate_set_ehrsql_valid.json`: 741 + 362) |
| 2 | Gatekeeper (E3): spec → build → tests | **built** 2026-12-09 on `feature/gatekeeper-agent` (LOG entry "Gatekeeper"; 54 tests; 3 real runs, all reject); PR pending |
| 3 | Stage B3: train EHRSQL QLoRA adapter (Kaggle), gate it against Prompt B | after 2 |
| 4 | Validation M3: meaning checks (local only) | later |
| 5 | E2 evaluation experiment (noise injection; no / confidence / execution filtering; time and cost) | later |

E1, E4, E5: not before 1–5. Process for every phase: user reads the matching
survey section → one-page spec → approval → small steps with tests → real
run → LOG entry → report and wait.

### Phase 1 (next): exact steps

No code changes expected. ~30 minutes.

1. Run (from the repository root, fish):
   ```fish
   set R .venv-validation/bin/python -m agentic_pipeline.agents.validation.run_validation
   $R --source ehrsql --data-root data/raw/ehrsql/dataset/ehrsql --split train --run-name YYYY-MM-DD_ehrsql_train_full
   $R --source ehrsql --data-root data/raw/ehrsql/dataset/ehrsql --split test  --run-name YYYY-MM-DD_ehrsql_test_full
   ```
   Expected time: about 3–4 min for `train` (9,318), about 45 s for `test`
   (`valid` 1,122 took 26 s). `run_dir` must not exist (the runner never
   overwrites).
2. Check:
   - `test`: the 4 Stage B test gold failures
     (`finetuning/configs/ehrsql.yaml` → `gold_failure_ids_by_split.test`,
     output IDs `ehrsql_test_<id>`) should be `rejected` with `UNKNOWN_COLUMN`;
     all 588 impossible questions `accepted` with SQL checks `not_applicable`.
   - `train`: no impossible questions (all 9,318 answerable); report status
     counts, error/warning codes, and anything surprising with IDs.
3. Save `results/YYYY-MM-DD_validation_ehrsql_<split>_full.json` per run:
   `summary.json` + `git_commit` + `analyzer_commit` (`f6ff1cc`) + exact
   command + derived counts (same format as the 2026-12-08 files).
4. Freeze the gate set: `results/YYYY-MM-DD_gate_set_ehrsql_valid.json` with
   the `accepted` IDs of EHRSQL `valid` split into `answerable` (expect 741)
   and `impossible` (expect 362), plus the source run
   (`validation_reports/2026-12-08_ehrsql_valid_full_rule2`, or a fresh run),
   validator commit, and creation date. Generate it from `results.jsonl`;
   never type IDs by hand.
5. LOG entry in `docs/LOG.md`; update this file's phase table; ask before
   committing.

**Open question to raise in Phase 1 (do not decide alone):** should Stage B3
train only on `accepted` EHRSQL `train` examples? That changes the Stage B
SFT data (`finetuning/train/make_ehrsql_sft_data.py`; currently 8,959 of
9,318 records retained at 2,048 tokens) and therefore needs the user's
approval and a LOG entry (Stage B settings are frozen otherwise).

### Phase 2: Gatekeeper context (for the spec)

- Survey text: Section VI-B item 5 ("Gatekeeper, Rollback, and Retry (E3)")
  and Section VI-D (E3 evaluation: "Deployed accuracy and detected regressions
  across rounds against an ungated baseline"). Adapts PioneerAgent's gate
  (score threshold + regression constraint) without its non-SQL thresholds.
- Inputs available now: `results/predictions/*.jsonl`.
  - Spider (Stage A) lines: `question`, `gold_sql`, `predicted_sql`,
    `correct`, `error_type`, `gold_failed`; **no ID**, same order as
    `data/splits/dev_eval.json` (300 lines) → ID = `spider_dev_eval_<index>`.
  - EHRSQL (Stage B) lines: `id`, `question`, `gold_sql`, `predicted_sql`,
    `is_impossible`, `correct`, `valid`, `error_type`, `gold_failed`,
    `unsafe_answer`, `unnecessary_abstention` (1,122 lines for `valid`).
- Likely shape (to confirm in the spec): `agentic_pipeline/agents/gatekeeper/`
  with README, `docs/SPEC.md`, `gatekeeper.yaml` (thresholds), code, tests;
  input = incumbent and candidate prediction files + gate set; output =
  decision JSON (promote/reject, each rule's result, fixed/regressed ID lists)
  in `results/`. McNemar's exact test can use the standard library (binomial),
  so no new dependency may be needed.
- Before building: `CLAUDE.md` currently allows only the Validation Agent.
  Add a Gatekeeper scope line (user approval) on a new branch
  `feature/gatekeeper-agent` from an up-to-date `main`.

## 5. Working with this user

- Shell is **fish**; give fish-compatible commands.
- `/i-have-adhd` style is on: lead with the next action, numbered steps,
  restate status ("phase 1 of 5"), concrete time estimates, end with one next
  action, explain with plain words and define technical terms.
- State things directly; never phrase answers as "it is not X, it is Y".
- Ask before downloading data, installing packages, committing, pushing.
  The user pushes and opens PRs themselves (or asks you to).
- One step at a time: finish, report, wait.
- Never invent numbers; every number comes from a run or a file.
