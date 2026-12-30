# Project Handoff (2026-12-30): E1 is built; next is the 40-prompt run with Qwen3.5-9B

Read this first in a new session. It covers the project state and the plan.
E1 details: `agentic_pipeline/agents/data_generation/docs/SPEC.md` and its `README.md`.
Validation Agent: `handoff/VALIDATION_HANDOFF.md`. Gatekeeper rules:
`agentic_pipeline/agents/gatekeeper/docs/SPEC.md`. Full history: `docs/LOG.md`.
The previous version of this file is in Git history (`f2db2c1`).

**Where we left off:**
1. **All E1 code is written, tested and pushed** on `feature/data-generation`
   (`f9465a8`, 10 commits ahead of `main`, no PR yet).
2. **Qwen2.5-Coder-7B gave 8 final pairs from 40 prompts**, at about 302 s of
   model time per pair. The guide asks for 12 before the pilot.
3. **Qwen3.5-9B was added as an option** (`--model qwen3.5-9b`) to see if it
   does better. Its 5-prompt test loaded and ran.
4. **Waiting for:** the 40-prompt run with Qwen3.5-9B, `RUN = "yield40_qwen35"`,
   which the user runs on Kaggle. No result had been seen when this was written.

## 0. First actions in the new session

1. Read, in order: `CLAUDE.md`, this file, the E1 entries in `docs/LOG.md`
   (2026-12-25 onward), and the E1 `SPEC.md`.
2. Check state (fish):
   ```fish
   cd ~/Projects/Agentic-Fine-Tuning
   git status -sb          # feature/data-generation; handoff/HANDOFF.md modified if not committed yet
   git log --oneline -3    # f9465a8, or a handoff commit on top of it
   ls -d yield40_qwen35*   # present if the user has already extracted the run
   ```
3. Run the four test suites in parallel, in one call. Counts at `f9465a8`:

   | Suite | Command | Result |
   |---|---|---|
   | E1 | `.venv-validation/bin/python -m pytest agentic_pipeline/agents/data_generation -q` | 109 passed |
   | Validation | `.venv-validation/bin/python -m pytest agentic_pipeline/agents/validation -q` | 164 passed |
   | Fine-tuning | `.venv-validation/bin/python -m pytest finetuning -q` | 199 passed, 1 skipped |
   | Gatekeeper | `.venv-gatekeeper/bin/python -m pytest agentic_pipeline/agents/gatekeeper -q` | 55 passed |
4. Report any mismatch, then go to §7.

## 1. Project in one paragraph

This final-year project implements the team's survey *An Agentic Framework
for Automated, Per-Organization Fine-Tuning of Small Language Models for
Text-to-SQL*. The survey's loop: data generation (E1) → validation (E2) →
fine-tuning → gatekeeper (E3) → deployed model → analyst feedback (E4). E5 is
API orchestration, with training and serving done locally.

**Built:** Stage A (Spider), Stage B (EHRSQL: baselines, scorer v2, QLoRA
adapter, Prompt C retrieval, two-step router, final exam), Phase 3b step 1
(confidence cut-off), Validation Agent (M1, M2b), Gatekeeper (gate only),
research metrics, project map, and the E1 code. **E1 has produced only small
test runs; no generated data has been used for training.**
**Later:** E4, E5, Validation M3.

Never describe the framework as implemented or evaluated beyond what is built.

**Objective (user):** pick the most practical setup for real-world use, judged
on accuracy, stability, adaptability and cost together. The main agents are
built now; evaluation work is split among the three team members later.

## 2. Repository state (2026-12-30)

| Branch / folder | Commit | Content |
|---|---|---|
| `feature/data-generation` (main folder) | `f9465a8` | all E1 work, pushed |
| `main` | `fcf9d18` | everything through PR #13 |
| `docs/project-map` (worktree `~/Projects/aft-map-friend`) | `dee5320` | the user maintains the map; M2b and E1 not checked as added |
| `feature/validation-m2` (worktree `~/Projects/aft-validation-m2`), `phase3b/confidence`, `docs/phase3b-wrapup` | — | merged; delete only when the user says so |
| `~/Projects/OmniSQL` | `a66d732` | reference clone outside the repo; read it, never run it |

- **Environments:** `.venv-validation/` (Python 3.11) and `.venv-gatekeeper/`.
  There is no local torch; model code is tested with fakes and runs on Kaggle.
- **Local data (git-ignored):** `data/raw/ehrsql/dataset/ehrsql/mimic_iii/`,
  `data/raw/spider/`. Generated data goes in `data/generated/`, also ignored.
- **Kaggle downloads:** `~/AFT_artifacts/`. E1 folders: `e1_smoke`, `e1_smoke2`,
  `e1_smoke3`, `e1_yield40`, `e1_yield40b`, `e1_smoke_qwen35`.
- **Run inspection script:** `~/AFT_artifacts/e1_inspect_run.py` prints counts,
  drop reasons, round-trip outcomes and SQL with values masked:
  ```fish
  env PYTHONPATH=. .venv-validation/bin/python ~/AFT_artifacts/e1_inspect_run.py <run folder>
  ```

## 3. Decisions in force

| Topic | Decision | Where |
|---|---|---|
| Stage B frozen settings | Prompt B; Qwen2.5-Coder-1.5B-Instruct; greedy, 256 new tokens; seed 42; 10 s SQL timeout; 4-bit | `docs/STAGE_B_PROTOCOL.md` |
| QLoRA adapter | 8,459 records (8,959 minus the 500-record train slice); r 16, alpha 32, lr 2e-4, 2 epochs | `docs/STAGE_B3_SPEC.md` |
| Gate | R1 ≥ +1 pp; R2 one-sided McNemar p < 0.05; R3 regressed ≤ 5%; R4 protected set; R5 unsafe ≤ incumbent | Gatekeeper SPEC |
| **Incumbent** | Adapter + confidence cut-off (max token entropy > 1.0838229656219482 → `ABSTAIN`): gate set 535/741, unsafe 125 | `docs/PHASE3B_REPORT.md` |
| **`test` split** | **Closed for every purpose.** `run_leakage.py` loads `test`, so E1 calls `leakage.prepare`/`compare` directly | LOG 2026-12-25 |
| Phase 3b step 2 | Postponed (generated impossible questions) | LOG 2026-12-24 |
| E1 scope and method | E1 only; OmniSQL-style SQL then question synthesis; own code; local Qwen on Kaggle; no impossible questions | `CLAUDE.md`, E1 SPEC |
| E1 default model | Qwen2.5-Coder-7B-Instruct, 4-bit, until the user decides from the comparison | E1 SPEC §8 |
| E1 pilot | 200 prompts, 100 check records, the user reads 50 pairs. Pass: ≥ 45/50 match and ≤ 5/100 random swaps pass | E1 SPEC §8 |
| Next model after 7B | Qwen3.5-9B. Qwen4's only official open model (35B-A3B) is too big for the T4s and the product limit of under 10B | LOG 2026-12-29 |

**Guide for the 40-prompt test** (set before the runs):

| Final pairs | Next step |
|---|---|
| ≥ 12, under 3 min each | pilot |
| ≥ 12, slower | faster engine, such as vLLM |
| < 12 | stronger model (this is why Qwen3.5-9B is being tested) |

## 4. How E1 works

| Step | What happens | File |
|---|---|---|
| 1 | Build an SQL-writing prompt | `prompts.py` |
| 2 | Qwen writes one query | `llm.py` |
| 3 | Keep SQL that runs, returns something useful and has a pattern not yet generated | `sql_filter.py` |
| 4 | Qwen writes 5 questions; keep the most typical | `questions.py` |
| 5 | Round-trip check: question → SQL three times; pass if one attempt gives the same result | `round_trip.py` |
| 6–7 | Validation Agent (`accepted` only), leakage and duplicate filter, `review.csv` | `run_filter.py` (local) |

`run_generation.py` runs steps 1–5 on Kaggle and can resume a stopped run.

EHRSQL points learned on the way:
- `'%y'` means a 4-digit year. Prompts show `%Y`/`%J`; stored SQL keeps `%y`/`%j`.
- Data years are 2100–2105.
- Every train query returns exactly one column.
- "Top N" uses `dense_rank`, so ties are kept.

## 5. Results so far

| Run | Model | Commit | Prompts → SQL filter → final | Round-trip check on real pairs (correct / random / similar passed) |
|---|---|---|---|---|
| smoke | 7B | `8c27881` | 5 → 3 → 1 | 1/5, 0/5, 0/5 |
| smoke2 | 7B | `cd9814c` | 5 → 2 → 2 | 5/20, 0/20, 1/20 |
| smoke3 | 7B | `b08a6b1` | 5 → 1 → 0 | 16/20, 1/20, 6/20 |
| yield40 | 7B | `148291b` | 40 → 11 → 3 | not run |
| **yield40b** | 7B | `0144abf` | 40 → 13 → **8** | not run |
| **smoke_qwen35** | 9B | `f9465a8` | 5 → 0 → 0 | not run |

**yield40b (the run to compare with):** 27 dropped by the SQL filter (10
`blank_result`, 8 `no_such_column`, 5 `other`, 2 `result_is_one`, 1
`no_such_table`, 1 `no_sql_block`), then 5 by the round trip. All 8 final pairs
have new patterns. Model time 1,045.4 s SQL + 467.8 s questions + 901.0 s round
trip = 2,414.2 s, or 302 s per pair (about 84 h per 1,000 pairs).

**smoke_qwen35 (not in `docs/LOG.md` yet; log it with the 40-prompt result):**
- It loads on two T4s, thinking is off, and 5 of 5 replies held readable SQL.
- All 5 queries were dropped: 3 `no_such_column` (real columns used where the
  nested query doesn't provide them), 1 `blank_result`, 1 `other` (an inner
  query returned two columns).
- On the same 5 prompts, 7B passed 1 query and also ended with 0 final pairs.
- SQL time 157.7 s, about 32 s per query (7B: about 33 s on the same five).
- First-GPU peak 7,262.1 MB allocated / 7,538.0 MB reserved, for the SQL step only.
- **Untested with 9B:** the question and round-trip steps, which need more memory.
  `llm.py` halves the batch if memory runs out.
- Model revision `c202236235762e1c871ad0ccb60c8ee5ba337b9a`.

**Possible speed gain, not tested:** the shared loader (`load_model_and_tokenizer`,
a frozen Stage B file) leaves `bnb_4bit_compute_dtype` at float32 while the model
is float16. bitsandbytes warns this is slow. It was left alone to keep the model
comparison fair.

## 6. Kaggle notebook

The user has the notebook. Accelerator **T4 ×2** (one T4 ran out of memory),
internet on.

| Cell | Content |
|---|---|
| 1 | `RUN`, `COMMIT` |
| 2 | Clone the repo with the `GITHUB_TOKEN` secret at that commit |
| 3 | Install `bitsandbytes pyyaml pytest sentence-transformers sqlglot==27.27.0`; run the E1 tests without `test_run_filter.py` |
| 4 | Find the data by checksum |
| 5 | Run `run_generation` with both GPUs visible and `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` |
| 6 | Zip to `/kaggle/working/e1_{RUN}.zip` |

Cell 5 picks its options from the run name:

| `RUN` | Options added |
|---|---|
| starts with `smoke` | `--prompts 5 --check-records 0` |
| starts with `yield` | `--prompts 40 --check-records 0` |
| ends with `qwen35` | `--model qwen3.5-9b` |

Current run: `RUN = "yield40_qwen35"`,
`COMMIT = "f9465a817a1c7ee441fc501dae7f9d9ce6d9d121"`.

## 7. Next steps (in order; after each one, report and wait)

| # | Step | Who |
|---|---|---|
| 1 | Run the 40 prompts with Qwen3.5-9B and extract the zip | user |
| 2 | Move the folder to a new `~/AFT_artifacts/e1_yield40_qwen35/`, inspect it with the script in §2, compare with yield40b | agent |
| 3 | Recommend a model using the guide in §3; the user decides. If both stay under 12, bring options | agent, then user |
| 4 | Log both Qwen3.5-9B runs and the decision in `docs/LOG.md`; update the E1 SPEC and README | agent |
| 5 | If speed is the problem, test the float32 setting or a faster engine | agent; user approves |
| 6 | Pilot: 200 prompts, 100 check records. Then `run_filter.py` locally, and the user reads 50 pairs in `review.csv` | user runs, agent reports |
| 7 | If the pilot passes: choose the full amount, full run, PR to `main` | user decides |
| 8 | Separate spec: retrain with the generated pairs, set the cut-off on the train slice, gate against the incumbent | agent drafts; user approves |

Not decided: raising the 256-token limit (about 55 adapter answers on `test`
were cut off).

## 8. Privacy and safety rules

- **An AI chat counts as an external API.** MIMIC-III rows and values never go
  there. Print only counts, table and column names, and masked SQL. Never print
  questions, SQL literals or values from `generated.jsonl`, `replies_*.jsonl`,
  `check_records.json`, `review.csv` or similar files. (Four `train` questions
  with SQL were printed by mistake on 2026-12-26; it is in the LOG.)
- **Kaggle output is untrusted.** The user extracts it into the repo folder.
  First move it to a new folder under `~/AFT_artifacts/`. Read it with
  `python3 -I` or the script in §2. Copy only result files into `results/`.
- The OmniSQL clone is downloaded code. Read it; never run it.
- Never commit secrets, model weights or generated data.

## 9. Working with this user

- Shell: **fish**. Give fish-compatible commands.
- Output style: `/i-have-adhd` **always**, every turn, every session. The Skill
  tool refuses to start it, so the user can type `/i-have-adhd`; until then
  follow the style rules here and in memory. Lead with the result or next
  action; use short sections and tables; restate status; end with one next
  action; use plain words and analogies.
- Answer directly. Never use "it's not X, it's Y" framing, before/after contrast
  framing, or "no X, no Y" negated lists.
- One step at a time: finish, report, wait. The user replies "go" to approve the
  proposed step. Never invent numbers, including run times.
- Commit only when the user says "commit". The user pushes and merges PRs. Never
  commit to `main`, and don't create branches unless asked.
- Ask before downloading, installing, cloning or pushing.
- Update this handoff **only** when the user is about to switch sessions.
- Notebook cells go **in chat**, never into `docs/KAGGLE.md`.
- Stage A/B code and settings stay frozen. A change needs a short spec, approval,
  tests and a LOG entry. Approved decisions are not reopened.
