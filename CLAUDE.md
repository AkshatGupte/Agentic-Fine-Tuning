# CLAUDE.md

Instructions for Claude Code in this repository. `AGENTS.md` holds the original
project rules (written for Stage A); they still apply unless this file says
otherwise. Do not overwrite or casually edit `AGENTS.md`.

## Project

Final-year project: an agentic framework that fine-tunes a small language model
(under 10B parameters) for Text-to-SQL, per organization. The design comes from
the team's survey, *An Agentic Framework for Automated, Per-Organization
Fine-Tuning of Small Language Models for Text-to-SQL: A Survey and Proposal*.
The survey's framework has **not** been implemented or evaluated; never describe
it as if it has.

Main metric: execution accuracy (EX).

## Stages (existing work: preserve it)

- **Stage A**: Spider pipeline test. Protocol: `docs/PROTOCOL.md`, tasks:
  `docs/TASKS.md`. Complete.
- **Stage B**: EHRSQL MIMIC-III domain fine-tuning. Protocol:
  `docs/STAGE_B_PROTOCOL.md`, tasks: `docs/STAGE_B_TASKS.md`. Phases 3–7 done:
  adapter, retrieval (Prompt C) and two-step setup compared; final exam on
  `test` won by the two-step setup (`docs/PHASE7_REPORT.md`). Phase 3b step 1
  done: adapter + confidence cut-off is the incumbent (`docs/PHASE3B_REPORT.md`).
- Run history and decisions: `docs/LOG.md`. Results: `results/`.

Do not change Stage A or Stage B code, configs, splits, results, or docs unless a
change is necessary and the user approves it. Frozen settings (prompts, metrics,
seeds, splits) stay frozen.

## Current work (2026-12-24)

- Phases 1–7 and Phase 3b step 1 are merged into `main` (PR #9). Check
  `git branch --show-current` and `git status` before assuming state.
- Phase 7 (final exam on `test`) done: the two-step setup won under the frozen
  rule (`docs/PHASE7_REPORT.md`). `test` has now been used; it is never used
  for gate decisions.
- **Incumbent (user, 2026-12-24): the adapter + confidence cut-off** (max token
  entropy > 1.0838 → `ABSTAIN`; `docs/PHASE3B_REPORT.md`). New candidates are
  gated against it (gate set 535/741, unsafe 125).
- Phase 3b step 2 (generated impossible questions) is postponed; its draft spec
  `docs/PHASE3B_GENERATED_IMPOSSIBLE_SPEC.md` is not approved.

## Validation Agent and Gatekeeper (built)

- Built on branch `feature/validation-agent` (merged in PR #2; M1 done
  2026-12-08); further validation work is Phase 8.
- This branch is allowed to build the Validation component (survey component E2).
  This overrides the "no agents" scope line in `AGENTS.md` **for validation only**.
  The feedback loop remains out of scope.
- **Data generation (E1) approved (user, 2026-12-25):** survey component E1 may
  be built in `agentic_pipeline/agents/data_generation/`. This overrides the
  "no agents" scope line and the "Reverse labeling or synthetic data
  generation" out-of-scope line in `AGENTS.md` **for E1 only**. Method:
  OmniSQL's SQL synthesis + question synthesis steps (database synthesis
  skipped; we use the existing MIMIC-III database), written as our own code,
  with a local Qwen model. MIMIC-III rows and values never go to an external API.
  OmniSQL is cloned at `~/Projects/OmniSQL` (outside this repo) as a reference.
- **Gatekeeper (approved 2026-12-09; built on `feature/gatekeeper-agent`,
  merged in PR #3):** survey component E3, in
  `agentic_pipeline/agents/gatekeeper/`, following its approved
  `docs/SPEC.md`. It reads existing prediction files and gate sets; it never
  trains, runs models, or changes Stage A/B files.
- **Never call validation work "Stage B".** Stage B means the EHRSQL fine-tuning
  experiments.
- **Start here:** `handoff/HANDOFF.md` holds the project state, decisions,
  and the next phase. `handoff/VALIDATION_HANDOFF.md` holds Validation Agent
  details (implemented behaviour, step 4 results, verified analyzer facts).
- **Folder layout:** `agentic_pipeline/README.md` is the map. Each agent lives
  entirely in `agentic_pipeline/agents/<component>/` (README, docs,
  requirements, yaml, code, tests). The Validation Agent is
  `agentic_pipeline/agents/validation/`. Shared code goes in `common/` at the
  repository root only when a second user (fine-tuning or an agent) needs it. Do not create
  folders for agents that are not being built.
- `agentic_pipeline/agents/validation/docs/` (v2, 2026-12-06) is approved.
  `DATA_CONTRACT.md` there is authoritative for input/output format, statuses,
  and error codes.
- **Approved approach (2026-12-06):** `vsabadosh/text2sql-dataset-analyzer` is
  the base, installed as a pinned dependency
  (`agentic_pipeline/agents/validation/requirements.txt`) in
  `.venv-validation/` (Python 3.11). Our code is a thin layer that registers
  extra analyzers with its `@register_analyzer` plugin registry and calls its
  `run_pipeline`. Do not fork or vendor the analyzer. From SQLDriller, use only
  its published corrected Spider labels for now.
- Consistency check: start with the analyzer's deterministic question-SQL rules.
- LLM-based checks: only where a method cited by the survey or the selected
  implementation uses one, and never with database rows or MIMIC-III data sent
  to an external API (decision to be confirmed when semantic checks start).

### Validation principles (from the survey)

- Execution success does not prove a query is correct; reference SQL can be wrong.
- Test/evaluation examples get the same validation as training examples, but are
  never used for training or agent-driven refinement, and are never auto-repaired.
- Validation reports; it does not silently modify reference SQL. Uncertain cases
  are `needs_review`.
- EHRSQL `is_impossible` items have no SQL by design; they are not parse failures.
- External LLM APIs receive only approved metadata. Do not send database rows
  (especially MIMIC-III data) to external services.

## Reuse before writing new code

Existing utilities to reuse, not replace:

- `common/sql/executor.py`: read-only SQLite execution (`mode=ro`, single
  SELECT/WITH statement, timeout, error categories).
- `common/sql/schema.py`: schema from `sqlite_master`.
- `finetuning/harness/scorer.py`, `finetuning/harness/check_gold.py`: Spider EX
  scoring and gold checks.
- `common/datasets/ehrsql.py`, `finetuning/harness/ehrsql_scorer.py`,
  `finetuning/harness/ehrsql_output.py`: EHRSQL loading, abstention scoring,
  output cleaning.
- `finetuning/configs/ehrsql.yaml`: known gold-query failures per split.

Layout (2026-12-08): `common/` shared code, `finetuning/` Stage A/B code,
`agentic_pipeline/` agents, `data/` data only, `results/` run results.

## Environment

- User shell is **fish** on CachyOS Linux. Give fish-compatible commands
  (`set -x VAR value`, `source .venv/bin/activate.fish`, no bash-only syntax).
- System Python is 3.14. Never install packages globally; use a project venv
  (`uv` is available). The dataset analyzer requires Python >=3.11 with pinned
  dependencies, so it needs its own venv rather than the training stack.
- Real training/evaluation runs on Kaggle (`docs/KAGGLE.md`). Raw data
  (`data/raw/`) is not present locally by default and is git-ignored.

## Working rules

- Ask before downloading data or models, cloning repositories, or installing
  packages.
- Inspect files before making claims about them; do not rely on READMEs alone.
- Explain proposed changes to existing files and get approval first.
- One step at a time: finish, report the result, then wait before the next major
  step.
- Keep it simple: no new frameworks, agents, or abstractions unless needed.
- Never invent results. Log manual decisions in `docs/LOG.md`.
- No secrets in the repo.
