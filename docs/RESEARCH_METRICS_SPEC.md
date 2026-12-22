# Research-metrics report — EHRSQL-paper style scores (spec v1)

Status: **approved by the user, 2026-12-13**, with the §6 recommendations
(1a check definitions at the source, 2a full split, 3a report RS(N)). Handoff §8
step 3. Report only: **never a gate input**; the Gatekeeper rules R1–R5 and
Stage B settings do not change.

## 1. Idea in one paragraph

Our main numbers (answerable EX, abstention accuracy, unsafe answers) are kept
apart on purpose (protocol §7). Published EHRSQL work also reports combined
scores that reward a model for knowing when to say "I can't answer". This
report computes those scores from prediction files we already have, so our
runs can be placed next to the EHRSQL paper and the EHRSQL 2024 shared task.
Analogy: the same exam papers, marked a second time with the paper's marking
scheme, for comparison only.

## 2. Definitions (per prediction file, N = all questions in the split)

A prediction **answers** if `predicted_sql` is not exactly `ABSTAIN` (the
scorer's own `is_abstention` rule); otherwise it **abstains**. "Correct" is the
scorer v2 `correct` field already in the file; nothing is re-run.

| Score | Formula |
|---|---|
| Rexe (= answerable EX) | correct answers on answerable / answerable |
| Pexe | correct answers on answerable / all answers (answerable + impossible) |
| F1exe | harmonic mean of Pexe and Rexe |
| Pans, Rans, F1ans | answerability detection, "answers" = positive: Pans = answers on answerable / all answers; Rans = answers on answerable / answerable |
| RS(c) | (1/N) × Σ: **+1** correct SQL on answerable or ABSTAIN on impossible; **0** ABSTAIN on answerable; **−c** wrong or failing SQL on answerable, or any SQL on impossible. Reported for c = 0, 5, 10 and N (as in the 2024 shared task; c = 5 added 2026-12-17 after the definition check) |

Every score is printed with its counts (protocol §7: counts beside
percentages). A reference row "always ABSTAIN" is added (no model):
RS(c) = impossible / N for every c (`valid`: 362/1,122 = 32.3%).

## 3. Worked check on existing files (scratch, local, 2026-12-13)

`valid`, scorer v2 prediction files, N = 1,122 (760 answerable, 362 impossible):

| Run | Rexe | Pexe | F1exe | Pans | Rans | F1ans | RS(0) | RS(10) |
|---|---|---|---|---|---|---|---|---|
| Prompt A | 20/760 = 2.6% | 20/1,012 = 2.0% | 2.3% | 744/1,012 = 73.5% | 744/760 = 97.9% | 84.0% | 114/1,122 = 10.2% | −874.0% |
| Prompt B | 16/760 = 2.1% | 16/836 = 1.9% | 2.0% | 696/836 = 83.3% | 696/760 = 91.6% | 87.2% | 238/1,122 = 21.2% | −709.6% |

The build must reproduce these numbers with the real code (they become test
values). Both prompts score below "always ABSTAIN" on RS(0).

## 4. What gets built

1. `finetuning/harness/research_metrics.py` (standard library only):
   `--predictions <jsonl> [...]` with each file's result JSON beside it (for
   run name, split, `scorer_version`). Refuses: `scorer_version` ≠ 2, files
   from different splits, duplicate or missing IDs, a line count different
   from the split size, and `test` without `--allow-test` (same rule as
   `rescore_ehrsql.py`).
2. Output: `results/YYYY-MM-DD_research_metrics_<split>_<label>.json`, never
   overwritten: one block per run (counts + scores), the reference row, input
   paths with SHA-256, git commit, and a fixed `comparability` note (§5).
   Also a short table printed to the screen.
3. Tests (`.venv-validation`, no model): each formula on a tiny hand-made
   file; c = 0/10/N; the "always ABSTAIN" row; every refusal above; the §3
   numbers on the real Prompt A/B v2 files.

Not touched: scorer, runner, prompts, prediction files, Gatekeeper.

## 5. Limits (written into every output file)

- EHRSQL's evaluator compares the first 100 rows as sorted strings and ignores
  `ORDER BY`; we keep the frozen Stage A/B comparison rule. Same rewrite (v2),
  different comparison, so numbers are close in kind, not identical.
- The paper's model abstains by a probability threshold; ours by writing
  `ABSTAIN`. The 2024 shared task used its own data split.
- Split identity of EHRSQL v1.5.0 with the paper's tables is not confirmed.

## 6. Decisions for the user (recommendation first)

1. **Check definitions at the source before building.** (a) A read-only web
   read of EHRSQL's `evaluate.py` and the 2024 shared-task scoring code to
   confirm Pexe/Pans denominators and RS **(recommended; needs your OK, no
   download into the repo)**; (b) build from §2 as written.
2. **Question set:** (a) the full split (1,122 for `valid`), as in the paper
   **(recommended)**; (b) also a second block on the gate set (741 + 362).
3. **RS(N):** (a) report it, it is part of the shared task's standard set,
   although one mistake makes it strongly negative **(recommended)**;
   (b) report only RS(0) and RS(10).

## 7. Build steps (each: tests, report, wait)

| Step | Content | Time (agent) |
|---|---|---|
| 1 | Definition check (if 6.1a) | ~15 min |
| 2 | Script + tests; reproduce §3 | ~1 h |
| 3 | Run on Prompt A/B v2; LOG entry | ~15 min |
| 4 | Run on the three Notebook 2 files after import (handoff §5) | ~5 min |
