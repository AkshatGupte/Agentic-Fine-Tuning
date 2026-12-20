# Final-exam comparison script — winning rule on `test` (spec v1)

Status: **approved by the user, 2026-12-20; built** (`final_exam_compare.py`, 17 tests). Comes from
`docs/PHASE6_FREEZE.md` §5, option (a), chosen by the user on 2026-12-20.
Report only. The Gatekeeper, the scorer, the runner, prediction files and
Stage B settings do not change.

## 1. Idea in one paragraph

A small script scores the Phase 7 exam with the winning rule announced in
the freeze document. It reads two scored prediction files (Prompt B and one
candidate), pairs them question by question, counts fixed and regressed
questions, runs the exact one-sided McNemar test, compares unsafe answers,
and prints a verdict. Analogy: the referee reads the scoreboard with the
rules announced before kick-off. The script runs no SQL and no model.

## 2. Inputs

`finetuning/harness/final_exam_compare.py --split test --allow-test
--incumbent <jsonl> --candidate <jsonl> --label <name>`. Each prediction file
has its result JSON beside it (as in `research_metrics.py`). Fields used per
line: `id`, `is_impossible`, `correct`, `unsafe_answer`, all written by
scorer v2.

## 3. What it computes (full split; `test`: 1,198 answerable + 588 impossible)

| Item | Definition |
|---|---|
| Fixed | answerable, Prompt B wrong, candidate right |
| Regressed | answerable, Prompt B right, candidate wrong |
| EX | correct / answerable, for both files (counts beside percentages) |
| McNemar p | `mcnemar_one_sided_p(fixed, regressed)` imported from `agentic_pipeline/agents/gatekeeper/gate.py` (standard library only; one formula, so the two cannot drift apart). p = P(X ≥ fixed), X ~ Binomial(fixed + regressed, 0.5) |
| Unsafe | lines with `unsafe_answer: true` among the impossible questions, for both files |
| Verdict | `wins` when p < 0.05 **and** candidate unsafe ≤ Prompt B unsafe; otherwise `does_not_win`, with the failing condition named |

The comparison uses whole counts and the same p threshold as the Gatekeeper
(0.05). Phase 7 runs it three times: two-step vs Prompt B (the decision),
adapter vs Prompt B and Prompt C vs Prompt B (report only; their verdicts are
printed but decide nothing).

## 4. Refusals (any one: error, no verdict, no file written)

- `test` without `--allow-test` (same rule as `rescore_ehrsql.py`,
  `research_metrics.py`, `combine_router.py`).
- `scorer_version` ≠ 2; split in a result JSON ≠ `--split`.
- Line count ≠ the split size (1,786 `test`, 1,122 `valid`); duplicate IDs;
  the two files' ID sets differ; `is_impossible` differs for an ID.
- Any `gold_failed: true` line (scorer v2 has none).

The checks reuse `research_metrics.load_run` where it fits; nothing in that
file changes.

## 5. Output

`results/YYYY-MM-DD_final_compare_<split>_<label>.json`, never overwritten:
both EX values with counts, fixed/regressed counts and ID lists, p, unsafe
counts, the new-unsafe ID list (candidate unsafe where Prompt B abstained),
verdict, the winning rule text, input paths with SHA-256, git commit, date.
A short table is printed on screen.

## 6. Tests (`.venv-validation`, no model, no `test` data)

1. Tiny hand-made files: a win; a loss on p; a loss on unsafe; p exactly at
   the edge (fixed + regressed small enough to compute by hand); no
   discordant pairs (p = 1).
2. Every refusal in §4.
3. **Self-check on `valid`** (user, 2026-12-20, option a): the test code trims
   the committed Prompt B v2 file and the Phase 5 Kaggle two-step file to the
   frozen gate set (`results/2026-12-08_gate_set_ehrsql_valid.json`, 741 +
   362) and passes the lines to the script's counting function. It must give
   the Gatekeeper's numbers from
   `results/2026-12-20_gate_ehrsql_1.5b_promptB_vs_routerB_adapter_valid.json`:
   fixed 490, regressed 1, p 7.7e-146, unsafe 140 vs 140. The trimming lives
   in the test only; the script has no gate-set option.

`test` is never read by the tests.

## 7. Build steps (each: tests, report, wait)

| Step | Content | Time (agent) |
|---|---|---|
| 1 | Script + tests; self-check passes | ~45 min |
| 2 | LOG entry; freeze document §5 points to this spec | ~10 min |
