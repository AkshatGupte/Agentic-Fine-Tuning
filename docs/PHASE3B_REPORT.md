# Phase 3b step 1 — Confidence cut-off: report

Date: 2026-12-24. Branch `phase3b/confidence` (merged in PR #9); runs at commit `8beee2a`.
Spec: `docs/PHASE3B_CONFIDENCE_SPEC.md`. Every number below comes from `docs/LOG.md`
(entries 2026-12-22 to 2026-12-24) and the result files it names. Scope: EHRSQL v1.5.0,
MIMIC-III subset, `Qwen/Qwen2.5-Coder-1.5B-Instruct` + the Stage B3 QLoRA adapter. Development on
`valid`; one report-only `test` run afterwards (§3b, rules in `docs/PHASE6_FREEZE.md` §9). This is a benchmark study; the system is not for clinical use.

## 1. Summary

- **New incumbent: the adapter + a confidence cut-off.** The adapter writes SQL as before; when it
  was badly unsure at some token, the answer becomes `ABSTAIN`. On the frozen gate set it is
  correct on **535/741** answerable questions (two-step setup: 505) with **125** unsafe answers
  (two-step: 140). Gatekeeper: ready_for_human_review; accepted by the user on 2026-12-24.
- **No retraining was needed.** The adapter's own token probabilities separate impossible from
  answerable questions well (AUROC 0.902 on `valid`).
- **The result holds on `test`** (report only): 862/1,198 (72.0%) with 201 unsafe answers, against
  802/1,198 and 356 for the two-step setup; it would win under the Phase 7 rule (p = 4.6e-11).
- **Refusal is improved, not solved.** 125 of 362 impossible `valid` questions still get SQL.
  Step 2 (training with generated impossible questions) is postponed (GPU time); its draft spec is
  `docs/PHASE3B_GENERATED_IMPOSSIBLE_SPEC.md`.

## 2. Method

1. **Statistic.** EHRSQL's own code abstains on the largest per-token entropy of the generated
   answer (read-only check of `github.com/glee4810/EHRSQL`). Entropy is computed over the full
   vocabulary, in nats, up to and including the first end token.
2. **Cut-off, fixed before `valid`.** The adapter answered the 500 held-out `train` questions (all
   answerable; never used for training or retrieval). The cut-off is the value above which 5% of
   them fall: **max token entropy > 1.0838 → `ABSTAIN`**. (EHRSQL tuned its value on `valid`; we
   did not.)
3. **Evaluation.** The adapter answered `valid` once with confidence saved; the fixed cut-off was
   applied offline (no model or SQL re-run). Saving confidence did not change any SQL: all 1,122
   answers are identical to the 2026-12-13 adapter run.

## 3. Results (`valid`, scorer v2)

| Setup | Answerable EX | Correct `ABSTAIN` / 362 | Unsafe | RS(0) | RS(5) | Gate vs two-step |
|---|---|---|---|---|---|---|
| Two-step (previous incumbent) | 506/760 (66.6%) | 222 | 140 | 64.9 | −82.2 | — |
| **Adapter + cut-off (new incumbent)** | **540/760 (71.1%)** | 237 | **125** | 69.3 | −64.4 | ready_for_human_review, accepted |
| Two-step + cut-off | 502/760 (66.1%) | 296 | 66 | 71.1 | −29.6 | reject (no EX gain) |
| Adapter alone (reference) | 545/760 (71.7%) | 0 | 362 | 48.6 | — | — |

Gate details (adapter + cut-off vs two-step, gate set 741 + 362): fixed 34, regressed 4 (all four
correct answers held back by the cut-off), exact one-sided McNemar p = 3.0e-7, unsafe 140 → 125.
RS(0) counts each correct answer or correct refusal; RS(5) subtracts 5 for each wrong answer.
Always answering `ABSTAIN` scores 32.3.

**How well confidence separates the two kinds of question** (max token entropy, median):
answerable 0.47, impossible 1.32. At the fixed cut-off, 45/760 answerable (5.9%; 5 of them correct)
and 237/362 impossible (65.5%) are refused.

## 3b. Final `test` run (report only)

Rules fixed beforehand (`docs/PHASE6_FREEZE.md` §9): same cut-off, nothing changes whatever the
result, `test` closed afterwards. All 1,786 SQL answers were identical to the Phase 7 adapter run.

| Setup (`test`, 1,198 answerable + 588 impossible) | Answerable EX | Correct `ABSTAIN` / 588 | Unsafe | RS(0) | RS(5) |
|---|---|---|---|---|---|
| Two-step (Phase 7 winner) | 802 (66.9%) | 232 | 356 | 57.9 | −118.8 |
| **Adapter + cut-off** | **862 (72.0%)** | **387** | **201** | **69.9** | −57.7 |

Phase 7 rule (better EX by one-sided McNemar and no more unsafe answers): **would win**; fixed 75,
regressed 15, p = 4.6e-11. `valid` → `test`: EX 71.1% → 72.0%, impossible refused 65.5% → 65.8%,
answerable refused 5.9% → 6.8%.

## 4. What this means

- The cut-off makes the fine-tuned adapter usable as one model: it is more accurate than the
  two-step setup and gives fewer unsafe answers, with one model pass per question instead of two.
- Two-step + cut-off is the safest setup measured (66 unsafe), but the gate needs an accuracy gain,
  which a cut-off cannot give on top of the same writer.
- With a penalty for wrong answers (RS(5)), every setup still scores below always refusing: a
  wrong or unsafe answer still costs more than the system earns.

## 5. Limits

- The decision was taken on `valid`, which was used during development; the cut-off was set on the
  held-out slice. `test` was used once afterwards, report only, and is now closed.
- The cut-off file was written and checksummed before the `valid` results arrived, but committed
  only afterwards.
- All Kaggle runs used T4 ×2 by mistake (including the `test` run, against freeze §9; the SQL is
  identical, so only timing is affected); latency (median 10.3 s per question with confidence
  saving) is not directly comparable with the frozen runs.
- The frozen 256-token output limit cuts off about 4% of the adapter's answers.

## 6. Files

- Code: `finetuning/harness/generate.py` (token confidence), `run_ehrsql_baseline.py`
  (`--save-confidence`, `--split train_slice`), `finetuning/harness/apply_confidence.py`.
- Results: `results/2026-12-24_phase3b_threshold_max_token_entropy_train_slice.json`,
  `results/2026-12-24_phase3b_ehrsql_mimic_iii_adapter_confidence_qwen2.5-coder-1.5b_valid.json`,
  `results/2026-12-24_gate_ehrsql_1.5b_routerB_adapter_vs_adapter_confidence_valid.json`,
  `results/2026-12-24_research_metrics_valid_routerB_adapter_vs_phase3b_confidence.json`,
  `results/2026-12-25_final_compare_test_routerB_adapter_vs_adapter_confidence.json`,
  `results/2026-12-25_research_metrics_test_routerB_adapter_vs_adapter_confidence.json`.
