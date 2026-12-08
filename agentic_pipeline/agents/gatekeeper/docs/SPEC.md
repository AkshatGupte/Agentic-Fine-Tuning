# Gatekeeper (E3) — Specification (v1, approved 2026-12-09)

Status: **approved by the user on 2026-12-09** (all §8 recommendations).

## 1. What it does

The Gatekeeper decides whether a newly trained model (the **candidate**) may
replace the current one (the **incumbent**). It compares the two models'
answers on a fixed list of questions (the **gate set**) and outputs
**reject** or **ready for human review**. It never promotes a model by
itself; a person makes the final "promote" call.

Exam analogy: the gate set is a fixed exam that is never used for training.
Both models sit it. A **regression** is a question the incumbent got right and
the candidate gets wrong. The **regression budget** is how many such
questions may break.

Survey basis (Section VI-B item 5): "Promotion requires improved validated EX
and regressions within a specified budget. Failed candidates leave the
incumbent deployed." It adapts PioneerAgent's gate (score threshold plus
regression constraint) without reusing its non-SQL thresholds.

## 2. Inputs

| Input | Format |
|---|---|
| Incumbent predictions | an existing `results/predictions/*.jsonl` file |
| Candidate predictions | same format, same dataset and split |
| Gate set | `results/*_gate_set_*.json` (`answerable` and `impossible` ID lists) |
| Settings | `gatekeeper.yaml` (thresholds below) |

The Gatekeeper reads the `correct`, `gold_failed`, `is_impossible` and
`unsafe_answer` fields that the frozen Stage A/B scorers already wrote. It
**does not run SQL** and needs no database.

Matching lines to gate-set IDs:

- **EHRSQL:** `ehrsql_<split>_<id>` from each line's `id`.
- **Spider:** lines have no ID; line *i* is `spider_dev_eval_<i>` (same order
  as `data/splits/dev_eval.json`, 300 lines). The question text is checked
  against `dev_eval.json`.
- Both files must contain every gate-set ID exactly once, with the same
  question text. Otherwise: error, no decision.
- A missing `gold_failed` field (the Stage A adapter files lack it) counts as
  `false`.
- A gate-set question whose gold SQL failed in **either** file
  (`gold_failed: true`) is **excluded from both sides** and listed. This
  happens once in development: `spider_dev_eval_25` (7B Prompt B, timeout).

## 3. Rules (agreed 2026-12-08)

Counts use the gate set's **answerable** questions (N), after exclusions:
**fixed** = incumbent wrong, candidate right; **regressed** = incumbent right,
candidate wrong.

| # | Rule | Passes when |
|---|---|---|
| R1 | EX gain | candidate EX − incumbent EX ≥ **1.0 percentage point** |
| R2 | Gain beyond chance | exact one-sided McNemar test on fixed vs regressed, p < **0.05** |
| R3 | Regression budget | regressed ≤ **5%** of N |
| R4 | Protected set | **0** regressions on protected IDs (list starts empty) |
| R5 | Abstention (EHRSQL only) | candidate unsafe answers ≤ incumbent unsafe answers, on the gate set's impossible questions |

- All pass → `ready_for_human_review`. Any fails → `reject`, and the
  incumbent stays.
- **McNemar's exact test** asks: "if both models were equally good, how
  likely is a gap this large between fixed and regressed?" It needs only the
  Python standard library (a binomial sum).
- Comparisons use whole counts (e.g. `regressed × 100 ≤ 5 × N`), so rounding
  cannot flip a rule.

## 4. Output

`results/YYYY-MM-DD_gate_<run-name>.json`, never overwritten:
the decision; each rule's value, threshold and pass/fail; EX of both models
on the gate set (`correct/N`); fixed, regressed, new-unsafe and excluded ID
lists (the regression list is what the person reviews); the input file paths
with SHA-256 hashes; thresholds; git commit; date. It also reports **EX on the
official full split** (Stage B style, gold failures excluded), for
comparison only; that number never affects the decision.

`test` predictions are refused as gate input (final reporting only).

## 5. Layout and environment

```text
agentic_pipeline/agents/gatekeeper/
  README.md  docs/SPEC.md  requirements.txt  gatekeeper.yaml
  gate.py  run_gate.py  tests/
```

Dependencies: PyYAML and pytest only, in `.venv-gatekeeper/` (Python 3.11,
via `uv`). Branch: `feature/gatekeeper-agent`.

## 6. Build steps (each: tests, report, wait)

| Step | Content | Time |
|---|---|---|
| 1 | Branch, `CLAUDE.md` scope line, folder, README, yaml, venv | ~20 min |
| 2 | `gate.py`: load, match IDs, rules R1–R5, McNemar + tests on tiny fixture files | ~1.5 h |
| 3 | `run_gate.py`: command line, output JSON + tests | ~1 h |
| 4 | Real runs + LOG entry (below) | ~30 min |

Real runs in step 4 (no GPU needed):

1. Spider development gate set (`results/…_gate_set_spider_dev_eval.json`,
   generated from the 290 accepted IDs of `2026-12-08_spider_dev_eval_full_rule2`):
   1.5B Prompt B → 1.5B adapter, and 7B Prompt B → 7B adapter. Both are
   expected to be rejected (on all 300 questions they broke 38 and 25).
2. EHRSQL `valid` gate set: Prompt A → Prompt B. This is the first real test
   of the abstention rule (R5).

## 7. Not in this phase

- Rollback and retry (restoring training checkpoints): no deployed model
  exists yet. Planned after Stage B3.
- The survey's E3 evaluation ("deployed accuracy and detected regressions
  across rounds against an ungated baseline"): needs several training rounds.
- Filling the protected set (from analyst corrections, E4).

## 8. Decisions (approved 2026-12-09)

1. McNemar's test is **one-sided** (is the candidate better?), α = 0.05.
   With fixed = b and regressed = c: p = P(X ≥ b), X ~ Binomial(b + c, 0.5);
   p = 1 when b + c = 0.
2. Regressions are counted on **answerable** questions only. Impossible
   questions are covered by R5; the new-unsafe ID list still goes to the
   person reviewing.
3. Gold failures in either file are **excluded from both sides** and listed.
4. Environment: `.venv-gatekeeper` (Python 3.11, PyYAML, pytest) via `uv`.
5. `CLAUDE.md` scope line added for `feature/gatekeeper-agent`.
