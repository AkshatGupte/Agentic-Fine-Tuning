# Phase 6 — Freeze for the final `test` exam (v1, draft)

Status: **decisions approved by the user, 2026-12-20 (§8); not committed.**
The §5a script is specified in `docs/FINAL_EXAM_COMPARE_SPEC.md` (approved and built, 2026-12-20). Decisions behind it:
LOG 2026-12-20 "Phase 6 (freeze) decisions". Nothing in this document has been
run on `test`. Once approved and committed, every item below stays fixed for
Phase 7; a change needs a LOG entry written **before** any `test` answer is
looked at.

Analogy: the rules of the match, announced before kick-off. The four teams,
the referee's rule for the winner, and the order of play are written down
first; the match (Phase 7) is played once.

## 1. Setups that answer `test` (all four, once each)

| # | Setup | How it is produced | Run name |
|---|---|---|---|
| 1 | Prompt B (incumbent) | Kaggle: `run_ehrsql_baseline.py --prompt B --split test --load-in-4bit` | `stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_test` |
| 2 | Adapter | Kaggle: same + `--adapter <dir>` | `stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_test` |
| 3 | Prompt C (k 5) | Kaggle: `--prompt C --split test --load-in-4bit` (k defaults to 5) | `phase4_ehrsql_mimic_iii_promptC_k5_qwen2.5-coder-1.5b_test` |
| 4 | Two-step (Prompt B decides, adapter writes) | Local: `combine_router.py --allow-test`, router = run 1, writer = run 2 | `phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_test_offline` |

- Setup 4 is built offline because generation is greedy and the offline
  combination matched the real two-step run on all 1,122 `valid` questions
  (0 differences, LOG 2026-12-20). Its latency per question is router
  (run 1) + writer (run 2) for routed questions, router only for `ABSTAIN`.
- Prompt A is not run (rejected in Stage B2; its `valid` numbers stay as
  reference).

## 2. Frozen inputs and checksums (SHA-256)

**Code.** Kaggle clones `phase4/context-model` at the commit that adds this
document. Model-facing code is identical to `da12101` (the commit of the
Phase 5 Kaggle check). The notebook prints `git rev-parse HEAD` and stops if
`git diff --quiet da12101 HEAD -- finetuning common` reports a difference
(exception: a report-only script added under §5, which Kaggle does not run).

**Prompts.** Fingerprints of Prompt A/B output for a fixed input, held in
`finetuning/harness/test_run_ehrsql_context.py` (from commit `deda628`):

| Prompt | SHA-256 |
|---|---|
| A | `5daf8ea6ff7ef57744a0339078e387b47706d94c1259f4de10f922f8d6bff61b` |
| B | `a1b0b8da3b0d3f8d43e16dc60ced9d110a61dc2fe23adb4031f8be6901eb608f` |
| C | Prompt B text + `### Examples` section (tested in the same file) |

**Adapter** (Kaggle private dataset `stage-b3-ehrsql-adapter`; local copy
`~/AFT_artifacts/stageb3_train_output/adapter_release/ehrsql_mimic_iii_prompt_b_adapter/`):

| File | SHA-256 |
|---|---|
| `adapter_model.safetensors` | `dfe7815f728455686d411daea2d87a324bfdd0626638c54fc3f3631f2c4a5283` |
| `adapter_config.json` | `1c9b44781373bb54fec69f58cb0b5def0fb120762d3e57bbe977f41e66069169` |
| `adapter_info.json` | `41b90331c33e2c95d5d5d2976f5fb9e210c699c05c1739dd0154a732176d1da4` |

**Retrieval store inputs** (Prompt C; store 8,459 records, BM25 k1 1.2, b 0.75):

| File | SHA-256 |
|---|---|
| `results/2026-11-10_stageb3_ehrsql_mimic_iii_sft_prep.json` | `c2095a2c917e1ef268d4c57201249b4e3fc05b21b7042bec6c764fdf7c33a996` |
| `results/2026-12-09_stageb3_ehrsql_train_slice.json` | `cf5bb647b6f51e93bd1751fb0cbdab9665b92d028e1d49e69ac35e1bd0b0a32e` |
| `mimic_iii/train.json` | `a63f7c17bc7a1504a7f9fdb481110554e175a35a7c7548e0a0b8991581475877` |

**Data** (EHRSQL v1.5.0, MIMIC-III; Kaggle dataset `ehrsql-mimic-iii-stage-b`):

| File | SHA-256 | Content |
|---|---|---|
| `mimic_iii.sqlite` | `a5d6041a3f6e9d09de7236d763d459b3480de3a10ef058812ab709a9743b908a` | database |
| `test.json` | `fdf73447c55a18c0ea201d8a19cdf645539715add49046d41fa394d3acfe51f3` | 1,786 questions: 1,198 answerable, 588 impossible |
| `valid.json` | `b9e958a79a6739f2d13b3131ac3d5eafe19f9f66da94854f6b68b030c4088a4b` | not used in Phase 7 |

The Kaggle notebook computes these checksums and stops on any mismatch.

## 3. Settings (from `docs/STAGE_B_PROTOCOL.md`, unchanged)

Model `Qwen/Qwen2.5-Coder-1.5B-Instruct`; seed 42; greedy; 256 new tokens;
`--load-in-4bit` (frozen FP4 loader); batch 1; 10 s SQL timeout; read-only
SQLite. Scorer v2 (EHRSQL rewrite on gold and predicted SQL). `test` gold
failures under v2: none (`finetuning/configs/ehrsql.yaml`), so EX is out of
1,198 answerable questions.

## 4. Winning rule (LOG 2026-12-20, word for word)

> The two-step setup wins if it beats Prompt B on answerable EX with a
> significant one-sided McNemar test (p < 0.05) **and** has no more unsafe
> answers than Prompt B; research metrics (RS, F1ans, …) are reported only.

Honesty notes written into the Phase 7 report:
- Unsafe answers of the two-step setup equal Prompt B's by construction
  (same router). The unsafe part of the rule therefore checks that the
  router reproduces Prompt B; it cannot show an improvement.
- The two-step design was chosen after looking at `valid` results; `test` is
  the first independent check.
- The adapter alone is reported next to it (more accurate SQL on `valid`,
  never abstains). The rule compares against Prompt B only.

## 5. Open point: how McNemar and the unsafe comparison are computed on `test`

The Gatekeeper refuses `test` by design (its SPEC §4). Two options:

| Option | What | Trade-off |
|---|---|---|
| **(a) Report-only script (chosen)** | New `finetuning/harness/final_exam_compare.py` (standard library). Inputs: Prompt B `test` file + one candidate file, scorer v2. Pairs every answerable ID: fixed, regressed, exact one-sided McNemar p (same formula as `gate.py`, imported from it: `gate.py` uses the standard library only); unsafe counts on the 588 impossible questions; prints the §4 verdict. Refuses `test` without `--allow-test`, mismatched IDs, line counts ≠ split size, `scorer_version` ≠ 2. Output `results/YYYY-MM-DD_final_compare_test_<label>.json` (inputs with SHA-256, git commit). | Gatekeeper and its rules stay untouched. Needs a one-page spec, tests, LOG. About 1 h. |
| (b) `--allow-test` in the Gatekeeper | Lift the refusal behind a flag. | Changes an approved agent; needs a `test` gate set (none is frozen); applies R1/R3/R4 too, which the winning rule does not use. |

Question set for the comparison (chosen): **all** 1,198 answerable and 588
impossible `test` questions (matches Stage B EX and the decided rule).

The script also runs adapter vs Prompt B and Prompt C vs Prompt B, for the
report only.

## 6. Report contents (Phase 7)

Per setup, full `test` split, counts beside percentages:
1. Answerable EX, valid SQL rate, correct abstentions, unsafe answers,
   unnecessary abstentions (protocol §7).
2. Research metrics (`research_metrics.py --allow-test`): Rexe, Pexe, F1exe,
   Pans, Rans, F1ans, RS(0/5/10/N), always-ABSTAIN reference row.
3. Winning rule result (§4, §5) for the two-step setup; the same paired
   counts for adapter and Prompt C, reported only.
4. Cost: latency median and p95 (router/writer split for setup 4), wall time,
   peak GPU memory, prompt tokens (Prompt C). Training time: 30,227.5 s for
   the final Kaggle session (steps 500 → 1,058); Colab steps 0 → 500 were not
   timed, so the total stays "unknown, at least 8 h 24 min".
5. Error analysis: 40 failures per setup, drawn with seed 42 as 20 from wrong
   or failing SQL on answerable questions and 20 from SQL on impossible
   questions (changed 2026-12-21, LOG; was 40 from all failures), sorted by
   cause (`finetuning/harness/error_sample.py`). It runs after
   the §4 result is logged, and no setting changes because of it.

## 7. Run order on Kaggle (cells in chat, one setup per session)

1. **Prompt B `test`** first. The new run writes to the same path as the
   committed `results/predictions/stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_test.jsonl`
   (2026-11-08, scorer v1). Fix (user, 2026-12-20): one file is renamed.
   Before the run, the notebook renames the old file in the clone to
   `…_test_2026-11-08.jsonl`; on import, the new files are saved locally as
   `…_test_rerun_<date>` so the committed 2026-11-08 files stay unchanged
   (same as the `valid` re-run of 2026-12-13). Reproduction check: all 1,786
   `predicted_sql` identical. Locally, the old file is re-scored to v2
   (`rescore_ehrsql.py --split test --allow-test`) and compared field by
   field with the new run.
   **Any difference: stop and report; nothing else runs until the user
   decides.**
2. **Adapter `test`.**
3. **Prompt C `test`.**
4. Local, no GPU: combine (setup 4) → `final_exam_compare.py` (if §5a) →
   research metrics → LOG → error analysis.

`test` has 1,786 questions. Run times on `test` are not measured yet; one
setup per Kaggle session keeps a session limit from cutting a run in half.
Downloads are unzipped into a new empty folder under `~/AFT_artifacts/`,
read, then only the result files are copied into `results/`.

## 8. Decisions (user, 2026-12-20)

1. McNemar on `test`: **(a) report-only script** `final_exam_compare.py`
   (one-page spec, approval, tests, LOG before it is built).
2. Question set: **(a) full split (1,198 + 588).**
3. File name clash: rename one file (§7 step 1). Prompt B reproduction
   mismatch: **(a) stop and report**; nothing else runs on `test` until the
   user decides.
4. Error analysis size: **(a) 40 per setup, seed 42.**

## 9. Addendum (2026-12-25): one report-only `test` run for the Phase 3b incumbent

Status: **approved by the user, 2026-12-25.** Written before any `test` answer of the
new incumbent exists. Once approved and committed, nothing here changes.

**Why.** The incumbent changed after Phase 7 (adapter + confidence cut-off,
LOG 2026-12-24); its numbers are on `valid` only. One `test` run gives its
final score for the report.

**What runs (once).** The adapter on `test` with `--save-confidence`, frozen
settings (§3), T4 ×1. Code: the commit that adds this section; the notebook
stops if `git diff --name-only 8beee2a HEAD -- finetuning common` is not empty.
Checksums as §2, plus `test.json`
`fdf73447c55a18c0ea201d8a19cdf645539715add49046d41fa394d3acfe51f3` and the
cut-off file `results/2026-12-24_phase3b_threshold_max_token_entropy_train_slice.json`
(its value **1.0838229656219482** is used unchanged).

**Checks before any score is read.** (1) Reproduction: every `predicted_sql`
must equal the Phase 7 adapter `test` file; on any difference, stop and report.
(2) The output file name equals the Phase 7 adapter file, so it is imported
with the suffix `_confidence`; the Phase 7 files stay untouched.

**What is computed (offline).** `apply_confidence.py apply --split test
--allow-test` with the fixed cut-off file; then `final_exam_compare.py
--allow-test` with incumbent = the Phase 7 two-step result
(`phase5_..._test_offline`: 802/1,198, unsafe 356) and candidate = adapter +
cut-off; research metrics for both.

**Report-only rule.** The result changes nothing: not the incumbent, the
cut-off, the statistic, X, or any setting, whatever it shows. Verdict wording
follows §4 (better answerable EX by one-sided McNemar p < 0.05 **and** no more
unsafe answers than the two-step setup), written as "would win / would not
win", report only. No other cut-off value is applied to `test`, including in
a sweep.

**After this run `test` is closed:** no further use for any purpose, report
included.
