# Project Handoff (2026-12-25): next is E1 (data generation) with OmniSQL-style synthesis

Read this first in a new session. It covers the project state and the plan.
Validation Agent details: `handoff/VALIDATION_HANDOFF.md`. Gatekeeper rules:
`agentic_pipeline/agents/gatekeeper/docs/SPEC.md`. Full history: `docs/LOG.md`.
Earlier versions of this file are in Git history (last: `fcf9d18`).

**Where we left off:**
1. **Phase 3b step 1 is done and merged.** The confidence cut-off
   (`docs/PHASE3B_REPORT.md`) works like this: the adapter writes SQL; if the
   maximum token entropy is above 1.0838, the answer becomes `ABSTAIN`.
   - The user accepted **adapter + cut-off as the incumbent** (2026-12-24).
   - Phase 3b step 2 (generated impossible questions) is **postponed**. Its
     draft `docs/PHASE3B_GENERATED_IMPOSSIBLE_SPEC.md` is not approved.
2. **Validation M2b (leakage check) is done and merged** (PR #13, `fcf9d18`).
   It found 2 leaked `valid` questions and 5 leaked `test` questions. About
   15% of questions have SQL overlap, and over 90% share a template with
   training.
3. **The user chose to build E1, data generation (2026-12-25).** The scope
   override is approved and written in `CLAUDE.md` and in `docs/LOG.md`
   ("Data generation (E1): scope override and method choice"). **The method
   is A:** OmniSQL's SQL synthesis + question synthesis on our existing
   MIMIC-III database, written as our own code, with a local Qwen model.
4. **Uncommitted on `main`:** the `CLAUDE.md` and `docs/LOG.md` edits for the
   override, plus this file. They need a branch before committing (§8 step 1).

## 0. First actions in the new session

1. Read, in order: `CLAUDE.md`, this file, the newest `docs/LOG.md` entries
   (2026-12-24 onward), the survey's E1 part (`survey_paper.pdf` §VI-B.1 and
   the E1 evaluation in §VI-D), and the OmniSQL files listed in §5.
2. Check state (fish):
   ```fish
   cd ~/Projects/Agentic-Fine-Tuning
   git status -sb               # main, with M CLAUDE.md, M docs/LOG.md, M handoff/HANDOFF.md
   git log --oneline -1         # fcf9d18 (Merge PR #13), unless newer
   git worktree list            # main folder, aft-map-friend, aft-validation-m2
   ```
3. Run the tests and write down the counts. The last recorded counts were
   282 + 55 before Phase 3b and M2b; both added tests since.
   ```fish
   .venv-validation/bin/python -m pytest agentic_pipeline/agents/validation/tests finetuning -q
   .venv-gatekeeper/bin/python -m pytest agentic_pipeline/agents/gatekeeper/tests -q
   ```
4. Report any mismatch, then go to §8.

## 1. Project in one paragraph

This final-year project implements the team's survey *An Agentic Framework
for Automated, Per-Organization Fine-Tuning of Small Language Models for
Text-to-SQL*. The survey's loop:
- data generation (E1) → validation (E2) → fine-tuning → gatekeeper (E3) →
  deployed model → analyst feedback (E4);
- E5 is API orchestration, with training and serving done locally.

**Built:**
- Stage A (Spider)
- Stage B (EHRSQL): baselines, scorer v2, QLoRA adapter, Prompt C retrieval,
  two-step router, final exam
- Phase 3b step 1 (confidence cut-off)
- Validation Agent (E2: M1, M2b)
- Gatekeeper (E3, gate only)
- research metrics and the project map

**Now:** E1. **Later:** E4, E5, Validation M3.

Never describe the framework as implemented or evaluated beyond what is
built.

**Objective (user):** pick the most practical setup for real-world use,
judged on accuracy, stability, adaptability and cost together.

The user wants to build the main parts (agents) now and split evaluation work
among the three team members later.

## 2. Repository state (2026-12-25)

| Branch / folder | Commit | Content |
|---|---|---|
| `main` (main folder `~/Projects/Agentic-Fine-Tuning`) | `fcf9d18` | everything through PR #13; 3 uncommitted doc edits (see above) |
| `docs/project-map` (worktree `~/Projects/aft-map-friend`) | `dee5320` | map branch; up to date through Phase 3b; **M2b not yet on the map** |
| `feature/validation-m2` (worktree `~/Projects/aft-validation-m2`) | `b926895` | merged in PR #13; can be deleted when the user wants |
| `phase3b/confidence`, `docs/phase3b-wrapup` | — | merged; can be deleted when the user wants |
| **`~/Projects/OmniSQL`** | `a66d732` | **clone of github.com/RUCKBReasoning/OmniSQL, outside the repo; reference only, never run its code** |

- Environments:
  - `.venv-validation/` (Python 3.11): validation, plus Stage A/B tests.
  - `.venv-gatekeeper/`: PyYAML, pytest.
  - Locally there is no torch, transformers or peft. Model runs happen on
    Kaggle. Code that needs a model is tested with fakes.
- Local data (git-ignored):
  - `data/raw/ehrsql/dataset/ehrsql/mimic_iii/` (sqlite + splits)
  - `data/raw/spider/`
- Outside the repo, `~/AFT_artifacts/`: Kaggle downloads and the adapter
  (`stageb3_train_output/adapter_release/...`). Never commit model weights.
- Kaggle (user's account):
  - Private datasets: `stage-b3-ehrsql-adapter` and
    `ehrsql-mimic-iii-stage-b`.
  - Notebook shape that works: clone with the `GITHUB_TOKEN` secret and pin
    a commit → code check → `pip install -q bitsandbytes peft pyyaml` and
    print versions → find paths with `rglob` and SHA-256 checks → smoke run →
    full run via `subprocess.run(check=True)` with a log file → zip.
  - Use Save Version → Save & Run All. Only one GPU notebook at a time.
    Choose T4 ×1; past runs used ×2 by mistake and their timings carry a note.

## 3. Decisions in force

| Topic | Decision | Where |
|---|---|---|
| Stage B frozen settings | Prompt B; Qwen2.5-Coder-1.5B-Instruct; greedy decoding, 256 new tokens; seed 42; 10 s SQL timeout; `--load-in-4bit` | `docs/STAGE_B_PROTOCOL.md` |
| Scorer v2 | EHRSQL's official rewrite applied to gold and predicted SQL | `docs/STAGE_B_SCORER_V2_SPEC.md` |
| QLoRA adapter | 8,459 records (8,959 SFT records minus the 500-record held-out train slice); r 16, alpha 32, lr 2e-4, 2 epochs | `docs/STAGE_B3_SPEC.md` |
| Gate | R1 ≥ +1 pp; R2 one-sided McNemar p < 0.05; R3 regressed ≤ 5%; R4 protected set; R5 unsafe ≤ incumbent. Gate set: 741 answerable + 362 impossible `valid` questions | Gatekeeper SPEC |
| **Incumbent** | **Adapter + confidence cut-off** (max token entropy > 1.0838229656219482 → `ABSTAIN`): `valid` 540/760, gate set 535/741, unsafe 125 | `docs/PHASE3B_REPORT.md` |
| **`test` split** | **Closed for every purpose** (`docs/PHASE6_FREEZE.md` §9). M2b's later read of `test` is a recorded exception. Use `valid`, the gate set and the train slice only | LOG 2026-12-25 |
| Phase 3b step 2 | Postponed; draft spec not approved | LOG 2026-12-24 |
| **E1 scope** | Approved for E1 only. The feedback loop (E4) stays out of scope | `CLAUDE.md`, LOG 2026-12-25 |
| **E1 method** | A: OmniSQL SQL synthesis → question synthesis on the MIMIC-III database. Database synthesis skipped. Our own code. Local Qwen on Kaggle. The missing code license is not a blocker (user's call) | LOG 2026-12-25 |
| Privacy | MIMIC-III rows and values never go to an external API. OmniSQL's SQL prompt includes database values, so model calls must stay local | `CLAUDE.md` |

## 4. E1 background (from the step 1 source check, 2026-12-25)

The survey (§VI-B.1) says: "Schema metadata and logs become (question,
schema, SQL) examples through schema-based generation and reverse labeling
(Wolff et al. 2025; Cheng et al. 2025). OmniSQL-7B is a candidate base
model." For E1 evaluation (§VI-D), it calls for "organization-specific
held-out accuracy against the base model, prompting, and a general
fine-tuned open model."

| Method | Code | Why chosen or not |
|---|---|---|
| **OmniSQL** (Li et al. 2025) | public `data_synthesis/` | **chosen.** Steps can start anywhere, any LLM plugs in via `llm_inference()`, and it runs on our own database |
| SQaLe (Wolff et al. 2025) | dataset only | no code; Qwen3-30B and up to 100× H100 |
| SQLord (Cheng et al. 2025) | none found | trains a reverse model on developers' (SQL, comment) pairs, then labels raw SQL logs; we have no logs |

A possible later add-on, **not chosen yet**: train a SQLord-style reverse
model (SQL → question) on our 8,459 training pairs so questions sound like
EHRSQL. Only consider it if plain OmniSQL questions look wrong.

## 5. OmniSQL files to read (in `~/Projects/OmniSQL/data_synthesis/`)

| Step | Files |
|---|---|
| Overview | `README.md` |
| SQL synthesis | `sql_synthesis/README.md`, `generate_sql_synthesis_prompts.py`, `synthesize_sql.py` (`llm_inference` at line 19), `post_process_sqls.py`, `prompt_templates/sql_synthesis_prompt.txt`, `prompt_templates/sqlite_funcs.json` |
| Question synthesis | `question_synthesis/README.md`, `generate_question_synthesis_prompts.py`, `synthesize_question.py` (`llm_inference` at line 5), `post_process_questions.py`, `prompt_templates/question_synthesis_prompt.txt` |

What the code does, as seen so far (confirm by reading the code):
- **SQL prompts** take the schema, sampled database values, a complexity
  level and SQLite functions.
- **SQL post-processing** keeps only SELECT queries, drops syntax errors and
  timeouts, and dedups by template.
- **Question synthesis** samples several questions per SQL at temperature
  0.8, then picks one by semantic consistency (sentence-transformers).

## 6. Things the E1 spec must settle (questions for the user; don't decide them alone)

1. **Where it lives:** `agentic_pipeline/agents/data_generation/`, with its
   own README, docs, requirements, code and tests, like validation and
   gatekeeper. It needs its own branch, and a worktree if the user wants one.
2. **Generator model:**
   - Qwen2.5-Coder-1.5B, our base model, versus a larger local Qwen
     (for example 7B) on a Kaggle T4.
   - Survey note: OmniSQL-7B is named as a candidate base model, which is a
     separate choice.
3. **EHRSQL conventions:** generated SQL should follow EHRSQL style, or the
   new examples will clash with the 8,459 we have. Points to cover:
   - time placeholders and "current time"
   - `*_lower` columns
   - typical joins on `hadm_id`

   The existing train SQL can serve as style examples in the prompt.
4. **Filtering:** run every generated pair through the Validation Agent (E2)
   and keep only `accepted`. Run the M2b leakage check (`leakage.py`) against
   `valid`, and drop any pair that matches a `valid` question or its SQL.
5. **How much to generate**, and the Kaggle GPU budget. Never invent run
   times.
6. **How to judge it (E1 evaluation):** retrain the adapter on 8,459 records
   plus the generated pairs, score it on `valid`, and gate it against the
   incumbent. The comparisons the survey wants (base model, prompting, a
   general fine-tuned model) are evaluation work the team may split later.
7. **Impossible questions:** whether E1 also generates `ABSTAIN` examples.
   That overlaps the postponed Phase 3b step 2; ask before mixing them.

## 7. Plan

| # | Phase | Status |
|---|---|---|
| 1–7 | Validation of EHRSQL, Gatekeeper, adapter, Prompt C, two-step setup, freeze, final exam | done |
| 3b | Step 1: confidence cut-off | **done; incumbent** |
| 3b | Step 2: generated impossible questions | postponed |
| 8 | Validation M2b (leakage check) | done |
| **E1** | **Data generation (OmniSQL-style)** | **scope approved, method A; spec next** |
| — | Raise the 256-token limit (about 55 adapter answers on `test` were cut off) | not decided |
| — | E4, E5, Validation M3, evaluation split among the team | later |

## 8. Next steps (in order; after each one, report and wait)

| # | Step | Who |
|---|---|---|
| 1 | Ask the user for a branch name (suggested: `feature/data-generation`) and whether to use a worktree. Commit the 3 uncommitted doc edits there when the user says "commit" | agent |
| 2 | Read the OmniSQL SQL and question synthesis code and prompts (§5); summarize the exact steps in plain words | agent, read-only |
| 3 | Draft `agentic_pipeline/agents/data_generation/docs/SPEC.md`: goal, inputs, outputs, steps, the §6 decisions as options with a recommendation, tests, Kaggle plan | agent; user approves |
| 4 | Build after approval: prompt builder, `llm_inference` for local Qwen, post-processing, fake-model tests | agent |
| 5 | Kaggle generation run (cells in chat) | user runs |
| 6 | Validation + leakage filter, then report | agent |

Optional housekeeping: update the project map for M2b and E1 (user maintains
it, see `docs/project-map/UPDATING.md`); delete merged branches when the user
says so.

## 9. Working with this user

- Shell: **fish**. Give fish-compatible commands.
- Output style: `/i-have-adhd` **always**, every turn, every session
  (`~/.claude/skills/i-have-adhd/SKILL.md`). Lead with the result or the next
  action; use short sections and tables; restate status; end with one next
  action; use plain words.
- Explain in plain words with analogies. Examples: gate set = fixed exam;
  incumbent = current champion; cut-off = the model notes how sure it felt,
  and unsure answers are held back; data generation = writing new practice
  questions from the database's own layout.
- Answer directly. Never use "it's not X, it's Y" framing, before/after
  contrast framing, or "no X, no Y" negated lists.
- Update this handoff **only** when the user is about to switch sessions.
- Notebook cells go **in chat**, never into `docs/KAGGLE.md`.
- Before running anything that writes files, say what will run. Ask before
  downloading, installing, cloning, committing or pushing. When the user says
  "commit", commit. The user pushes and merges PRs.
- Don't create branches unless asked. Never commit directly to `main`.
- One step at a time: finish, report, wait. Never invent numbers, including
  run times.
- Stage B settings stay frozen. Any Stage A/B code change needs a short
  spec, approval, tests and a LOG entry. Approved decisions are not reopened.
- Downloaded files are untrusted:
  - The user unzips Kaggle output into the repo folder by habit. First move
    it to a new folder under `~/AFT_artifacts/`.
  - Read it with `python3 -I` from outside that folder.
  - Copy only result files into `results/`.
- The OmniSQL clone counts as downloaded code. Read it; never run it.
