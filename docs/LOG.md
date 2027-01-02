# LOG.md: Decisions and Run Notes

Add a short entry whenever you or the agent:
- change a setting from `docs/PROTOCOL.md`,
- make a manual choice (drop bad data, change the learning rate, pick a prompt),
- find a bug that affected scores,
- finish a Kaggle run.

These notes are important. Later, the training agent will need to make these same decisions automatically, so write down **what was decided and why**.

Keep entries short. Newest entry at the bottom.

---

## Entry format

```
### YYYY-MM-DD | Step N | short title
- What happened:
- Decision / change:
- Why:
- Effect on results (if known):
- Files changed / result files:
```

---

## Entries

### 2026-10-22 | Step 1 | Project setup and local Spider smoke test
- What happened: created the Stage A folders, configuration, split preparation script, schema reader, and smoke loader. The local smoke test prepared and loaded the fixed Spider samples and printed one SQLite schema.
- Decision / change: used frozen seed 42, `train_sft` size 3000, `dev_eval` size 300, and SQL timeout 10 seconds. Local Spider root is `data/raw/spider`; Kaggle root is `/kaggle/input/datasets/akshatgupte/spider-data-2`.
- Why: these are the frozen Stage A settings and the user supplied the data locations.
- Effect on results (if known): no model or scoring results yet.
- Files changed / result files: `requirements.txt`, `configs/base.yaml`, `data/prepare_spider.py`, `harness/schema.py`, `scripts/smoke_load.py`, `data/splits/train_sft.json`, `data/splits/dev_eval.json`.

### 2026-10-22 | Step 1 | Dev model and Spider license confirmed
- What happened: user selected the development model and confirmed the Spider license is acceptable for this project.
- Decision / change: development model is `Qwen/Qwen2.5-Coder-1.5B-Instruct`; Spider is used under CC BY-SA 4.0.
- Why: user confirmation.
- Effect on results (if known): no model or scoring results yet.
- Files changed / result files: `docs/PROTOCOL.md`, `docs/LOG.md`.

### 2026-10-22 | Step 1 | Kaggle setup check passed
- What happened: the user ran split preparation and the schema smoke test successfully on Kaggle with the attached private Spider dataset.
- Decision / change: none.
- Why: validate the Stage A data path and scripts before building the scorer.
- Effect on results (if known): `train_sft` has 3000 examples and `dev_eval` has 300 examples; no model or scoring results yet.
- Files changed / result files: no result file; Kaggle setup-check notebook run completed.

### 2026-10-22 | Step 2 | Local gold-query validation passed
- What happened: ran the complete `dev_eval` gold-query check locally after the executor and scorer unit tests passed.
- Decision / change: none; no gold-query failures or metric issues were found.
- Why: validate the execution-accuracy scorer before any model evaluation.
- Effect on results (if known): EX 100.0% (300/300), valid SQL 100.0%, gold failed 0.
- Files changed / result files: `results/2026-10-22_step2_check_gold.json`, `results/predictions/step2_check_gold.jsonl`.

### 2026-10-22 | Step 3 | Prompt B frozen after Kaggle baseline comparison
- What happened: user ran both full 300-example prompt-only baselines on Kaggle using `Qwen/Qwen2.5-Coder-1.5B-Instruct`.
- Decision / change: froze Prompt B for all subsequent training and evaluation.
- Why: Prompt B achieved EX 59.3% (178/300) and valid SQL 77.7%, versus Prompt A at EX 12.7% (38/300) and valid SQL 15.0%. The choice uses aggregate scores only, not individual dev-set error inspection.
- Effect on results (if known): Prompt B is the baseline to compare with the adapter in Step 4. Prompt A errors: 249 `other`, 6 `no_such_column`, 7 `wrong_result`; Prompt B errors: 23 `other`, 42 `no_such_column`, 2 `no_such_table`, 55 `wrong_result`.
- Files changed / result files: `results/2026-10-22_step3_promptA_qwen2.5-coder-1.5b.json`, `results/2026-10-22_step3_promptB_qwen2.5-coder-1.5b.json`, and their 300-row prediction JSONL files.

### 2026-10-23 | Step 4 | First Prompt-B QLoRA adapter run
- What happened: trained a QLoRA adapter for two epochs on Kaggle, then evaluated it on the frozen 300-example `dev_eval` split.
- Decision / change: used the frozen Prompt B and starting QLoRA settings (rank 16, alpha 32, dropout 0.05, 4-bit NF4, fp16, learning rate 2e-4, effective batch size 16, seed 42). The SFT builder kept 2963 of 3000 examples and dropped 37 above the 2048-token limit.
- Why: Prompt B was frozen after Step 3; over-length examples cannot fit the frozen maximum sequence length.
- Effect on results (if known): adapter EX 59.7% (179/300), valid SQL 85.0%; Prompt-B base EX 59.3% (178/300), valid SQL 77.7%. The EX difference is one example and should not be over-claimed. Adapter errors: 7 `no_such_table`, 38 `no_such_column`, 76 `wrong_result`, 0 `other`.
- Files changed / result files: `results/2026-10-23_step4_adapter_qwen2.5-coder-1.5b.json`, `results/predictions/step4_adapter_qwen2.5-coder-1.5b.jsonl`; adapter saved as a private Kaggle dataset with `adapter_info.json` (commit `c2274e4`). Evaluation emitted a PEFT compatibility warning that `kasa_config` was ignored by PEFT 0.20.0; the core LoRA adapter loaded and evaluated successfully.

### 2026-10-24 | Step 5 | 7B Prompt-B QLoRA run completed
- What happened: ran the frozen Prompt-B baseline and a two-epoch 7B QLoRA adapter run on Kaggle, then evaluated the adapter on the fixed 300-example `dev_eval` split.
- Decision / change: used `Qwen/Qwen2.5-Coder-7B-Instruct`, max sequence length 1024, batch size 1, gradient accumulation 16, gradient checkpointing, and paged 8-bit AdamW. The SFT builder retained 2527 training examples at the shorter length.
- Why: these memory-saving settings allowed the 7B model to fit on the Kaggle GPU without an out-of-memory fallback.
- Effect on results (if known): Prompt-B baseline EX 72.6% (217/299), valid SQL 95.3%; one gold query timed out and was excluded during this Kaggle run. The verified adapter result was EX 72.7% (218/300), valid SQL 94.0%, with 0 `no_such_table`, 16 `no_such_column`, 64 `wrong_result`, and 2 `other` errors. The baseline and adapter denominators differ, so the small EX difference is not a conclusive training gain.
- Files changed / result files: `results/2026-10-24_step5_promptB_qwen2.5-coder-7b.json`, `results/predictions/step5_promptB_qwen2.5-coder-7b.jsonl`, `results/2026-10-24_step5_adapter_qwen2.5-coder-7b.json`, `results/predictions/step5_adapter_qwen2.5-coder-7b.jsonl`; both adapters are preserved together in the private Kaggle dataset `stage-a-sql-adapters`, containing only the required adapter model, configuration, and project metadata files.

### 2026-10-28 | Stage B | EHRSQL MIMIC-III selected and verified
- What happened: user selected EHRSQL v1.5.0's MIMIC-III subset for Stage B, downloaded the provided preprocessed SQLite database, and verified read-only SQLite access locally and in a private Kaggle dataset.
- Decision / change: preserve EHRSQL's official train/valid/test files without resampling; use MIMIC-III only for the initial Stage B work. Treat `is_impossible` questions as a separate abstention task using the exact output token `ABSTAIN`.
- Why: the dataset is a realistic healthcare-domain text-to-SQL benchmark that fits the existing SQLite execution harness. Official splits prevent train/development/test leakage, and separate abstention metrics prevent unsafe SQL output on unsupported questions from being hidden by execution accuracy.
- Effect on results (if known): no Stage B baseline or training result yet. Split counts are train 9,318 answerable; validation 760 answerable and 362 impossible; test 1,198 answerable and 588 impossible.
- Files changed / result files: `docs/STAGE_B_PROTOCOL.md`, `docs/STAGE_B_TASKS.md`, `docs/LOG.md`; no result file.

### 2026-10-28 | Stage B1 | EHRSQL loader, abstention scorer, and smoke test
- What happened: added a validated EHRSQL MIMIC-III split loader, separate Stage B scorer, exact `ABSTAIN` output handling, unit tests, and a CPU smoke script. The smoke test used gold SQL for three answerable validation records and `ABSTAIN` for one impossible validation record.
- Decision / change: kept Stage A scorer and prompt code unchanged; Stage B behavior lives in EHRSQL-specific modules. Impossible records are never passed to SQLite.
- Why: preserve frozen Stage A behavior while making EHRSQL abstention safety metrics explicit and testable.
- Effect on results (if known): smoke answerable EX 100.0% (3/3), valid SQL 100.0%, abstention accuracy 100.0% (1/1), unsafe answers 0, unnecessary abstentions 0. This is an oracle smoke test, not a model result.
- Files changed / result files: `data/ehrsql.py`, `harness/ehrsql_scorer.py`, `harness/ehrsql_output.py`, `harness/test_ehrsql.py`, `scripts/smoke_ehrsql.py`, `configs/ehrsql.yaml`, `results/2026-10-28_stageb1_ehrsql_mimic_iii_smoke.json`, `results/predictions/stageb1_ehrsql_mimic_iii_smoke.jsonl`.

### 2026-10-28 | Stage B2 | Two unfrozen EHRSQL baseline prompts prepared
- What happened: added two general EHRSQL prompt candidates and a dedicated baseline runner/comparison tool. Candidate A is concise; candidate B additionally tells the model to use only tables and columns in the supplied schema. Both require the exact `ABSTAIN` token for unsupported questions and prohibit medical advice.
- Decision / change: no prompt is frozen yet; the two candidates will be compared only on aggregate metrics from the full official validation split.
- Why: Stage B protocol permits at most two general prompt candidates and requires selection without per-example validation tuning.
- Effect on results (if known): no Stage B model baseline result yet. The runner and all Stage A/Stage B unit tests pass (18 tests).
- Files changed / result files: `harness/ehrsql_prompts.py`, `harness/run_ehrsql_baseline.py`, `harness/compare_ehrsql.py`, `harness/test_ehrsql_prompts.py`, `configs/ehrsql.yaml`; no new model result file.

### 2026-10-28 | Stage B1 | Support flat Kaggle EHRSQL upload layout
- What happened: the first Kaggle smoke run found `mimic_iii.sqlite` at the attached dataset root rather than under `mimic_iii/`.
- Decision / change: the EHRSQL loader now accepts both the official nested layout and a flat Kaggle layout for the SQLite database and official split JSON files.
- Why: Kaggle dataset uploads may flatten the selected files while retaining the same official EHRSQL contents; accepting both paths avoids a storage-layout-only failure.
- Effect on results (if known): no model result changed. All 19 unit tests and the local oracle smoke test passed after the change.
- Files changed / result files: `data/ehrsql.py`, `harness/test_ehrsql.py`, `configs/ehrsql.yaml`, `docs/LOG.md`, `results/2026-10-28_stageb1_ehrsql_mimic_iii_smoke.json`.

### 2026-10-31 | Stage B2 | Fixed EHRSQL gold-query accounting
- What happened: verification of the first Prompt A and Prompt B validation artifacts found prompt-dependent gold-failure counts. The scorer had classified answerable `ABSTAIN` outputs before running their gold SQL, so broken gold queries could be hidden by a model abstention.
- Decision / change: Stage B now executes gold SQL before handling an answerable prediction, and four validation records are excluded identically from every baseline using the saved gold-only preflight IDs in `configs/ehrsql.yaml`.
- Why: gold failures must depend only on the fixed database and gold SQL, never on a model output. The supplied MIMIC-III SQLite database has four gold queries with missing columns: `systolic_bp_lower`, `temperature_lower` (two queries), and `sao2_lower`.
- Effect on results (if known): the valid split has 760 answerable records, 4 fixed gold failures and 756 EX-scored records. The earlier Prompt A/B artifacts remain internally consistent but are invalid for prompt selection and must be retained only as debugging artifacts. The local gold preflight achieved oracle EX 100.0% (756/756); this is not a model result.
- Files changed / result files: `harness/ehrsql_scorer.py`, `harness/check_ehrsql_gold.py`, `harness/run_ehrsql_baseline.py`, `harness/test_ehrsql.py`, `configs/ehrsql.yaml`, `docs/STAGE_B_PROTOCOL.md`, `docs/LOG.md`, `results/2026-10-31_stageb2_ehrsql_mimic_iii_check_gold_valid.json`, `results/predictions/stageb2_ehrsql_mimic_iii_check_gold_valid.jsonl`.

### 2026-11-05 | Stage B2 | Prompt B frozen after corrected EHRSQL validation comparison
- What happened: verified corrected, full-validation baseline artifacts for Prompt A and Prompt B, each with 1,122 predictions. Both use the same four fixed gold-query exclusions, leaving 756 answerable examples for EX.
- Decision / change: froze Prompt B for the Stage B base-model test baseline, SFT construction, and all adapter evaluations.
- Why: Prompt B slightly improved answerable EX (70/756, 9.3%, versus 69/756, 9.1%) and substantially improved impossible-question abstention accuracy (222/362, 61.3%, versus 94/362, 26.0%). It also produced fewer unsafe answers (140 versus 268). Prompt A had a slightly higher valid-SQL rate (167/760, 22.0%, versus 159/760, 20.9%), but that did not outweigh Prompt B's safety advantage.
- Effect on results (if known): the prompt choice was based only on aggregate validation metrics; no individual validation records were used to tune either prompt. The untouched EHRSQL test split has not yet been run.
- Files changed / result files: `docs/STAGE_B_PROTOCOL.md`, `docs/STAGE_B_TASKS.md`, `docs/LOG.md`, `results/2026-10-31_stageb2_ehrsql_mimic_iii_promptA_qwen2.5-coder-1.5b_valid.json`, `results/2026-10-31_stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid.json`, and their prediction JSONL files.

### 2026-11-09 | Stage B2 | Frozen Prompt-B test baseline completed
- What happened: ran the frozen `Qwen/Qwen2.5-Coder-1.5B-Instruct` Prompt-B baseline once on the official untouched EHRSQL MIMIC-III test split. The downloaded result JSON and 1,786-row prediction JSONL were verified locally against each other.
- Decision / change: completed Stage B2. The test preflight failures are now configured separately from validation failures: both splits have four, but they are different record IDs. Future test adapter evaluations must use the test list, leaving the same 1,194-example EX denominator.
- Why: the summary metadata from the completed test run carried the validation exclusion IDs even though its runtime scorer correctly found four different test gold failures. Split-specific lists make the fixed denominator explicit and reproducible for the base-versus-adapter test comparison.
- Effect on results (if known): test answerable EX 9.0% (107/1,194); valid SQL 21.0% (251/1,198); abstention accuracy 39.5% (232/588); unsafe answers 356; unnecessary abstentions 119; gold failures 4. No adapter was trained or evaluated in this step.
- Files changed / result files: `configs/ehrsql.yaml`, `harness/run_ehrsql_baseline.py`, `harness/test_ehrsql.py`, `docs/STAGE_B_PROTOCOL.md`, `docs/STAGE_B_TASKS.md`, `docs/LOG.md`, `results/2026-11-08_stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_test.json`, and its prediction JSONL.

### 2026-11-09 | Stage B3 | EHRSQL SFT preparation utility added
- What happened: added a configurable EHRSQL SFT builder for answerable official training records only. It uses frozen Prompt B, the SQLite-derived MIMIC-III schema, the gold SQL completion, and the tokenizer end-of-text token. It writes a JSONL corpus and a separate token-length/drop report.
- Decision / change: use the Stage A starting QLoRA sequence limit of 2,048 tokens for the initial EHRSQL preparation report. The generated SFT JSONL remains ignored because it is derived from the benchmark data; the compact report is saved under `results/` after a real Kaggle run.
- Why: token-length filtering must be measured before training so any dropped records are explicit and reproducible. No model, tokenizer, or dataset was downloaded locally for this code-only change.
- Effect on results (if known): no training or SFT preparation run has occurred yet; no token counts or dropped-example counts are claimed.
- Files changed / result files: `configs/train_ehrsql_qlora.yaml`, `train/make_ehrsql_sft_data.py`, `train/test_make_ehrsql_sft_data.py`, `.gitignore`, `docs/LOG.md`; no new result file.

### 2026-11-10 | Stage B3 | EHRSQL Prompt-B SFT data prepared
- What happened: ran the EHRSQL SFT preparation utility on Kaggle's official MIMIC-III training split, then verified the downloaded JSONL and report locally. The JSONL has 8,959 unique records, each with a frozen Prompt-B prompt and non-empty gold SQL completion.
- Decision / change: retain 8,959 of 9,318 answerable training records at the frozen 2,048-token sequence limit; drop 359 records exceeding that limit. The generated JSONL stays local/ignored under `data/sft/`; the compact preparation report is retained under `results/`.
- Why: records longer than the configured sequence limit cannot be trained without truncating the prompt or completion. Keeping the recorded fixed subset makes the later QLoRA run reproducible.
- Effect on results (if known): token lengths were min 1,721, median 1,828, mean 1,860.9, and max 2,271. No model training or adapter evaluation has occurred.
- Files changed / result files: `data/sft/ehrsql_mimic_iii_prompt_b.jsonl` (ignored derived data) and `results/2026-11-10_stageb3_ehrsql_mimic_iii_sft_prep.json`.

### 2026-11-10 | Stage B3 | EHRSQL QLoRA training runner added
- What happened: added a Stage B-specific QLoRA trainer that validates the prepared SFT JSONL, applies loss only to SQL completion tokens, uses the configured QLoRA settings, and writes adapter metadata with the data count, prompt, model, seed, settings, and Git commit.
- Decision / change: preserve the existing Stage A trainer unchanged; use the dedicated EHRSQL runner for the Stage B adapter so its metadata and safety-relevant experiment context are unambiguous.
- Why: the next run must be directly comparable with the frozen Prompt-B test baseline and must retain enough metadata to reproduce adapter evaluation.
- Effect on results (if known): no QLoRA training has been run yet; no adapter or model metric is claimed.
- Files changed / result files: `train/train_ehrsql_qlora.py`, `train/test_train_ehrsql_qlora.py`, `docs/LOG.md`; no new result file.

### 2026-12-06 | Validation Agent | Approach selected for the survey's Validation component (E2)
- What happened: compared three options for the Validation Agent on branch `feature/validation-agent`: the Text2SQL Dataset Analyzer, SQLDriller, and a lightweight hybrid. Inspected source code and tests, and ran the analyzer's bundled Spider demo and edge-case records locally.
- Decision / change: use the Text2SQL Dataset Analyzer (Apache-2.0, pinned commit `f6ff1cc`) as a library in a separate Python 3.11 venv (`.venv-validation/`), with a thin project layer in `agentic_pipeline/agents/validation/`. From SQLDriller, use only its published corrected Spider labels, later. Consistency checks start with the analyzer's deterministic question-SQL rules. No database rows or MIMIC-III data go to external LLM APIs.
- Why: the analyzer already provides parsing, schema, antipattern, consistency, and execution checks with a plugin registry that accepts our own checks (tested). SQLDriller needs Docker, Java, paid LLM calls, and long runs, and supports Spider/BIRD/Beaver only. Analyzer gaps found and to be handled by the new layer: it silently creates an empty database when one is missing, connects read-write, treats EHRSQL impossible questions (null SQL) as parse failures, lacks duplicate-ID/empty-question/multi-statement checks, and gives no overall per-example status.
- Effect on results (if known): none; no validation results yet. Stage A and Stage B code, configs, splits, and results are unchanged.
- Files changed / result files: `CLAUDE.md`, `agentic_pipeline/agents/validation/requirements.txt`, `.gitignore`, `agentic_pipeline/README.md`, `agentic_pipeline/agents/validation/docs/*.md`, `agentic_pipeline/docs/DEVELOPMENT_WORKFLOW.md`, `docs/LOG.md`; no result file.

### 2026-12-07 | Project docs | Overview and task list added; redundant files removed
- What happened: added `docs/PROJECT_OVERVIEW.md` (problem statement through high-level design) and `docs/FEATURES_AND_TASKS.md` (all features and tasks with status). Reviewed the repository for redundant files.
- Decision / change: user approved removing `handoff/HANDOFF.md` (Stage A handoff, covered by this log, `docs/TASKS.md`, and the overview, and out of date about agents) and `walkthrough-validation-agent.html` (6 Dec layout diagram, replaced by `walkthrough-validation-architecture.html`). Per-feature markdown files were considered and not adopted, to avoid duplicating the protocols, data contract, and code docstrings.
- Why: one source of truth per topic; stale copies mislead.
- Effect on results (if known): none. No Stage A or Stage B code, configs, splits, or results changed.
- Files changed / result files: `docs/PROJECT_OVERVIEW.md`, `docs/FEATURES_AND_TASKS.md`, `handoff/VALIDATION_HANDOFF.md`, `docs/LOG.md`; removed `handoff/HANDOFF.md`, `walkthrough-validation-agent.html`.

### 2026-12-08 | Validation Agent | M1 step 4 smoke runs
- What happened: ran the validator locally (commit `60f9156`, analyzer `f6ff1cc`) on real data: Spider `dev_eval` first 50 and full 300, Spider `train_sft` first 50, EHRSQL `valid` first 200 and full 1,122. Data placed in `data/raw/` from the official sources (Spider zip from yale-lily.github.io/spider; EHRSQL `mimic_iii.sqlite` from the EHRSQL README's Google Drive link, split JSONs from `glee4810/EHRSQL` `main`). The EHRSQL split counts match Stage B (valid 1,122 / 362 impossible; test 1,786 / 588; train 9,318). No code changes; 114 tests pass.
- Results: Spider `dev_eval` full: 290 accepted, 10 needs_review, 0 rejected, no execution errors (agrees with the Stage A gold check). Spider `train_sft` 50: 49 accepted, 1 needs_review. EHRSQL `valid` full: 926 accepted, 192 needs_review, 4 rejected; all 362 impossible questions accepted with SQL checks `not_applicable`. The first 200 EHRSQL records contain no impossible questions (they start at index 760), hence the full run.
- Stage B cross-check: the 4 rejected EHRSQL records are exactly the 4 `valid` gold failures in `configs/ehrsql.yaml`, each `UNKNOWN_COLUMN` (`systolic_bp_lower`, `temperature_lower` ×2, `sao2_lower`).
- `CONSISTENCY_UNRESOLVED` share of answerable records: Spider `dev_eval` 18/300 (6.0%), `train_sft` 6/50 (12.0%), EHRSQL `valid` 416/760 (54.7%). On EHRSQL it is mostly `TEMPORAL_ANCHOR_MISSING` (no reference datetime) and `SQL_LITERAL_UNLICENSED` on table-name literals (`'chartevents'`, `'inputevents_cv'`) and `'0'`.
- Surprising: `ANTIPATTERN_DEFECT` sends 192 of 760 answerable EHRSQL records to needs_review: 207 `scalar_subquery_cardinality` hits (template `icd9_code = (SELECT icd9_code FROM d_icd_procedures WHERE short_title = ...)`) and 15 `missing_group_by`. On Spider `dev_eval`, the 8 defects include plausible gold-label problems: `cartesian_product` (`spider_dev_eval_58`, `JOIN` without `ON`), `missing_group_by` (`_85`, `_161`), 5 `not_in_nullable`. The 2 Spider contradictions are typo near-misses (`spider_dev_eval_41` 'langauges') and contains-vs-exact matching (`_299`). `SCHEMA_DATABASE_ISSUE` is on every EHRSQL record: 3 `fk_target_not_key` errors on `ICUSTAYS.ICUSTAY_ID` (warning, as specified).
- Time (`time_ms.total`): EHRSQL `valid` full 26.0 s (consistency 5.7 s, execution 7.1 s); Spider `dev_eval` full 8.4 s.
- Decision / change: none yet. `CONSISTENCY_UNRESOLVED` effect (handoff 6.1) and whether `scalar_subquery_cardinality` should stay needs_review on EHRSQL are left for the user.
- Effect on results (if known): none on Stage A/B; inputs unchanged.
- Files changed / result files: `results/2026-12-08_validation_spider_dev_eval_smoke.json`, `..._spider_dev_eval_full.json`, `..._spider_train_sft_smoke.json`, `..._ehrsql_valid_smoke.json`, `..._ehrsql_valid_full.json`; `docs/LOG.md`. Full reports in `validation_reports/2026-12-08_*` (git-ignored).

### 2026-12-08 | Validation Agent | Rule decisions: CONSISTENCY_UNRESOLVED and scalar_subquery_cardinality
- What happened: the M1 step 4 runs showed two rules firing on large shares of EHRSQL `valid`. Checked `scalar_subquery_cardinality` against the real database: each flagged record's innermost `= (SELECT ...)` subquery was run read-only; 186 of 187 flagged records return at most one row (1 had no simple subquery to test). The lookup tables can hold duplicate names in general (`d_items.label`: 1,341 of 9,284 labels map to more than one `itemid`), but not for the values these questions use.
- Decision / change (user, 2026-12-08): (1) `CONSISTENCY_UNRESOLVED` stays a warning. (2) `scalar_subquery_cardinality` defects become `ANTIPATTERN_REMARK` warnings, via a new `runner.antipattern_warning_patterns` list in `validation.yaml` (read by `run_validation.py`, applied in `verdict.antipattern_check`; message marked "lowered to warning"). Other antipattern defects still go to needs_review. 5 new tests (119 total).
- Why: (1) as needs_review it would send 416 of 760 answerable EHRSQL records to a person, mostly for a missing reference date. (2) The flag means "not guaranteed one row by the schema"; on this database the risk did not occur, and it sent 25% of EHRSQL to review.
- Effect on results: EHRSQL `valid` full: 1,103 accepted, 15 needs_review (all `missing_group_by`), 4 rejected (was 926 / 192 / 4); Stage B gold-failure cross-check still matches. Spider `dev_eval` full unchanged (290 / 10 / 0; no scalar-subquery flags).
- Files changed / result files: `verdict.py`, `run_validation.py`, `validation.yaml`, `tests/test_verdict.py`, `tests/test_run_validation.py`, `docs/DATA_CONTRACT.md` §5; `results/2026-12-08_validation_ehrsql_valid_full_rule2.json`, `results/2026-12-08_validation_spider_dev_eval_full_rule2.json`.

### 2026-12-08 | Repository layout | Fine-tuning code and shared code separated
- What happened: user asked to separate fine-tuning files from code every part needs. Files moved with `git mv` (history kept): `harness/executor.py`, `harness/schema.py` → `common/sql/`; `data/ehrsql.py` → `common/datasets/`; `harness/`, `train/`, `configs/`, `scripts/`, `data/prepare_spider.py`, `requirements.txt` → `finetuning/`. `data/` now holds data only (`splits/`, `raw/`); `results/` stays at the root.
- Decision / change: only code already shared (Stage A/B and the Validation Agent use the executor, schema reader, and EHRSQL loader) went to `common/`; scorers stay in `finetuning/harness/` until a second user needs them. Changes inside files: import paths, `Path(__file__).parents[1]` → `parents[2]` in scripts run by file path, default `--config` paths, usage lines, and paths in `docs/KAGGLE.md`, `PROTOCOL.md`, `STAGE_B_PROTOCOL.md`, `TASKS.md`, the `AGENTS.md` layout block, `.gitignore` comment; new root `README.md`. Earlier LOG entries and result files keep their old paths as history.
- Why: clearer structure: one place for shared code, one for Stage A/B, one per agent (`agentic_pipeline/`).
- Effect on results: none. No prompt, metric, seed, split, timeout, or config value changed. Verified before (on `main`) and after: 27 Stage A/B tests pass; Spider gold check EX 100.0% (300/300); EHRSQL gold check valid and test: 4 gold failures each, answerable EX 100.0% (756/756, 1194/1194); result and prediction files identical apart from timestamps, commit, and config path. Every script's `--help` runs by file path and with `-m`.
- New commands: e.g. `python finetuning/harness/run_baseline.py --config finetuning/configs/base.yaml ...`, `python -m pytest finetuning`. Kaggle notebooks must use the new paths.
- Files changed / result files: moves above; `AGENTS.md`, `README.md`, `.gitignore`, `docs/`; no result files.

### 2026-12-08 | Validation Agent | Phase 1: EHRSQL train and test validated; gate set frozen
- What happened: ran the validator (commit `a532fc6`, analyzer `f6ff1cc`; working tree had uncommitted doc-only changes) on the full EHRSQL `train` (9,318) and `test` (1,786), and re-ran `valid` (1,122) at the committed code. No code changes; 146 tests pass.
- Results: `test`: 1,750 accepted, 32 needs_review, 4 rejected (39.7 s). `train`: 9,090 accepted, 149 needs_review, 79 rejected (310.6 s); `train` has no impossible questions. `valid` re-run: 1,103 / 15 / 4, identical per record (status and errors) to `2026-12-08_ehrsql_valid_full_rule2`.
- Stage B cross-check (`test`): the 4 rejected records are exactly the 4 `test` gold failures in `finetuning/configs/ehrsql.yaml`, each `UNKNOWN_COLUMN` (`mean_bp_lower`, `sao2_lower`, `temperature_lower`, `diastolic_bp_lower`). All 588 impossible `test` questions accepted with SQL checks `not_applicable`.
- Surprising: (1) all 79 `train` rejections are `UNKNOWN_COLUMN` on the same "has X been normal?" template, i.e. the same missing normal-range columns as the Stage B gold failures (`systolic_bp_lower` 21, `heart_rate_lower` 14, `temperature_lower` 14, `mean_bp_lower` 13, `sao2_lower` 11, `diastolic_bp_lower` 6). (2) `CONSISTENCY_CONTRADICTION` appears for the first time on EHRSQL (`test` 3, `train` 7), all `NEAR_MISS_LITERAL_MISMATCH` between a truncated SQL value and the question's full word (e.g. `'docusat'` vs "docusate", `'op red-int fix tib/fibul'`, `'dialys'`, `'other bronchoscopy'` vs "another bronchoscopy"). The 3 `test` literals exist in the database and the queries run; for `ehrsql_test_d4a8e87409fb5d50bb684ccc` the database holds both `'docusat'` (1 row) and `'docusate'` (5 rows), so that gold label is doubtful. needs_review is the intended outcome. (3) All `ANTIPATTERN_DEFECT` records are `missing_group_by` (`test` 29, `train` 142); every needs_review record has exactly one cause.
- `CONSISTENCY_UNRESOLVED` share of answerable records: `test` 639/1,198 (53.3%), `train` 5,301/9,318 (56.9%); lowered `scalar_subquery_cardinality` records: `test` 265, `train` 2,311.
- Gate set frozen (Gatekeeper rule, 2026-12-08): `results/2026-12-08_gate_set_ehrsql_valid.json` = the `accepted` IDs of EHRSQL `valid` from run `2026-12-08_ehrsql_valid_full_phase1`, generated from `results.jsonl`: 741 answerable + 362 impossible = 1,103; the 19 excluded IDs (4 rejected, 15 needs_review) are listed in the file.
- Stage B SFT overlap (from `results/2026-11-10_stageb3_ehrsql_mimic_iii_sft_prep.json` `dropped_ids`): the 8,959 retained SFT records contain all 79 rejected and all 149 needs_review `train` records; accepted only would leave 8,731.
- Decision / change: none. Whether Stage B3 trains only on accepted records is an open question for the user (below).
- Effect on results: none on Stage A/B; inputs unchanged.
- Files changed / result files: `results/2026-12-08_validation_ehrsql_train_full.json`, `..._ehrsql_test_full.json`, `..._ehrsql_valid_full_phase1.json`, `results/2026-12-08_gate_set_ehrsql_valid.json`; `docs/LOG.md`, `handoff/HANDOFF.md`. Full reports in `validation_reports/2026-12-08_ehrsql_{train,test}_full`, `..._valid_full_phase1` (git-ignored).

### 2026-12-09 | Gatekeeper | E3 built (spec, gate.py, run_gate.py) and run on existing predictions
- What happened: Gatekeeper (survey E3) built on branch `feature/gatekeeper-agent` from the approved spec (`agentic_pipeline/agents/gatekeeper/docs/SPEC.md`): `gate.py` (load predictions and gate set, match IDs, rules R1–R5, exact one-sided McNemar), `run_gate.py` (command line, result JSON, refuses `test`, never overwrites), 54 tests; own environment `.venv-gatekeeper` (Python 3.11, PyYAML 6.0.3, pytest 9.2.0). It reads the `correct` / `gold_failed` / `is_impossible` / `unsafe_answer` fields the frozen Stage A/B scorers wrote; it runs no SQL. Check: full-split EX recomputed from the prediction files reproduces every logged number (178/300, 179/300, 217/299, 218/300, 69/756, 70/756).
- Decision / change (user, 2026-12-09): McNemar one-sided, α 0.05; regressions counted on answerable questions only (impossible ones covered by R5); gold failures in either file excluded from both sides; `CLAUDE.md` scope line for the Gatekeeper. Rollback/retry and the survey's E3 evaluation are later phases.
- Spider development gate set: `results/2026-12-09_gate_set_spider_dev_eval.json`, 290 accepted `dev_eval` IDs from a fresh validation run (`2026-12-09_spider_dev_eval_full_gate`, identical per record to `2026-12-08_spider_dev_eval_full_rule2`).
- Results (all three `reject`; counts recomputed by an independent script, identical):
  - Spider 1.5B Prompt B → adapter: gate-set EX 174/290 → 175/290 (+0.34 pp), fixed 37, regressed 36 (12.4%), p = 0.5. Fails R1, R2, R3.
  - Spider 7B Prompt B → adapter: 212/289 → 213/289 (+0.35 pp), fixed 24, regressed 23 (8.0%), p = 0.5; `spider_dev_eval_25` excluded (7B Prompt B gold timeout). Fails R1, R2, R3.
  - EHRSQL 1.5B Prompt A → Prompt B (`valid` gate set): 69/741 → 70/741 (+0.13 pp), fixed 19, regressed 18 (2.4%), p = 0.5; unsafe answers 268 → 140, 0 new unsafe. Fails R1, R2; passes R3, R5.
- Note: p = 0.5 exactly whenever fixed = regressed + 1 (symmetry of Binomial(n, 0.5)); not a bug.
- Surprising: Prompt B, the frozen Stage B prompt chosen mainly for abstention (correct abstention 26.0% → 61.3%), would be rejected by this gate, because R1/R2 credit only answerable EX and R5 only forbids more unsafe answers. Open question below; rules unchanged.
- Effect on results: none on Stage A/B; inputs unchanged.
- Files changed / result files: `agentic_pipeline/agents/gatekeeper/` (new), `CLAUDE.md`, `agentic_pipeline/README.md`; `results/2026-12-09_gate_set_spider_dev_eval.json`, `results/2026-12-09_validation_spider_dev_eval_full_gate.json`, `results/2026-12-09_gate_spider_1.5b_promptB_vs_adapter.json`, `results/2026-12-09_gate_spider_7b_promptB_vs_adapter.json`, `results/2026-12-09_gate_ehrsql_1.5b_promptA_vs_promptB.json`.

### 2026-12-09 | Plan | Phase 3 decisions and development plan update (Phases 4–9)
- What happened: Phase 3 (Stage B3) started on branch `stage-b/b3-adapter`. Section 0 checks matched the handoff (main `cd13fdd`; 146 + 54 tests pass; project-map PR not merged). The user then answered the Phase 3 open decisions and updated the development plan. Found on the user's Kaggle account (screenshot): the datasets `ehrsql-mimic-iii-stage-b` (5 files), `dataset-json` (1 file), `stage-a-sql-adapters`, and `stage-b-ehrsql-checkpoint-700` (204 MB, not in this log). Contents checked below.
- Decision / change (user, 2026-12-09):
  1. EHRSQL adapter evaluation: add an `--adapter` option to `finetuning/harness/run_ehrsql_baseline.py` (same prompt, generation, scoring and output format as the baseline). Spec and approval first.
  2. The same change records GPU type, median and p95 latency per query (warm-up excluded), peak GPU memory, and (for training) training time.
  3. Order: all development work and gating use `valid`; `test` is not run in Phase 3. Step B3's "evaluate once on test" moves to Phase 7.
  4. Gatekeeper rules R1–R5 stay unchanged for gating the adapter. (The general abstention-credit question stays open.)
  5. Held-out train slice: 500 records, picked with seed 42 from the 8,731 SFT records that the Validation Agent `accepted` (8,959 minus 79 rejected minus 149 needs_review). The slice is removed from the SFT file, so the adapter trains on 8,459 records. **This replaces the 2026-12-09 decision "Stage B3 keeps all 8,959 records".** The adapter and the Phase 4 retrieval store learn from the same 8,459 records; neither contains the slice, `valid` or `test` questions.
  6. All tuning (context-model retrieval, any adapter choice) uses the slice, never `valid`. `valid` is used for gating only. The adapter uses its final checkpoint; no checkpoint selection, no hyperparameter search (QLoRA settings stay frozen).
  7. Before training (step 4b): sort 20–30 of Prompt B's `valid` failures by cause (dialect/date functions, "current time" convention, output format, wrong table or join, misunderstood term, other) and log the breakdown. Diagnostic only: it does not change Prompt B, and no glossary entry may come from it. Glossary entries come from the schema, documentation and the train slice.
  8. New phases: 4 Context model (base model + retrieval of schema cards, glossary and example pairs; store built from train only; tuned on the slice; retrieval recall logged). 5 Hybrid (adapter + the same retrieval) on `valid`. 6 Freeze all configs and write down the winning rule before any `test` run. 7 Final exam: Prompt B base, adapter, context and hybrid each answer `test` once, with the same denominators; report answerable EX, abstention, regressions vs Prompt B, latency, GPU memory, training time; then error analysis of 30–50 failures per config. Old Phase 4 (Validation M3) and Phase 5 (E2 evaluation) become Phases 8 and 9; if M3 would change which records count, it runs before the Phase 6 freeze.
  9. Phase 7 re-runs Prompt B on `test` with the other configs. It must reproduce 107/1,194; if not, stop and find the cause (library version, decoding, scorer) before comparing anything.
  10. Regressions on `test` come from a separate report-only script (same fixed/regressed counting). The Gatekeeper keeps refusing `test`; the report feeds no decision.
  11. Branch for Stage B work: `stage-b/b3-adapter`.
- Why: objective (user): pick the most practical setup for real-world use, judged on accuracy, stability, adaptability and cost together. Tuning on the slice keeps the `valid` gate fair for every config (the gate set covers 1,103 of 1,122 `valid` questions). Holding the slice out of the SFT file is cheap because no logged training has run.
- Kaggle check (read-only cell, user, 2026-12-09): `ehrsql-mimic-iii-stage-b` holds `mimic_iii.sqlite`, `train/valid/test.json` (all 4 SHA-256 identical to the local official copies) plus `tables.json` (17,674 bytes; not used, the schema comes from `sqlite_master`). `dataset-json` holds `ehrsql_mimic_iii_prompt_b.jsonl` (62,168,544 bytes, 8,959 lines, fields `id`, `prompt`, `completion`), the SFT file from 2026-11-10. `stage-b-ehrsql-checkpoint-700` is an **unlogged partial QLoRA run**: base `Qwen/Qwen2.5-Coder-1.5B-Instruct`, r 16, alpha 32, dropout 0.05, 7 target modules, PEFT 0.21.2; `global_step` 700 of `max_steps` 1,120 (2 epochs; 560 steps per epoch fits 8,959 records at accumulation 16), epoch 1.25; logged training loss 0.845 at step 10 and 0.0012 at step 700. No run time is recorded in it. It was trained on the data that includes the new slice, so it is **not used**; training restarts from scratch on 8,459 records.
- Limit: `train` has no impossible questions, so the slice cannot measure abstention; abstention is measured on `valid` at the gate.
- Effect on results: none yet. No code, config, split or result changed. The SFT file must be rebuilt (or filtered) to 8,459 records; how is part of the step-2 spec.
- Files changed / result files: `docs/LOG.md`, `handoff/HANDOFF.md`, `docs/STAGE_B_TASKS.md`; no result file.

### 2026-12-09 | Stage B3 | Adapter evaluation, measurement and held-out slice built (step 3)
- What happened: built the approved spec `docs/STAGE_B3_SPEC.md` on `stage-b/b3-adapter` in four pieces, each with tests: (1) `finetuning/train/make_ehrsql_train_slice.py` picks the held-out slice; (2) `finetuning/train/filter_ehrsql_sft_data.py` removes it from the SFT file; (3) `--adapter` for `finetuning/harness/run_ehrsql_baseline.py` (refuses a missing `adapter_info.json` or a model/prompt mismatch before loading the model); (4) `finetuning/harness/measurement.py` (GPU, library versions, per-query latency median and p95, peak GPU memory), used by the runner and the trainer (`adapter_info.json` gets Trainer runtime, peak memory, resume point). Commits `0f8805d`, `b8a7918`, `fa140d0`, `87d0ec0`.
- Slice (real local run): 8,959 SFT records; 9,090 `accepted` in `train`; pool 8,731; slice 500 (seed 42); 8,459 left for training. A second run gave identical IDs. File `results/2026-12-09_stageb3_ehrsql_train_slice.json`; its `git_commit` reads `e9a7ae7` because the script was committed afterwards (`0f8805d`).
- Filter (smoke run): a fake file with the real 8,959 IDs gave 8,459. The real filtered file and its checksums come from the Kaggle run (step 4).
- Unchanged behaviour: without `--adapter`, the runner's prediction lines and result fields match the pre-Phase-3 runner (`cd13fdd`) on fake data, apart from the new `latency_ms` field and `measurement` block. Generation now runs one batch per call in the same slices (batch size 1), so answers are the same.
- Decisions (user, 2026-12-09): (a) the adapter is evaluated with the same 4-bit loader as Prompt B (library default, FP4; training uses NF4); known limitation: the adapter may score slightly lower than with NF4. 5 warm-up queries are left out of latency statistics. `latency_ms` is stored per prediction line. The local CPU smoke run of runner and trainer is replaced by a `--smoke` cell on Kaggle (no local torch); slice and filter were smoke-run locally.
- Tests: 177 (Stage A/B + validation, was 146) and 55 (Gatekeeper, was 54), all passing.
- Effect on results: none yet; no model was run.
- Files changed / result files: the four scripts and their tests, `finetuning/harness/run_ehrsql_baseline.py`, `finetuning/train/train_ehrsql_qlora.py`, `agentic_pipeline/agents/gatekeeper/tests/test_gate.py`, `docs/STAGE_B3_SPEC.md`; `results/2026-12-09_stageb3_ehrsql_train_slice.json`.

### 2026-12-10 | Stage B3 | Prompt B `valid` failures sorted by cause (step 4b)
- What happened: sampled 30 of Prompt B's 686 answerable `valid` failures (gold query OK, `correct` false) with `random.Random(42).sample(sorted(ids), 30)` and tagged each with every cause present, from the question, gold SQL, prediction and the SQLite error on the read-only database (one annotator, Claude; judgement). Done while the adapter trains; the plan had it before training. It changes nothing in training.
- Results (records with the cause, of 30; one record can have several): wrong table, column or join 25; current-time convention (dataset "now" and 21xx years; the model writes `CURRENT_DATE`, `DATE('now')`, 2004, 2023) 19; misunderstood term (hard-coded codes/itemids instead of label lookups, `age` vs birth date, "leave the hospital" read as death) 17; dialect/date functions (MySQL `DATE_SUB`/`INTERVAL`, all 6 syntax errors in the sample) 7; output format (list or count for a yes/no question) 5; other: unnecessary `ABSTAIN` 4. Most frequent single pattern: `DOB`/`DOD` read from `ADMISSIONS` (they are in `PATIENTS`), 10 of 30.
- The sample's error types match the pool: `no_such_column` 16/30 vs 380/686, `syntax_error` 6/30 vs 139/686, unnecessary abstention 4/30 vs 61/686.
- Decision / change: none. Diagnostic only; Prompt B unchanged; no glossary entry may come from it (user, 2026-12-09).
- Effect on results: none.
- Files changed / result files: `results/2026-12-10_stageb3_promptB_valid_failure_sort.json` (IDs, causes, one-line note each, counts).

### 2026-12-10 | Plan | Fine-tuning agent placed after the Phase 3 gate (Phase 3b)
- What happened: the user asked about an agent for the survey's fine-tuning component (§VI-B 3: "Accepted examples and the base model produce a candidate adapter or model"; with E3 retry from checkpoints, §VI-B 5; E5 resource measurement, §VI-B 7).
- Decision / change (user, 2026-12-10): new **Phase 3b, fine-tuning agent**, after the Phase 3 gate result and before Phase 4. Its one-page spec is written after that result, then approval, build, tests. It is a thin controller in `agentic_pipeline/agents/finetuning/` around the Stage B3 scripts (SFT build, slice filter, trainer, `--adapter` evaluation, Gatekeeper). Open for its spec: `CLAUDE.md` scope line; training data rule (survey: accepted examples; Phase 3: all 8,459); retry/rollback; how it runs on a notebook GPU.
- Why: one complete manual cycle (train → `valid` → gate) shows what to automate (start-up failure seen on Kaggle; run times unknown so far), and the gate result decides whether retry or promotion comes first.
- Effect on results: none. Phases 4–9 keep their content and numbers.
- Files changed / result files: `docs/LOG.md`.

### 2026-12-12 | Stage B3 | Scorer v2: Prompt A/B `valid` re-scored, gate A → B re-run
- What happened: EHRSQL's gold SQL is written for the authors' evaluator, which rewrites every query before running it (`post_process_sql`). Scorer v1 ran SQL unchanged: `current_time` became the scoring machine's clock (year 2000; data covers 2100–2105) and `%y` a 2-digit year, so most gold answers came out empty and empty predictions "matched". Scorer v2 (spec `docs/STAGE_B_SCORER_V2_SPEC.md`, approved 2026-12-10; code `4be525f`) applies EHRSQL's rewrite to gold and predicted SQL. Gold only: `valid` empty/NULL/0 results 455/760 → 32, gold failures 4 → 0; `test` 717/1,198 → 66, 4 → 0. Prompt A and B `valid` predictions re-scored locally with `rescore_ehrsql.py` (no model run; predicted SQL unchanged); gate re-run on the new files.
- Decision / change (user, 2026-12-10): adopt EHRSQL's full rewrite; keep our comparison rule; EX out of 760 (`valid`) / 1,198 (`test`), replacing "4 gold failures per split excluded"; `test` re-scoring deferred to Phase 7 (107/1,194 stays a v1 number until then).
- Results, v1 (logged) → v2:
  - Prompt A: EX 69/756 → 20/760; valid SQL 167/760 → 166/760; abstention 94/362 and unsafe 268 unchanged; unnecessary abstentions 15 → 16.
  - Prompt B: EX 70/756 → 16/760; valid SQL 159/760, abstention 222/362, unsafe 140 unchanged; unnecessary abstentions 61 → 64.
  - Gate A → B (`valid` gate set): 69/741 → 70/741 (fixed 19, regressed 18, p 0.5) → 20/741 → 16/741 (fixed 2, regressed 6, p 0.96484375). Still reject; fails R1, R2; passes R3, R4, R5.
- Explained differences: unnecessary abstentions rise only on the 4 v1 gold-failure IDs, now scored. Prompt A loses one valid query (`be3026877e5eb735a09710df`): the rewrite replaces `current_time` inside `CURRENT_TIMESTAMP` (inherited from EHRSQL; 4 Prompt A and 2 Prompt B predictions contain it). The scratch re-score of 2026-12-10 gave the same numbers.
- Effect on results: every earlier Stage B EX number is a v1 number. Prompt B stays frozen (it was chosen mainly for abstention, which v2 does not change). Phase 3 gates use v2 files: incumbent = Prompt B v2.
- Files changed / result files: `docs/LOG.md`, `docs/STAGE_B_PROTOCOL.md` (§5, §8); `results/2026-12-12_stageb2_ehrsql_mimic_iii_prompt{A,B}_qwen2.5-coder-1.5b_valid_scorer_v2.json`, `results/predictions/stageb2_ehrsql_mimic_iii_prompt{A,B}_qwen2.5-coder-1.5b_valid_scorer_v2.jsonl`, `results/2026-12-12_gate_ehrsql_1.5b_promptA_vs_promptB_scorer_v2.json`.

### 2026-12-13 | Plan | Phase 4 (context model) spec approved
- What happened: while the adapter trains, the Phase 4 spec was drafted (`docs/PHASE4_CONTEXT_SPEC.md`): the base model with Prompt B's instruction and full schema, plus k retrieved training question/SQL pairs ("Prompt C"). Scratch measurement on train data only: store 8,459 records, 167 templates; all 500 slice templates are in the store; BM25 word-overlap retrieval puts a same-template example in the top k for 354/436/465/483 of 500 slice questions at k = 1/3/5/10; the identical gold SQL is in the top 5 for 48/500.
- Decision / change (user, 2026-12-13): all recommendations: (1) BM25 word overlap, no download; (2) k = 5, fixed from slice recall, no GPU tuning; (3) full schema as in Prompt B; (4) no glossary in v1; (5) branch `phase4/context-model` from `stage-b/b3-adapter`.
- Why: retrieval needs no training and the store can change without retraining (adaptability, cost); one change at a time against Prompt B; no download needed.
- Effect on results: none yet; nothing built or run.
- Files changed / result files: `docs/PHASE4_CONTEXT_SPEC.md`, `docs/LOG.md`.

### 2026-12-13 | Phase 4 | Context model: store, retrieval, Prompt C built; retrieval report (steps 1–3)
- What happened: built the approved spec `docs/PHASE4_CONTEXT_SPEC.md` on branch `phase4/context-model`. (1) `finetuning/harness/ehrsql_retrieval.py`: store of 8,459 train question/SQL pairs (SFT IDs minus the slice; 0 `valid` and 0 `test` IDs), BM25 on question text only (k1 1.2, b 0.75), ties by ID. (2) Prompt C in `ehrsql_prompts.py` (Prompt B's instruction and schema unchanged + `### Examples` with k retrieved pairs, best first) and `run_ehrsql_baseline.py --prompt C [--store-k, default 5]`: result JSON gets a `context` block (method, k, store size, input checksums, prompt length in tokens), each prediction line gets `retrieved_ids`; Prompt C with an adapter is refused (Phase 5). Commit `9e38856`. (3) `finetuning/harness/retrieval_report.py` (local, no model).
- Retrieval report (`results/2026-12-13_phase4_retrieval_report.json`, k frozen at 5 before it ran; `q_tag` and gold SQL used only to measure):
  - Slice (500): a same-template example in the top 1/3/5/10 for 354/436/465/483; identical gold SQL in the top 5 for 48; retrieval 8.0 ms median, 11.9 ms p95 per question.
  - `valid` gate answerable questions (741, reporting only): top 1/3/5/10 = 433/585/635/686; identical gold SQL in the top 5 for 92 (their IDs are in the file, for the step 5 split "answer could be looked up" vs not); 8.1 ms median, 14.7 ms p95.
- Unchanged: Prompt A/B text (tested against fingerprints of commit `deda628`) and their prediction lines; Stage B settings.
- Dry run on real `valid` (retrieval only, no model): 1,122 questions in 7.9 s; Prompt C about 8,650 characters median (max 12,422) vs about 6,150 for Prompt B. Token counts come from the Kaggle run.
- Note: the report's `git_commit` reads `9e38856`; `retrieval_report.py` was committed afterwards (same as the slice file on 2026-12-09).
- Tests: 215 (Stage A/B + validation, was 192) and 55 (Gatekeeper), all passing.
- Effect on results: none yet; no model has run with Prompt C.
- Files changed / result files: `finetuning/harness/ehrsql_retrieval.py`, `finetuning/harness/ehrsql_prompts.py`, `finetuning/harness/run_ehrsql_baseline.py`, `finetuning/harness/retrieval_report.py`, their tests; `results/2026-12-13_phase4_retrieval_report.json`.

### 2026-12-13 | Stage B3 | Phase 3 training run: adapter trained (steps 0 → 1,058)
- What happened: QLoRA adapter trained on the 8,459-record SFT file (8,959 minus the 500-record slice) with the frozen settings (`finetuning/configs/train_ehrsql_qlora.yaml`). Steps 0 → 500 on Colab over several sessions (timeouts); checkpoint-500 uploaded as Kaggle dataset `aft-checkpoint-500`. An interactive Kaggle session reached step 600; it was not used. The final run (Kaggle notebook `stageb3-train`, Save & Run All) resumed from checkpoint-500 and ran steps 500 → 1,058.
- Checks in the final run: SFT input checksum `MATCH` (`eaad1940…`); filter input 8,959 / slice 500 / output 8,459, output `adc4dd6e…` (same in all sessions); checkpoint `global_step` 500, `max_steps` 1,058, files present.
- Measurement (`adapter_info.json`): Tesla T4 ×1; `train_runtime_s` 30,227.5 (8 h 24 min, final session only); Kaggle notebook total 8 h 27 min (Kaggle page, user); Colab session times for steps 0 → 500 **not recorded**, so total training time is unknown. Peak GPU memory allocated 6,263.9 MB, reserved 14,694.0 MB; `resumed_from` checkpoint-500; `n_training_examples` 8,459; `git_commit` `deda628`. Versions: python 3.13.16, torch 2.11.0+cu130, transformers 5.20.2, peft 0.21.2, bitsandbytes 0.51.0, accelerate 1.15.0.
- Training loss (final session): logged values 0.0003–0.002, session mean 0.0009429. Near-zero loss means the training SQL is reproduced; it says nothing about `valid` accuracy.
- Adapter: `adapter_model.safetensors` SHA-256 `dfe7815f…`; r 16, alpha 32, dropout 0.05, 7 target modules, PEFT 0.21.2. Weights kept outside the repo (`~/AFT_artifacts/`), never committed.
- Effect on results: none by itself; see the `valid` exam entry below.
- Files changed / result files: `docs/LOG.md`.

### 2026-12-13 | Stage B3 | Adapter `valid` exam, Prompt B re-run, gate adapter vs Prompt B (Phase 3)
- What happened: Kaggle Notebook 2 (clones `phase4/context-model` at `9e38856`; T4; same environment as training) ran the adapter on `valid`, a Prompt B re-run, and Prompt C (next entry) in one session. Results imported locally; Prompt B re-run saved under `…_valid_rerun_2026-12-13` so the 2026-10-31 files stay unchanged.
- Reproduction check: Prompt B re-run vs the v2 re-score of 2026-12-12: all 1,122 `predicted_sql` identical (0 differences); `correct`, `valid`, `unsafe_answer`, `unnecessary_abstention`, `error_type` identical; 16/760. Library versions changed since 2026-10-31 did not change the output. Incumbent kept as the v2 file.
- Results (`valid`, scorer v2): adapter answerable EX **545/760 (71.7%)**, valid SQL 668/760 (87.9%), abstention 0/362, unsafe answers 362, unnecessary abstentions 0. Prompt B re-run: 16/760 (2.1%), valid SQL 159/760, abstention 222/362, unsafe 140, unnecessary abstentions 64.
- Cost (T4, batch 1, 4-bit FP4 loader): latency median 9,377 ms / p95 26,426 ms (adapter) vs 6,274 / 10,942 ms (Prompt B); peak GPU memory reserved 2,632 vs 2,554 MB; wall time 12,488.9 s vs 6,835.5 s.
- Gate (`results/2026-12-13_gate_ehrsql_1.5b_promptB_vs_adapter_valid.json`): gate-set EX 16/741 → 540/741; fixed 525, regressed 1 (0.13%), p 2.4e-156; unsafe 140 → 362 (222 new). **Reject**: passes R1–R4, fails R5. Not `ready_for_human_review`, so no regression review.
- Lookup split (local, from the retrieval report's 92 gate IDs whose exact gold SQL is in the store's top 5 for that question): adapter 71/92 on those, 469/649 on the rest.
- Why rejected: `train` has 0 impossible questions, so the adapter never saw `ABSTAIN` as an answer (risk noted in the Phase 4 spec). Rules unchanged.
- Effect on results: fine-tuning raises answerable EX from 2.1% to 71.7% on `valid`; the incumbent stays Prompt B because of R5. Known limitation: evaluation uses the frozen FP4 loader, training used NF4.
- Files changed / result files: `results/2026-12-13_stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_valid.json`, `results/predictions/stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_valid.jsonl`, `results/2026-12-13_stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid_rerun_2026-12-13.json`, `results/predictions/stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid_rerun_2026-12-13.jsonl`, `results/2026-12-13_gate_ehrsql_1.5b_promptB_vs_adapter_valid.json`.

### 2026-12-13 | Phase 4 | Prompt C `valid` exam and gate vs Prompt B (steps 4–5)
- What happened: Prompt C (Prompt B + 5 BM25-retrieved train question/SQL pairs, store 8,459) ran on `valid` in Notebook 2, same session and environment as the adapter and the Prompt B re-run. Every prediction line has 5 `retrieved_ids`.
- Results (`valid`, scorer v2): answerable EX **190/760 (25.0%)**, valid SQL 383/760 (50.4%), abstention 171/362 (47.2%), unsafe answers 191, unnecessary abstentions 79.
- Cost: prompt length 1,907–3,415 tokens, median 2,391; latency median 6,719 ms / p95 16,870 ms; peak GPU memory allocated 2,638.8 MB, reserved 7,990 MB; wall time 8,379.8 s. No training.
- Gate (`results/2026-12-13_gate_ehrsql_1.5b_promptB_vs_promptC_k5_valid.json`): gate-set EX 16/741 → 190/741; fixed 179, regressed 5 (0.67%), p 7.0e-47; unsafe 140 → 191 (61 new). **Reject**: passes R1–R4, fails R5. No human review.
- Lookup split (same 92 IDs): 35/92 correct where the exact gold SQL was among the 5 examples, 155/649 (23.9%) on the rest, so most of the gain does not come from copying.
- Effect on results: retrieval without training raises answerable EX from 2.1% to 25.0% and keeps about half of Prompt B's correct abstentions (171 vs 222); the adapter is far more accurate (71.7%) but never abstains. Incumbent stays Prompt B. Phase 5 (adapter + retrieval) still needs a spec.
- Files changed / result files: `results/2026-12-13_phase4_ehrsql_mimic_iii_promptC_k5_qwen2.5-coder-1.5b_valid.json`, `results/predictions/phase4_ehrsql_mimic_iii_promptC_k5_qwen2.5-coder-1.5b_valid.jsonl`, `results/2026-12-13_gate_ehrsql_1.5b_promptB_vs_promptC_k5_valid.json`.

### 2026-12-13 | Plan | Research-metrics report spec approved
- What happened: one-page spec `docs/RESEARCH_METRICS_SPEC.md` (handoff §8 step 3): a report-only script that scores existing prediction files with EHRSQL-paper style metrics (Rexe, Pexe, F1exe, Pans/Rans/F1ans, RS(0)/RS(10)/RS(N)) plus an "always ABSTAIN" reference row. Never a gate input.
- Decision / change (user, 2026-12-13): approved with all §6 recommendations: (1a) confirm definitions against EHRSQL's evaluator and the 2024 shared-task scoring code (read-only web read) before building; (2a) full split; (3a) report RS(N).
- Why: places our runs next to published EHRSQL numbers; refusal and accuracy in one view.
- Effect on results: none yet; nothing built.
- Files changed / result files: `docs/RESEARCH_METRICS_SPEC.md`, `docs/LOG.md`.

### 2026-12-17 | Report | Research metrics (EHRSQL-paper style) on `valid`
- What happened: built `finetuning/harness/research_metrics.py` + 20 tests from the approved spec `docs/RESEARCH_METRICS_SPEC.md`. Definitions checked first against the source (read-only web read, 2026-12-14): EHRSQL `evaluate.py` (precision/recall/F1 for answerability and execution) and the EHRSQL 2024 shared task `scoring_program/scoring_utils.py` (`reliability_score`, `penalize`); all match the spec. The shared task reports RS(0), RS(5), RS(10), RS(N), so c = 5 was added to the spec. Run on the 5 scorer-v2 `valid` files (no model run; uses the files' `correct` field).
- Results (`valid`, N = 1,122; 760 answerable, 362 impossible; percent):
  - Prompt A: Rexe 2.6 (20/760), Pexe 2.0 (20/1,012), F1exe 2.3, Pans 73.5, Rans 97.9, F1ans 84.0, RS(0) 10.2, RS(5) −431.9, RS(10) −874.0.
  - Prompt B (v2 file and Notebook 2 re-run, identical): Rexe 2.1 (16/760), Pexe 1.9 (16/836), F1exe 2.0, Pans 83.3, Rans 91.6, F1ans 87.2, RS(0) 21.2, RS(5) −344.2, RS(10) −709.6.
  - Prompt C (k 5): Rexe 25.0 (190/760), Pexe 21.8 (190/872), F1exe 23.3, Pans 78.1, Rans 89.6, F1ans 83.5, RS(0) 32.2 (361/1,122), RS(5) −271.7, RS(10) −575.7.
  - Adapter: Rexe 71.7 (545/760), Pexe 48.6 (545/1,122), F1exe 57.9, Pans 67.7, Rans 100.0, F1ans 80.8, RS(0) 48.6, RS(5) −208.6, RS(10) −465.7.
  - Always ABSTAIN (reference, no model): RS(c) 32.3 (362/1,122) for every c.
  - RS(N) is strongly negative for every run (one mistake costs N); values in the file.
- Reading: on RS(0) only the adapter beats "always ABSTAIN" (48.6 vs 32.3); Prompt C ties it (32.2). With any penalty for wrong answers (RS(5), RS(10)) every model scores far below "always ABSTAIN", because each gives hundreds of wrong or unsafe answers. Same conclusion as the R5 gate failures: refusal is the open problem.
- Not comparable one-to-one with the EHRSQL paper (Table 5, T5-base on MIMIC-III test: F1ans 80.3 → 91.4, F1exe 76.6 → 89.9) or the shared task: different comparison rule, refusal method, split and model (written into the report's `comparability` note).
- Note: the re-run's result JSON keeps the original `run_name`; the file paths in the report tell the two Prompt B rows apart.
- Effect on results: report only; no gate or setting changed.
- Files changed / result files: `finetuning/harness/research_metrics.py`, `finetuning/harness/test_research_metrics.py` (tests 235 + 55 passing), `docs/RESEARCH_METRICS_SPEC.md` (RS(5)), `results/2026-12-17_research_metrics_valid_promptA_B_adapter_promptC.json`.

### 2026-12-18 | Plan | Phase 5 spec approved: Prompt B decides, adapter writes
- What happened: Phase 3 (adapter) and Phase 4 (Prompt C) were both rejected on R5 only. Research metrics show Prompt B best at deciding when to answer (F1ans 87.2) and the adapter best at writing SQL (Rexe 71.7). Spec `docs/PHASE5_ROUTER_SPEC.md`: the base model with Prompt B decides answer/ABSTAIN; if it answers, the adapter (Prompt B) writes the SQL. Scratch calculation from the committed prediction files (greedy, so exact): 506/760 EX, unsafe 140 (same IDs as Prompt B), RS(0) 64.9; gate preview 505/741, fixed 490, regressed 1, passes R1–R5.
- Decision / change (user, 2026-12-18): (1a) two-step B → adapter; (2a) offline combine + gate first, then one Kaggle run to confirm and measure; (3a) continue on `phase4/context-model`. The original Phase 5 hybrid (adapter + retrieved examples) is not built now.
- Why: combines the two measured strengths without training; first candidate that could pass all gate rules.
- Honesty note: the design was chosen after looking at `valid` results; `test` (Phase 7) is the real check.
- Effect on results: none yet; nothing built.
- Files changed / result files: `docs/PHASE5_ROUTER_SPEC.md`, `docs/LOG.md`.

### 2026-12-18 | Phase 5 | Offline two-step result (Prompt B decides, adapter writes) and gate (steps 1–2)
- What happened: built `finetuning/harness/combine_router.py` + 12 tests (spec `docs/PHASE5_ROUTER_SPEC.md` §3.1): from two scored scorer-v2 files it keeps the router's line where the router wrote ABSTAIN, else the writer's line; adds `route` and `router_sql`; runs locally on the saved files. Router = Prompt B v2 file, writer = adapter file (both greedy, so the combination is exact).
- Results (`valid`, scorer v2): answerable EX **506/760 (66.6%)**; correct abstentions 222/362; unsafe answers 140 (the same IDs as Prompt B); unnecessary abstentions 64; 836 questions routed to the adapter.
- Research metrics: Rexe 66.6, Pexe 60.5 (506/836), F1exe 63.4, Pans 83.3, Rans 91.6, F1ans 87.2, RS(0) 64.9, RS(5) −82.2, RS(10) −229.2 (always-ABSTAIN 32.3).
- Gate vs Prompt B (`results/2026-12-18_gate_ehrsql_1.5b_promptB_vs_routerB_adapter_valid_offline.json`): gate-set EX 16/741 → 505/741; fixed 490, regressed 1 (0.13%), p 7.7e-146; unsafe 140 → 140, new unsafe 0. **ready_for_human_review**: passes R1–R5. First candidate to pass all rules.
- Regressed ID for review: `97b2f499be0b6d5c7e56c558` ("…patients who had a skull plate insertion procedure completed two times in 2103?"). Checked locally (read-only, scorer v2 rewrite): gold returns `[(0,)]`; Prompt B's SQL uses an invented code (`'SKULL_PLATE_INSERTION'`) and 2021 dates and also returns `[(0,)]`, a coincidental match; the adapter's SQL follows the gold structure but groups by patient and returns no rows (`[]`), so it is scored wrong. Review decision (user, 2026-12-19): accepted. Prompt B's match is coincidental and the adapter's miss is an output-shape slip (no rows instead of 0); this does not block Phase 5. If the same slip recurs, it becomes a Phase 3b training item.
- Honesty note: design chosen after looking at `valid`; `test` (Phase 7) is the real check. Latency and memory of the two-step system are measured in the Kaggle run (step 4).
- Effect on results: candidate for incumbent, subject to human review and the Kaggle confirmation run.
- Files changed / result files: `finetuning/harness/combine_router.py`, `finetuning/harness/test_combine_router.py` (tests 247 + 55 passing); `results/2026-12-18_phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_valid_offline.json`, `results/predictions/phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_valid_offline.jsonl`, `results/2026-12-18_gate_ehrsql_1.5b_promptB_vs_routerB_adapter_valid_offline.json`, `results/2026-12-18_research_metrics_valid_routerB_adapter_offline.json`.

### 2026-12-19 | Phase 5 | Two-step runner `--router B` (step 3)
- What happened: added `--router B` to `finetuning/harness/run_ehrsql_baseline.py` (spec §3.2). Needs `--prompt B` and `--adapter`; any other combination is refused before the model loads. One model load: step 1 runs Prompt B on every question inside `disable_adapter()`; questions where the router did not write ABSTAIN go to step 2 with the adapter on. Same loader, Prompt B text, generation settings, output cleaning and scorer v2 as before. Run name `phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_<split>`, step `P5`.
- Output additions (router mode only): prediction lines get `route`, `router_sql`, `latency_router_ms`, `latency_writer_ms` (null when the router abstained); `latency_ms` = router + writer. Result JSON gets a `router` block (`n_routed_to_writer`) and `measurement.latency_router_ms` / `latency_writer_ms`. Without `--router` the output is unchanged (tested).
- Tests: `finetuning/harness/test_run_ehrsql_router.py`, 12 tests with a fake PEFT model (routing, adapter off in step 1 and back on after, writer skipped when every answer is ABSTAIN, output cleaning, field names, latency sums, refusals, unchanged `--adapter` path). Whole-repo run in the validation venv: 314 passed (12 of them new); `finetuning/` alone: 140 passed; Gatekeeper venv: 55 passed.
- Effect on results: none yet. Step 4 (one Kaggle run on `valid`) must reproduce the offline numbers (506/760, abstentions 222, unsafe 140) and gives the first latency and memory figures.
- Files changed / result files: `finetuning/harness/run_ehrsql_baseline.py`, `finetuning/harness/test_run_ehrsql_router.py`, `docs/LOG.md`.

### 2026-12-20 | Phase 5 | Kaggle two-step run on `valid`, reproduction check and gate (steps 4–5)
- What happened: Kaggle notebook, Tesla T4 (1 GPU), clone of `phase4/context-model` at `7b55938`; adapter from the private dataset `stage-b3-ehrsql-adapter` (uploaded from the local copy of the Phase 3 `adapter_release/`; `adapter_info.json`: 8,459 examples, commit `deda628`). Command: `run_ehrsql_baseline.py --prompt B --split valid --load-in-4bit --adapter <dir> --router B`; seed 42, greedy, 256 new tokens, batch 1, scorer v2. Run date 2026-12-19. Download kept outside the repo in `~/AFT_artifacts/phase5_router_valid/`; the 2 files copied into `results/`.
- Results: answerable EX **506/760 (66.6%)**; valid SQL 613/760; correct abstentions 222/362; unsafe answers 140; unnecessary abstentions 64; 836 routed to the adapter.
- Reproduction check: all 1,122 lines compared with the offline file (`…_valid_offline.jsonl`): 0 differences in `predicted_sql`, `router_sql`, `route`, `correct`, `unsafe_answer`, `unnecessary_abstention`. Step 1 with `disable_adapter()` therefore reproduces Prompt B exactly, and the offline result is confirmed.
- Cost (first measurement of the two-step setup): latency median 14,493.3 ms, p95 36,095.9 ms (router + writer, 5 warm-up queries excluded); router step median 6,246.2 ms, p95 11,348.2 ms (1,117 queries); writer step median 10,215.0 ms, p95 26,860.2 ms (831 queries); peak GPU memory 1,699.7 MB allocated / 2,632.0 MB reserved; wall time 16,959.1 s. For reference (2026-12-13 runs): Prompt B median 6,273.8 ms, wall 6,835.5 s; adapter median 9,377.4 ms, wall 12,488.9 s.
- Gate vs Prompt B (`results/2026-12-20_gate_ehrsql_1.5b_promptB_vs_routerB_adapter_valid.json`): gate-set EX 16/741 → 505/741; fixed 490, regressed 1 (0.135%), p 7.7e-146; unsafe 140 → 140, new unsafe 0. **ready_for_human_review**; the regressed ID is `97b2f499be0b6d5c7e56c558`, already reviewed and accepted by the user on 2026-12-19 (offline entry above).
- Research metrics (`results/2026-12-20_research_metrics_valid_routerB_adapter.json`): Rexe 66.6, Pexe 60.5, F1exe 63.4, Pans 83.3, Rans 91.6, F1ans 87.2, RS(0) 64.9, RS(5) −82.2, RS(10) −229.2, RS(N) −32935.1 (identical to offline).
- Effect on results: the two-step setup (Prompt B decides, adapter writes) is confirmed on `valid` and is the leading candidate for the Phase 6 freeze. It is about 2.3× slower per question than Prompt B alone (median). `test` is still unused (Phase 7).
- Files changed / result files: `results/2026-12-19_phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_valid.json`, `results/predictions/phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_valid.jsonl`, `results/2026-12-20_gate_ehrsql_1.5b_promptB_vs_routerB_adapter_valid.json`, `results/2026-12-20_research_metrics_valid_routerB_adapter.json`, `docs/LOG.md`, `README.md`.

### 2026-12-20 | Plan | Phase 6 (freeze) decisions
- Decision (user, 2026-12-20, "lets go with ur recommendation"): (1) all four setups answer `test` once in Phase 7: Prompt B, Prompt C (k 5), adapter, two-step (Prompt B decides, adapter writes). (2) Winning rule, fixed before any `test` answer exists: the two-step setup wins if it beats Prompt B on answerable EX with a significant one-sided McNemar test (p < 0.05) **and** has no more unsafe answers than Prompt B; research metrics (RS, F1ans, …) are reported only. (3) The two-step `test` result is built offline with `combine_router.py` from the Prompt B and adapter `test` runs (exact on `valid`: 0 differences in 1,122 questions); its latency is reported as router + writer from those runs. (4) Validation M3 stays in Phase 8; it does not run before the freeze.
- Next: write `docs/PHASE6_FREEZE.md` (setups, commits, prompt/adapter/store checksums, settings, winning rule, report contents, run order with a Prompt B reproduction check on `test`), user approval, commit. Nothing is run on `test` in Phase 6.
- Files changed / result files: `docs/LOG.md`.

### 2026-12-20 | Plan | Phase 6 freeze document written; open points decided
- What happened: `docs/PHASE6_FREEZE.md` written: the four `test` setups and how each is produced, code commit check (`da12101`), prompt fingerprints, adapter / retrieval-store / data checksums (SHA-256, measured locally; `test.json` `fdf73447…`, 1,786 questions, 588 impossible), frozen settings, the winning rule word for word, report contents, Kaggle run order. Nothing run on `test`.
- Decision / change (user, 2026-12-20): (1a) McNemar and unsafe comparison on `test` via a new report-only script `final_exam_compare.py` (Gatekeeper unchanged; spec first); (2a) full split, 1,198 answerable + 588 impossible; (3) the Prompt B re-run writes to the same path as the 2026-11-08 `test` predictions: the old file is renamed in the Kaggle clone before the run, new files imported as `…_test_rerun_<date>`; (3a) any Prompt B reproduction difference stops all further `test` runs until the user decides; (4a) error analysis: 40 failures per setup, seed 42, after the winning-rule result is logged.
- Honesty note (in the document): the two-step setup's unsafe answers equal Prompt B's by construction (same router), so that half of the rule checks reproduction only.
- Next: one-page spec for `final_exam_compare.py`.
- Files changed / result files: `docs/PHASE6_FREEZE.md`, `docs/LOG.md`.

### 2026-12-20 | Phase 6 | Final-exam comparison script built (`final_exam_compare.py`)
- What happened: spec `docs/FINAL_EXAM_COMPARE_SPEC.md` approved by the user (2026-12-20) and built. `finetuning/harness/final_exam_compare.py` pairs Prompt B and one candidate file (scorer v2, full split), counts fixed / regressed answerable questions, computes the exact one-sided McNemar p with the Gatekeeper's own `mcnemar_one_sided_p` (imported from `gate.py`), compares unsafe answers on impossible questions, and prints the winning-rule verdict (`wins` / `does_not_win`, failing condition named). Refuses `test` without `--allow-test`, scorer ≠ v2, split mismatch, line count ≠ split size (1,122 / 1,786), duplicate or different IDs, `is_impossible` mismatch, gold failures. Output `results/YYYY-MM-DD_final_compare_<split>_<label>.json`, never overwritten. Report only; Gatekeeper, scorer, runner unchanged.
- Self-check (test, `valid` only): Prompt B v2 file and the Phase 5 Kaggle two-step file trimmed to the frozen gate set (741 + 362) give exactly the Gatekeeper's numbers in `results/2026-12-20_gate_ehrsql_1.5b_promptB_vs_routerB_adapter_valid.json`: fixed 490, regressed 1 (same IDs), p 7.7e-146 (identical value), unsafe 140 vs 140, EX 16 → 505. `test` was not read.
- Tests: 17 new; validation venv 276 passed, Gatekeeper venv 55 passed.
- Effect on results: none; the script runs on `test` only in Phase 7.
- Files changed / result files: `docs/FINAL_EXAM_COMPARE_SPEC.md`, `finetuning/harness/final_exam_compare.py`, `finetuning/harness/test_final_exam_compare.py`, `docs/PHASE6_FREEZE.md` (status line), `docs/LOG.md`.

### 2026-12-20 | Phase 7 | Prompt B `test` run (1 of 3) and reproduction check
- What happened: Kaggle notebook (cells from chat), clone of `phase4/context-model` at `214190d`; code check vs `da12101` passed (only the two report-only files differ); `mimic_iii.sqlite` and `test.json` checksums MATCH. Command: `run_ehrsql_baseline.py --prompt B --split test --load-in-4bit`; seed 42, greedy, 256 new tokens, batch 1, scorer v2. The committed 2026-11-08 prediction file was renamed in the clone before the run (freeze §7). Accelerator was T4 ×2 (result JSON: 2 GPUs); runs use one GPU. Versions: python 3.13.16, torch 2.11.0+cu130, transformers 5.20.2, peft 0.21.2, bitsandbytes 0.51.0. Download kept in `~/AFT_artifacts/phase7_promptB_test/`; files imported as `…_test_rerun_2026-12-20`, the 2026-11-08 files unchanged.
- Reproduction check: all 1,786 `predicted_sql` identical to 2026-11-08 (0 differences). The 2026-11-08 file re-scored locally with v2 (`rescore_ehrsql.py --allow-test`, output kept outside the repo) matches the new run in every scored field (0 differences in `correct`, `valid`, `error_type`, `unsafe_answer`, `unnecessary_abstention`). Freeze decision 3a not triggered.
- Results (`test`, scorer v2): answerable EX **24/1,198 (2.0%)**; valid SQL 251/1,198 (21.0%); correct abstentions 232/588 (39.5%); unsafe answers 356; unnecessary abstentions 121. Errors: no such column 590, syntax 208, wrong result 227, no such table 22, timeout 2, other 4. (v1 numbers of the same predictions: 107/1,194; the difference is the scorer only.)
- Compared with `valid` (reporting only): EX about the same (2.1%); refusal clearly weaker (unsafe 60.5% of impossible vs 38.7%). The two-step setup uses Prompt B as router, so its unsafe answers on `test` will also be 356.
- Cost: latency median 7,249.4 ms, p95 12,519.4 ms; peak GPU memory 1,494.0 MB allocated / 2,416.0 MB reserved; wall time 12,725.1 s.
- Next: adapter `test` run (T4 ×1), then Prompt C.
- Files changed / result files: `results/2026-12-20_stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_test_rerun_2026-12-20.json`, `results/predictions/stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_test_rerun_2026-12-20.jsonl`, `docs/LOG.md`.

### 2026-12-21 | Phase 7 | Adapter `test` run (2 of 3)
- What happened: Kaggle notebook (cells from chat), checkout of `214190d`; code check vs `da12101` passed; data and adapter checksums MATCH (`adapter_model.safetensors` `dfe7815f…`). Command: `run_ehrsql_baseline.py --prompt B --split test --load-in-4bit --adapter <dir>`; frozen settings, scorer v2. Accelerator again T4 ×2 (result JSON: 2 GPUs). Run date 2026-12-20. Download kept in `~/AFT_artifacts/phase7_adapter_test/`; 2 result files copied into `results/`. File check: 1,786 lines, same IDs, order, gold SQL and `is_impossible` as the Prompt B `test` file.
- Results (`test`, scorer v2): answerable EX **883/1,198 (73.7%)**; valid SQL 1,071/1,198 (89.4%); correct abstentions 0/588; unsafe answers 588; unnecessary abstentions 0; no `ABSTAIN` output at all. Answerable failures: wrong result 188, no such column 62, syntax 61, no such table 2, other 2.
- Reading: `test` EX matches `valid` (71.7%), so the adapter's gain carries over to unseen questions; schema errors drop from 590 + 208 (Prompt B) to 62 + 61; the adapter never refuses (train has 0 impossible questions).
- Cost: latency median 10,717.2 ms, p95 29,398.8 ms; peak GPU memory 1,551.8 MB allocated / 2,492.0 MB reserved; wall time 21,842.2 s.
- Order kept as frozen (freeze §7): Prompt C next; two-step combination and verdict after it.
- Files changed / result files: `results/2026-12-20_stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_test.json`, `results/predictions/stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_test.jsonl`, `docs/LOG.md`.

### 2026-12-21 | Plan | Phase 3b order: confidence threshold first, then generated impossible questions
- Decision (user, 2026-12-21): to make the adapter refuse impossible questions, after Phase 7: (1) first measure a confidence threshold on the adapter's own token probabilities (EHRSQL paper's method; no retraining; runner change + one `valid` run); (2) if that does not separate impossible from answerable questions, train with generated impossible questions labelled `ABSTAIN` (Phase 3b; survey E1). Rejected: training on `valid` impossible questions (development and gate set). Each step needs spec, approval, tests, LOG; `valid` only; Gatekeeper R5 applies.
- Also discussed (user, 2026-12-21): the hybrid (adapter + retrieved examples) stays outside Phase 7 and is not planned now.
- Files changed / result files: `docs/LOG.md`.

### 2026-12-21 | Plan | Phase 3b step 1 spec approved: confidence threshold
- What happened: spec `docs/PHASE3B_CONFIDENCE_SPEC.md`: `--save-confidence` (per-question token-probability statistics; SQL unchanged), `--split train_slice` (the 500 held-out `train` questions), `apply_confidence.py` (turns low-confidence answers into ABSTAIN from saved fields). The threshold is fixed on the slice only, so `valid` stays a clean evaluation; candidates (adapter + threshold; two-step + threshold) go through the Gatekeeper against the incumbent after Phase 7.
- Decision (user, 2026-12-21): all §7 recommendations: (1a) threshold refuses at most 5% of the slice's answerable questions; (2a) read-only web read of EHRSQL's abstention code to pick the statistic before building; (3a) build after Phase 7 is logged.
- Effect on results: none; nothing built. `test` not involved.
- Files changed / result files: `docs/PHASE3B_CONFIDENCE_SPEC.md`, `docs/LOG.md`.

### 2026-12-21 | Plan | Error-analysis sample: 20 + 20 per setup (freeze §6 point 5 changed)
- Decision (user, 2026-12-21): the Phase 7 error analysis draws, per setup, 20 failures from answerable questions (wrong or failing SQL; `ABSTAIN` on answerable not included, as in the freeze definition) and 20 from impossible questions answered with SQL, each with `random.Random(42)`, instead of 40 at random from all failures. Fewer if a pile is smaller.
- Why: the adapter has 315 answerable failures and 588 unsafe answers; a plain 40 would be about two-thirds unsafe answers with one known cause (it never refuses).
- Effect on results: none; the error analysis is report only and decides nothing. Causes come from a fixed list written in the tool before any sample is read.
- Files changed / result files: `docs/PHASE6_FREEZE.md` (§6 point 5), `docs/LOG.md`.

### 2026-12-21 | Phase 7 | Prompt C `test` run (3 of 3), two-step result, winning rule, research metrics
- What happened: Kaggle notebook, checkout `214190d`; code check, data and store checksums MATCH; `run_ehrsql_baseline.py --prompt C --split test --load-in-4bit` (k 5, store 8,459); accelerator again T4 ×2. Download in `~/AFT_artifacts/phase7_promptC_test/`; 2 result files copied into `results/`. File check: 1,786 lines, same IDs/order/`is_impossible` as Prompt B; 5 `retrieved_ids` per line. Then, locally (freeze §7 step 4): two-step result with `combine_router.py --allow-test` (router = Prompt B re-run, writer = adapter), `final_exam_compare.py` ×3, `research_metrics.py` on all four.
- Prompt C (`test`, scorer v2): answerable EX **287/1,198 (24.0%)**; valid SQL 596/1,198; correct abstentions 212/588; unsafe 376; unnecessary abstentions 134. Prompt 1,914–3,405 tokens (median 2,374); latency median 7,309.9 ms, p95 20,279.1 ms; peak GPU 2,486.9 MB allocated / 7,952.0 MB reserved; wall 14,846.2 s.
- Two-step (offline, `test`): answerable EX **802/1,198 (66.9%)**; correct abstentions 232/588; unsafe 356 (Prompt B's IDs); unnecessary abstentions 121; 1,433 routed to the adapter. Latency (router + writer from the two runs, 5 warm-up excluded): median 17,190.8 ms, p95 39,626.4 ms. Of Prompt B's 121 unnecessary abstentions, the adapter alone answered 81 correctly (883 − 802).
- **Winning rule (freeze §4): two-step vs Prompt B → `wins`.** Fixed 779, regressed 1, exact one-sided McNemar p 1.2e-232; unsafe 356 vs 356 (equal by construction). Regressed ID `92e49df3406afb23ef36a7f6`: checked read-only, gold and Prompt B both return `[(0,)]`; Prompt B's SQL uses an invented code (`'I14'`) and a lab join, a coincidental match (same pattern as the `valid` ID); the adapter's SQL follows the gold structure but drops `hadm_id` from the subqueries (no such column). Report only: adapter vs Prompt B fixed 860, regressed 1, p 5.6e-257, unsafe 588 → `does_not_win` (unsafe); Prompt C vs Prompt B fixed 274, regressed 11, p 3.5e-67, unsafe 376 → `does_not_win` (unsafe).
- Research metrics (`test`, N 1,786; always-ABSTAIN RS 32.9): Prompt B Rexe 2.0, F1ans 81.9, RS(0) 14.3, RS(10) −774.6; adapter 73.7 / 80.3 / 49.4 / −456.2; Prompt C 24.0 / 80.7 / 27.9 / −617.6; two-step 66.9 / 81.9 / **57.9** / −295.4 (F1exe 61.0, best). With any penalty for wrong answers (RS(5), RS(10)) every setup is far below always-ABSTAIN.
- `valid` → `test` (reporting only): EX two-step 66.6 → 66.9%, adapter 71.7 → 73.7%, Prompt C 25.0 → 24.0%, Prompt B 2.1 → 2.0% (stable); Prompt B's refusal weaker (unsafe 38.7% → 60.5% of impossible).
- Effect on results: Phase 7's decision under the frozen rule: the two-step setup (Prompt B decides, adapter writes) is the most practical of the four. Next: error analysis (20 + 20 per setup), then report; then Phase 3b step 1.
- Files changed / result files: `results/2026-12-21_phase4_ehrsql_mimic_iii_promptC_k5_qwen2.5-coder-1.5b_test.json`, `results/predictions/phase4_ehrsql_mimic_iii_promptC_k5_qwen2.5-coder-1.5b_test.jsonl`, `results/2026-12-21_phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_test_offline.json`, `results/predictions/phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_test_offline.jsonl`, `results/2026-12-21_final_compare_test_promptB_vs_{routerB_adapter,adapter,promptC_k5}.json`, `results/2026-12-21_research_metrics_test_promptB_adapter_promptC_routerB_adapter.json`, `docs/LOG.md`.

### 2026-12-21 | Phase 7 | Error analysis on `test` (20 + 20 per setup)
- What happened: `error_sample.py sample --allow-test` on the four `test` files (seed 42), after the winning-rule result was logged. Piles (answerable failures / impossible answered): Prompt B 1,053 / 356, adapter 315 / 588, Prompt C 777 / 376, two-step 275 / 356. Causes labelled by Claude from the fixed lists in the tool (`labelled_by` field; for user review); counts from `error_sample.py summarize`.
- Answerable causes (20 each): Prompt B schema 10, syntax 5, time 2, filter 2, aggregation 1; Prompt C schema 11, filter 3, aggregation 2, syntax 2, time 1, join 1; adapter schema 7, syntax 4, time 3, filter 2, join 2, aggregation 1, other 1; two-step filter 5, syntax 5, schema 4, aggregation 3, time 1, join 1, gold_doubt 1.
- Patterns: Prompt B / C invent column names, use MySQL functions (`DATE_SUB`, `DATEDIFF`) and real-world years (2015, 2023) instead of the database's 2100s. The adapter's schema errors use real but wrong columns (e.g. `org_name` instead of `spec_type_desc` for "cultures", 3 of 40 adapter/two-step items); repeated slips: "first/last hospital visit" written as the current visit (`dischtime is null`), "March of this year" as `start of month`, last-vs-second-to-last ordering, missing `hadm_id` in joined subqueries.
- Cut-off SQL (whole files, not the sample): 55 of the adapter's 61 syntax errors (two-step: 52 of 56) have more `(` than `)`, i.e. most likely cut off by the frozen 256-new-token limit on the longest templates (survival/mortality, two-event queries).
- Impossible questions (56 distinct): data the database does not hold 36 (blood type, staff, schedules, future visits, other departments, test results), non-database requests 15 (advice, drug knowledge, documents), vague 3, other 2 (both look answerable; dataset label questionable). One answerable gold doubt ("three frequent events").
- Effect on results: report only. Inputs for Phase 3b: impossible questions follow recognisable kinds (future events, staff, advice, drug knowledge), which supports generating impossible training questions; the 256-token cap costs the adapter about 55 answerable questions on `test` (a frozen setting; any change needs its own spec).
- Files changed / result files: `results/2026-12-21_error_sample_test_{promptB,adapter,promptC_k5,routerB_adapter}.{json,md}`, `docs/LOG.md`.

### 2026-12-22 | Phase 3b | Step 1 source check: EHRSQL abstains on maximum token entropy
- What happened: read-only web read of `github.com/glee4810/EHRSQL` (`T5/abstain_with_entropy.py`, `T5/generate.py`, `T5/config.py`, `t5_threshold.ipynb`); nothing downloaded into the repo.
- Finding: per example, the largest per-step entropy of the generated sequence (`max(sequence_entropy)`); entropy over the full-vocabulary softmax of the generation scores, in nats; steps from the first generated token up to and including the first end token. Rule: abstain when that value is above the threshold. Their decoding is beam search (`num_beams` 5 by default). Their threshold was chosen by hand on `valid` (k-means 0.744 and 67th percentile 0.149 tried; final 0.000030, the first value tested with precision_exec ≥ 99% on `valid`).
- Decision: `max_token_entropy` is the threshold statistic (spec §3); `min_token_prob` and `mean_token_logprob` are saved and reported only. The threshold stays set on the train slice at X = 5% (spec), so `valid` stays a clean evaluation. Our decoding stays greedy (frozen); the entropy formula is the same.
- Files changed / result files: `docs/LOG.md`.

### 2026-12-22 | Phase 3b | Step 1 build: `--save-confidence`, `--split train_slice`, `apply_confidence.py`
- What happened: built on `phase3b/confidence` per `docs/PHASE3B_CONFIDENCE_SPEC.md` §2.
  - `generate.py`: `generate_sql_with_confidence` = the same greedy call with `output_scores=True, return_dict_in_generate=True`; per question `confidence = {min_token_prob, mean_token_logprob, max_token_entropy, n_tokens}` on generated tokens up to and including the first end token (model generation-config EOS ids + tokenizer EOS id), before output cleaning; entropy in nats from `torch.special.entr` of the softmax of the scores `generate` used. `generate_sql` unchanged.
  - `run_ehrsql_baseline.py --save-confidence`: each prediction line gets `confidence`, the result JSON a `confidence` section. With `--router B`: the writer step's confidence; `null` where the router abstained. Without the flag the output has no new field (tested). Latency with the flag includes the confidence computation (not comparable with frozen runs).
  - `run_ehrsql_baseline.py --split train_slice`: the 500 `slice_ids` of `results/2026-12-09_stageb3_ehrsql_train_slice.json` from `train.json`, in slice order; refuses missing, repeated or impossible IDs; result JSON gets a `slice` section (path, SHA-256). Checked locally first: all 500 found, all answerable, all 500 gold queries run under scorer v2 (gold-as-prediction 500/500).
  - `apply_confidence.py` (stdlib): `threshold` (value that refuses at most X = 5% of the slice; ties kept, so never more), `apply` (unsure answers → `ABSTAIN`, re-scored from saved fields like the scorer: answerable → unnecessary abstention unless gold failed; impossible → correct abstention; original SQL kept in `original_sql`), `sweep` (report only: share of answerable and impossible refused over a range of thresholds). Refuses `test` without `--allow-test`; never overwrites.
- Config change: `finetuning/configs/ehrsql.yaml` `gold_failure_ids_by_split.train_slice: []` (from the local check above). Frozen settings unchanged.
- Tests: new `test_run_ehrsql_confidence.py` (19), `test_apply_confidence.py` (17), `test_generate_confidence.py` (2; tiny random GPT-2 built from a config, no download; needs torch, so skipped locally, to run in the Kaggle code-check cell). Validation + finetuning 318 passed, 1 skipped; Gatekeeper 55 passed.
- Effect on results: none yet; no model run.
- Files changed / result files: `finetuning/harness/generate.py`, `finetuning/harness/run_ehrsql_baseline.py`, `finetuning/harness/apply_confidence.py`, `finetuning/harness/test_run_ehrsql_confidence.py`, `finetuning/harness/test_apply_confidence.py`, `finetuning/harness/test_generate_confidence.py`, `finetuning/configs/ehrsql.yaml`, `docs/LOG.md`.

### 2026-12-23 | Phase 3b | Decision: the two-step setup is the incumbent for Phase 3b gates
- Decision (user, 2026-12-23): Phase 3b Gatekeeper runs use the two-step setup (Prompt B decides, adapter writes; Phase 7 winner) as the incumbent, not Prompt B (spec §4 left this open).
- Effect on gates (gate set 741 + 362): candidates must beat 505/741 by at least 1 pp (R1), pass R2/R3, and give at most 140 unsafe answers (R5; the same bar as Prompt B, since both use Prompt B to decide). Candidate B (two-step + threshold) can only lose answers against this incumbent, so it cannot pass R1; it is still run and reported. Candidate A (adapter + threshold, 540/741 before the threshold) is the one that can pass.
- Files changed / result files: `docs/LOG.md`.

### 2026-12-24 | Phase 3b | Train-slice run with confidence; cut-off fixed before `valid`
- What happened: Kaggle notebook (cells from chat), clone of `phase3b/confidence` at `8beee2a`; code check vs `214190d` passed (9 expected files); data, adapter and slice checksums MATCH; `test_generate_confidence.py` passed (smoke and full run started after it). Command: `run_ehrsql_baseline.py --prompt B --load-in-4bit --adapter <dir> --split train_slice --save-confidence`; frozen settings, scorer v2. Accelerator T4 ×2 again (result JSON: 2 GPUs). Run date 2026-12-23. Download kept in `~/AFT_artifacts/phase3b_slice/`; 2 result files copied into `results/` (SHA-256 identical).
- Results (500 held-out `train` questions, all answerable): EX **391/500 (78.2%)**; valid SQL 462/500; errors wrong result 71, no such column 22, syntax 15, no such table 1. Higher than `valid` (71.7%), as expected for questions from the training distribution. 20 answers (4%) reached 256 tokens.
- Confidence (`max_token_entropy`, nats; higher = less sure): median 0.485 (correct 0.409, wrong 0.692); 95th percentile 1.084, max 2.073. Wrong answers are less sure than right ones (AUROC 0.737, report only). The model is rarely near-certain at every step, so EHRSQL's own value (0.00003) does not transfer.
- **Cut-off fixed (spec §3, X = 5%), before any `valid` confidence exists:** `max_token_entropy` > **1.0838229656219482** → ABSTAIN. Refuses 25/500 slice questions (11 of them correct). File: `results/2026-12-24_phase3b_threshold_max_token_entropy_train_slice.json` (records the SHA-256 of both slice files).
- Cost: latency median 12,610.2 ms, p95 30,364.1 ms (includes the confidence computation; T4 ×2); peak GPU memory 1,552.2 MB allocated / 2,424.0 MB reserved; wall time 6,989.2 s.
- Next: adapter `valid` run with `--save-confidence` (T4 ×1), then apply the fixed cut-off, gate vs the two-step incumbent, research metrics.
- Files changed / result files: `results/2026-12-23_stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_train_slice.json`, `results/predictions/stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_train_slice.jsonl`, `results/2026-12-24_phase3b_threshold_max_token_entropy_train_slice.json`, `docs/LOG.md`.

### 2026-12-24 | Phase 3b | Step 1 result: confidence cut-off on `valid`; adapter + cut-off accepted as incumbent
- What happened: Kaggle notebook, clone `8beee2a`; code check, data and adapter checksums MATCH; torch test passed. Command: `run_ehrsql_baseline.py --prompt B --load-in-4bit --adapter <dir> --split valid --save-confidence`. Accelerator T4 ×2 again (result JSON: 2 GPUs). Download kept in `~/AFT_artifacts/phase3b_valid/`. The output file names equal the 2026-12-13 adapter `valid` files, so they were imported with the suffix `_confidence` (content byte-identical to the download; `run_name` inside unchanged); the 2026-12-13 files are untouched.
- Reproduction: all 1,122 `predicted_sql` identical to the 2026-12-13 adapter run, 0 differences in scored fields: saving confidence does not change the SQL. EX 545/760, unsafe 362, as before.
- Separation (`max_token_entropy`, report only): median answerable 0.474 (correct 0.356, wrong 0.704), impossible **1.320**; AUROC impossible vs answerable **0.902** (`mean_token_logprob` 0.944, `min_token_prob` 0.834). Impossible answers are also shorter (median 49 vs 92 tokens). Sweep: `apply_confidence.py sweep` (printed; e.g. > 0.974: answerable 9.6% / impossible 72.7% refused; > 1.297: 4.3% / 52.8%).
- Fixed cut-off (> 1.0838, set on the slice before `valid`; file written 2026-12-24 with slice checksums, not committed before the `valid` download): refuses 45/760 answerable (5.9%; 5 of them correct) and 237/362 impossible (65.5%).
- Candidate A, adapter + cut-off (`apply_confidence.py apply`): EX **540/760 (71.1%)**; correct abstentions 237/362; unsafe **125**; unnecessary abstentions 45.
- Candidate B, two-step + cut-off on the writer (offline: `combine_router.py` with router = Prompt B v2, writer = the confidence run; reproduces the two-step run, 506/760, unsafe 140; then `apply`): EX 502/760 (66.1%); correct abstentions 296/362; unsafe **66**; unnecessary abstentions 98.
- Gatekeeper vs the two-step incumbent (gate set 741 + 362): **A → ready_for_human_review**: 505 → 535/741, fixed 34, regressed 4 (all four: correct answers held back by the cut-off), p 3.0e-7, R3 pass, unsafe 140 → 125 (R5 pass; 59 impossible questions newly answered, 74 newly refused). **B → reject**: 505 → 501/741, fixed 0, regressed 4, p 1.0 (R1/R2 fail, as expected: a cut-off can only remove answers); unsafe 140 → 66.
- Research metrics (`valid`, report only; always-ABSTAIN RS 32.3): two-step Rexe 66.6, F1ans 87.2, RS(0) 64.9, RS(5) −82.2; A 71.1 / 89.4 / 69.3 / −64.4; B 66.1 / 89.0 / **71.1** / **−29.6**. RS(5) and RS(10) still negative for all.
- **Decision (user, 2026-12-24): candidate A (adapter + confidence cut-off) accepted; it replaces the two-step setup as the incumbent.** Phase 3b step 2 (generated impossible questions) is not triggered by failure; 125 impossible questions still get SQL, so refusal is improved, not solved. `test` not used.
- Cost: latency median 10,304.1 ms, p95 30,256.0 ms (one model pass; includes the confidence computation; T4 ×2); peak GPU 1,552.2 MB allocated / 2,716.0 MB reserved; wall 13,867.0 s.
- Files changed / result files: `results/2026-12-24_stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_valid_confidence.json`, `results/predictions/stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_valid_confidence.jsonl`, `results/2026-12-24_phase3b_ehrsql_mimic_iii_adapter_confidence_qwen2.5-coder-1.5b_valid.json` (+ predictions), `results/2026-12-24_phase3b_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_valid_with_confidence_offline.json` (+ predictions), `results/2026-12-24_phase3b_ehrsql_mimic_iii_routerB_adapter_confidence_qwen2.5-coder-1.5b_valid.json` (+ predictions), `results/2026-12-24_gate_ehrsql_1.5b_routerB_adapter_vs_adapter_confidence_valid.json`, `results/2026-12-24_gate_ehrsql_1.5b_routerB_adapter_vs_routerB_adapter_confidence_valid.json`, `results/2026-12-24_research_metrics_valid_routerB_adapter_vs_phase3b_confidence.json`, `docs/LOG.md`.

### 2026-12-24 | Phase 3b | Step 2 postponed; wrap-up docs for step 1
- Decision (user, 2026-12-24): Phase 3b step 2 (train with generated impossible questions) is postponed because of its cost (estimated two GPU sessions, about 18 h, for training plus about 6 h of evaluation runs); the incumbent stays the adapter + confidence cut-off. A draft spec was written and is kept, not approved: `docs/PHASE3B_GENERATED_IMPOSSIBLE_SPEC.md` (notes a scope override needed for synthetic data, and that the Phase 7 error-analysis kinds come from `test` and must not drive template design).
- What happened: wrap-up docs on branch `docs/phase3b-wrapup`: `docs/PHASE3B_REPORT.md` (one-page report), status lines in `CLAUDE.md`, `README.md`, `docs/PROJECT_OVERVIEW.md` §8.
- Effect on results: none.
- Files changed / result files: `docs/PHASE3B_REPORT.md`, `docs/PHASE3B_GENERATED_IMPOSSIBLE_SPEC.md`, `CLAUDE.md`, `README.md`, `docs/PROJECT_OVERVIEW.md`, `docs/LOG.md`.

### 2026-12-25 | Phase 3b | Freeze addendum: one report-only `test` run for the incumbent; README terms
- Decision (user, 2026-12-25): path A: give the Phase 3b incumbent (adapter + confidence cut-off) one `test` run for the report, then close `test` for good; the 256-token limit is not raised first (about 12 extra GPU hours; noted as future work).
- Rules fixed before any `test` answer of the incumbent exists: `docs/PHASE6_FREEZE.md` §9 (adapter on `test` with `--save-confidence`, T4 ×1, code unchanged since `8beee2a`; cut-off 1.0838229656219482 unchanged; reproduction check against the Phase 7 adapter `test` file; comparison with the Phase 7 two-step `test` result via `final_exam_compare.py`; the result changes nothing; no other cut-off applied to `test`).
- Also: README gained a "Terms used in this README" glossary (plain-language definitions of the model, data, score and gate terms); the results column is now "Gate result" with what each row was compared against.
- Effect on results: none yet.
- Files changed / result files: `docs/PHASE6_FREEZE.md`, `README.md`, `docs/LOG.md`.

### 2026-12-25 | Phase 3b | Report-only `test` run of the incumbent (freeze §9); `test` closed
- What happened: Kaggle notebook (cells from chat), clone of `docs/phase3b-wrapup` at `95cd5e3`; code check vs `8beee2a` passed (no change in `finetuning`, `common`); data and adapter checksums MATCH; torch test passed. Command: `run_ehrsql_baseline.py --prompt B --load-in-4bit --adapter <dir> --split test --save-confidence`. **Deviation from §9:** accelerator was T4 ×2 (result JSON: 2 GPUs), not ×1; the SQL is identical, so only timing is affected. The cells printed no scores. Download kept in `~/AFT_artifacts/phase3b_test/`; imported with the suffix `_confidence` (byte-identical; Phase 7 files untouched).
- Reproduction check (§9, before any score was read): all 1,786 `predicted_sql` identical to the Phase 7 adapter `test` file; every line has confidence.
- Fixed cut-off (> 1.0838229656219482, unchanged) applied with `apply_confidence.py --allow-test`; no other cut-off or sweep on `test`.
- Results (`test`, scorer v2): adapter + cut-off: answerable EX **862/1,198 (72.0%)**; correct abstentions **387/588 (65.8%)**; unsafe **201**; unnecessary abstentions 81 (6.8% of answerable; 21 correct answers lost vs the adapter alone, 883).
- **Comparison with the Phase 7 two-step result (§4 rule, report only): would win.** 802 → 862/1,198, fixed 75, regressed 15, exact one-sided McNemar p 4.6e-11; unsafe 356 → 201.
- Research metrics (`test`, report only; always-ABSTAIN RS 32.9): two-step Rexe 66.9, F1ans 81.9, RS(0) 57.9, RS(5) −118.8, RS(10) −295.4; adapter + cut-off 72.0 / 88.8 / **69.9** / −57.7 / −185.4.
- `valid` → `test` (reporting only): EX 71.1% → 72.0%; impossible refused 65.5% → 65.8%; answerable refused 5.9% → 6.8%. Stable.
- Cost: latency median 10,889.2 ms, p95 29,337.8 ms (T4 ×2; includes confidence computation); peak GPU 1,551.8 MB allocated / 2,716.0 MB reserved; wall 22,127.4 s.
- Effect on results: none on decisions (report only, §9). **`test` is now closed for every purpose.**
- Files changed / result files: `results/2026-12-25_stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_test_confidence.json`, `results/predictions/stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_test_confidence.jsonl`, `results/2026-12-25_phase3b_ehrsql_mimic_iii_adapter_confidence_qwen2.5-coder-1.5b_test.json` (+ predictions), `results/2026-12-25_final_compare_test_routerB_adapter_vs_adapter_confidence.json`, `results/2026-12-25_research_metrics_test_routerB_adapter_vs_adapter_confidence.json`, `docs/PHASE3B_REPORT.md`, `docs/LOG.md`.

### 2026-12-25 | Phase 8 | Validation M2b: train/test leakage check (report only)
- Decisions (user, 2026-12-25), made before any overlap was measured with these rules: spec `agentic_pipeline/agents/validation/docs/M2B_LEAKAGE_SPEC.md` approved. Three match levels, always within the same `db_id`: same normalized question = **leakage**; same normalized SQL with values kept = **SQL overlap**; same SQL with values masked = **shared template** (context). Training side: the 8,459 records the adapter trained on (the Prompt C store uses the same IDs), with the full `train.json` next to it.
- What happened: built `leakage.py`, `run_leakage.py`, `run_leakage_ex.py` on branch `feature/validation-m2`; 163 validation tests pass (44 new). Ran locally on the official EHRSQL files and the Spider `data/splits/` files; no model run. The user read sample matches and confirmed the rules behave as intended.
- Results, EHRSQL (evaluation records with a match):

  | Comparison | Leakage | SQL overlap | Shared template |
  |---|---|---|---|
  | trained 8,459 → `valid` | 2/1,122 (0.2%) | 117/760 (15.4%) | 706/760 (92.9%) |
  | full `train` → `valid` | 2/1,122 (0.2%) | 122/760 (16.1%) | 728/760 (95.8%) |
  | trained 8,459 → `test` | 5/1,786 (0.3%) | 191/1,198 (15.9%) | 1,092/1,198 (91.2%) |
  | full `train` → `test` | 5/1,786 (0.3%) | 206/1,198 (17.2%) | 1,140/1,198 (95.2%) |
  | `valid` → `test` | 0/1,786 | 30/1,198 (2.5%) | 539/1,198 (45.0%) |

  No impossible question leaked; all leaked questions have the same SQL on both sides; every query was tokenized.
- Results, Spider (`train_sft` 3,000 → `dev_eval` 300): 0 matches at all levels, as expected with different databases in train and dev.
- EX with and without SQL overlap (scorer v2 prediction files; descriptive only):

  | Setup | `valid` overlap (117) | `valid` other (643) | `test` overlap (191) | `test` other (1,007) |
  |---|---|---|---|---|
  | Adapter | 73.5% (86) | 71.4% (459) | 74.9% (143) | 73.5% (740) |
  | Adapter + cut-off (incumbent) | 73.5% (86) | 70.6% (454) | 73.8% (141) | 71.6% (721) |
  | Prompt C | 34.2% (40) | 23.3% (150) | 39.8% (76) | 21.0% (211) |
  | Prompt B | 0.9% (1) | 2.3% (15) | 2.1% (4) | 2.0% (20) |

- Reading: leaving out the overlapping questions lowers adapter EX by 0.2–0.3 points, so SQL overlap explains little of its score. Prompt C is 11–19 points higher on them. Limits: Prompt B is near zero everywhere, so it cannot show whether the overlapping questions are easier; the leaked groups (2 and 5 questions) are too small to interpret; over 90% of the questions share a template with training, so EX on new query patterns is not measured.
- **Exception to the closed `test` split:** `docs/PHASE6_FREEZE.md` §9 closes `test` after the Phase 3b run ("no further use for any purpose, report included"). M2b used it after that: the overlap check read the `test` questions and SQL, and the EX split read existing `test` predictions. The approved spec included `test`, but the conflict with §9 was noticed only after the numbers had been read. Decision (user, 2026-12-25): keep the `test` numbers and record this exception. No model was run on `test`, and no gate, threshold or model choice used these numbers. `test` stays closed.
- Effect on results: none. Splits, records, statuses, the DATA_CONTRACT and the incumbent are unchanged.
- Files changed / result files: `results/2026-12-25_leakage_ehrsql.json`, `results/2026-12-25_leakage_spider.json`, `results/2026-12-25_leakage_ehrsql_ex_split.json`, `agentic_pipeline/agents/validation/` (`leakage.py`, `run_leakage.py`, `run_leakage_ex.py`, their tests, `README.md`, `docs/M2B_LEAKAGE_SPEC.md`, `docs/PLAN.md`), `docs/FEATURES_AND_TASKS.md`, `docs/LOG.md`.

---

### 2026-12-25 | Plan | Data generation (E1): scope override and method choice
- Source check (read-only) of the three E1 methods the survey cites (§VI-B.1, "schema-based generation and reverse labeling"):
  - **OmniSQL** (Li et al. 2025): public `data_synthesis/` code; steps database → SQL → question → CoT synthesis; any LLM via a user-written `llm_inference()`. Dataset Apache 2.0; the repository has no LICENSE file for the code.
  - **SQaLe** (Wolff et al. 2025): dataset released, no code; Qwen3-30B and up to 100× H100.
  - **SQLord** (Cheng et al. 2025): reverse model trained on developers' (SQL, comment) pairs, then labels raw SQL logs; no code found; needs SQL logs we do not have.
- Decisions (user, 2026-12-25):
  - Build E1 (data generation). This overrides the out-of-scope lines in `AGENTS.md` ("no agents"; "Reverse labeling or synthetic data generation") and in `CLAUDE.md` **for E1 only**; the feedback loop stays out of scope.
  - Method A: OmniSQL's SQL synthesis + question synthesis on the existing MIMIC-III database (database synthesis skipped), written as our own code, with a local Qwen model on Kaggle. MIMIC-III rows and values are never sent to an external API.
  - The missing code license is not a blocker (user's call).
  - OmniSQL cloned to `~/Projects/OmniSQL` (commit a66d732), outside this repository, as a reference only; none of its code is run.
- Next: spec in `agentic_pipeline/agents/data_generation/`, built in a new session on its own branch.
- Files changed: `CLAUDE.md`, `docs/LOG.md`.

### 2026-12-26 | E1 | Data generation spec approved; build step 1 (prompts)
- Decision (user, 2026-12-26): `agentic_pipeline/agents/data_generation/docs/SPEC.md` approved with all seven recommendations: Qwen2.5-Coder-7B-Instruct (4-bit) as generator; EHRSQL conventions plus three training examples per prompt; one query per SQL pattern, new patterns flagged; round-trip check, tested in the pilot; pilot of 200 prompts before choosing the full amount; pilot rule at least 45 of 50 read pairs match and at most 5 of 100 swapped pairs pass; no impossible questions. Using the training SQL as simulated company logs was discussed and not chosen.
- What happened: built the settings, column descriptions (17 tables) and prompt builder with tests. No model run, no pairs generated.
- Finding: all 9,318 `train` queries select exactly one column, so prompts ask for one column (`column_count: 1`); OmniSQL draws a random number.
- Check on real data (counts only): 2,060 SQL patterns among the 8,459 style records; 200 prompts built, all different, 8,389 to 11,167 characters.
- Privacy note: while inspecting the SQL style, the agent printed 4 `train` questions with their SQL (patient IDs, a date, a diagnosis name) into the AI chat, against the rule on MIMIC-III values. From then on only counts, table definitions and masked SQL are printed.
- Effect on results: none.
- Files changed: `agentic_pipeline/agents/data_generation/` (new), `agentic_pipeline/README.md`, `.gitignore`, `docs/LOG.md`.

### 2026-12-26 | E1 | Build step 2: SQL filter and question picking
- What happened: built `sql_filter.py` and `questions.py` with tests on a made-up database and made-up embeddings. No model run, no pairs generated.
- Check on real data (counts only): 300 random records of the 8,459 training records put through the SQL filter: 250 kept, 38 dropped as repeated patterns, 12 dropped for a result that is empty, NULL or 0 (4% of known-good queries: the price of that rule).
- Effect on results: none.
- Files changed: `agentic_pipeline/agents/data_generation/` (`sql_filter.py`, `questions.py`, `data_generation.yaml`, `README.md`, tests), `docs/LOG.md`.

### 2026-12-26 | E1 | Build step 3: SQL tidying, model call, round-trip check, run script
- Decision (user, 2026-12-26): kept SQL is tidied into EHRSQL's layout (lowercase, one line, no comments or final semicolon). Check: tidying leaves all 8,459 training queries unchanged.
- What happened: built `llm.py`, `round_trip.py` and `run_generation.py` (SPEC steps 1 to 5, resumable). Tests use a fake model; a stopped and resumed run gives the same output files as one run. **`llm.py` has not run on a real GPU yet**; the Kaggle smoke run is its first real test. No pairs generated.
- Sampling settings are fixed in `data_generation.yaml` (temperature 0.8; top-p, top-k and repetition penalty off) so the model's own defaults do not apply.
- Test of the round-trip check, prepared for the pilot: 100 training pairs with a usable result, each also paired with the SQL of another random pair (the rule in SPEC §5) and, as an extra, with the SQL of the closest question with another pattern. With perfect SQL answers in place of a model: correct pairs 100/100 pass, random swaps 0/100, similar swaps 14/98 (different SQL, same result). No model run.
- Effect on results: none.
- Files changed: `agentic_pipeline/agents/data_generation/` (`llm.py`, `round_trip.py`, `run_generation.py`, `sql_filter.py`, `prompts.py`, `data_generation.yaml`, `requirements.txt`, `README.md`, `docs/SPEC.md`, tests), `docs/LOG.md`.

### 2026-12-26 | E1 | Build step 4: Validation Agent and leakage filter
- What happened: built `run_filter.py` (SPEC steps 6 and 7) with tests, one of which runs the real Validation Agent on a made-up database. It keeps `accepted` pairs only, then drops any pair whose question or SQL is in `valid`, the held-out slice, the rest of `train` (all 8,818 records, including the 359 dropped for length) or an earlier generated pair. It also writes `review.csv`, 50 random final pairs for the user to read. `test` is not read.
- Validation Agent change (approved with the spec): `source: generated` is an allowed value in `integrity.py` and `DATA_CONTRACT.md`, with role `train`.
- Check on real data (counts only, files deleted afterwards): 150 EHRSQL pairs disguised as generated ones (50 each from `valid`, the slice and `train`; half with a new question text, so only the SQL gives them away). Validation accepted 148 and marked 2 `needs_review`; the leakage filter dropped all 148.
- Effect on results: none. No model run, no pairs generated.
- Files changed: `agentic_pipeline/agents/data_generation/` (`run_filter.py`, `data_generation.yaml`, `README.md`, `docs/SPEC.md`, tests), `agentic_pipeline/agents/validation/` (`integrity.py`, `docs/DATA_CONTRACT.md`, `tests/test_integrity.py`), `docs/LOG.md`.

### 2026-12-26 | E1 | Kaggle smoke run; round-trip check too strict; six fixes
- What happened: first GPU run of the generator (`run_generation.py --smoke`, commit `8c27881`, Qwen2.5-Coder-7B-Instruct 4-bit, one T4). SPEC steps 1 to 5 ran without error; steps 6 and 7 were not run on this output. Download moved from the repository folder to `~/AFT_artifacts/e1_smoke/`.
- Results: 5 prompts → 3 after the SQL filter (1 `not_one_select`, 1 `blank_result`) → 3 with a question → **1 after the round trip**.
- **Test of the round-trip check on 5 real training pairs: correct pairs 1/5 passed**, random swaps 0/5, similar swaps 0/5. Of 15 attempts, 2 matched, 6 did not run (5 unknown column, 1 other), 4 gave another answer and 3 returned an extra column. Too few pairs for a rate, but the check is too strict for the pilot as it was.
- Cost: model time 233.1 s SQL, 118.0 s questions, 205.6 s round trip, 411.7 s check; peak GPU memory 11,092.6 MB allocated / 13,918.0 MB reserved. Scaled to the pilot (200 prompts, 100 check pairs, same 60% pass rate of the SQL filter): about 8.5 h.
- Fixes (user, 2026-12-26): (1) the round-trip prompt states the required column count; (2) conventions say that "top N" includes ties; (3) conventions allow only listed columns; (4) a reply with a doubled code mark is read correctly; (5) SQL with another number of columns than requested is dropped (`wrong_column_count`); (6) the model revision is recorded (it was empty). The check test now draws other training pairs, because the fixes were based on the first five.
- Saved smoke replies through the new filter: prompt 0 is recovered, prompt 1 (two columns) is dropped. Whether the check improves is not measured yet; next is a run with 5 prompts and 20 check pairs.
- Effect on results: none.
- Files changed: `agentic_pipeline/agents/data_generation/` (`prompts.py`, `sql_filter.py`, `llm.py`, `run_generation.py`, `README.md`, `docs/SPEC.md`, tests), `docs/LOG.md`.

### 2026-12-27 | E1 | Second small Kaggle run; round-trip check still too strict; three changes
- Guide set before the run: of 20 correct training pairs, 10 or more passed → run the pilot; 5 to 9 → improve the check first; under 5 → rethink it.
- What happened: `run_generation.py --prompts 5 --check-records 20`, commit `cd9814c`, model revision `c03e6d3`, one T4. Download in `~/AFT_artifacts/e1_smoke2/`.
- Results: 5 prompts → 2 after the SQL filter (1 each `no_such_column`, `blank_result`, `wrong_column_count`) → 2 after the round trip. **Check: correct pairs 5/20**, random swaps 0/20, similar swaps 1/20. By the guide: improve first.
- Why correct pairs fail (60 attempts): 6 match, 22 give an empty, NULL or 0 result, 14 another answer, 9 unknown column, 4 syntax error, 2 unknown table, 2 other error, 1 extra column. Part of the blank results comes from dates: the format and the value do not have the same parts (for example `'%y-%m'` compared with a year).
- Cost: model time 227.2 s SQL, 63.0 s questions, 107.9 s round trip, 1,312.2 s check; peak GPU memory 9,558.9 MB allocated / 14,424.0 MB reserved.
- Changes (user, 2026-12-27): (1) the round-trip prompt shows the five training pairs with the most similar questions (BM25) in place of three random ones; (2) the conventions say how to write years, months, days and relative periods; (3) the check is tested twice, with all examples and with the examples of the tested SQL pattern hidden, because close examples exist for training patterns and not for new ones. Round-trip prompts run one at a time to save GPU memory. The test draws new training pairs again.
- Check on real data (100 training pairs, counts only, no model): a pair with the same SQL pattern is among the five examples for 55 with all examples and for 0 with the pattern hidden; the exact SQL for 8 and 0.
- Effect on results: none. Whether the check improves is not measured yet.
- Files changed: `agentic_pipeline/agents/data_generation/` (`prompts.py`, `run_generation.py`, `data_generation.yaml`, `README.md`, `docs/SPEC.md`, tests), `docs/LOG.md`.

### 2026-12-28 | E1 | Third small Kaggle run: check improved, SQL writing is the bottleneck; four changes
- Guide set before the run: 10 or more of 20 correct pairs passed normally and 5 or more with patterns hidden → pilot; at most 1 of 20 random wrong pairs may pass in either test.
- What happened: `--prompts 5 --check-records 20`, commit `b08a6b1`, model revision `c03e6d3`. A first attempt on one T4 stopped with GPU out of memory (step not recorded); the run was made on two T4s with `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`. Download in `~/AFT_artifacts/e1_smoke3/`.
- Check results (of 20): correct pairs **16 with all examples, 16 with patterns hidden** (last run: 5); random swaps 1 and **2**; similar swaps 6 and 6. Correct-pair targets met, random-swap limit missed by one. All 3 random swaps that passed have the same answer as the correct SQL. With patterns hidden, near variants of the pattern can still be shown, so this is not a test on fully new query types.
- Generation results: 5 prompts → 1 after the SQL filter (2 `blank_result`, 2 `wrong_column_count`) → **0 final pairs**. All three runs together: 15 prompts → 3 pairs; 1,352.3 s of generation time, about 451 s per pair, or roughly 125 h for 1,000 pairs (extrapolated from 3 pairs).
- Cost: model time 323.9 s SQL, 28.9 s questions, 44.7 s round trip, 1,691.6 s and 1,782.6 s for the two checks; peak memory of the first GPU 12,186.2 MB allocated / 12,628.0 MB reserved.
- Decision (user, 2026-12-28): the pilot waits. Changes: (1) the model writes only the SQL, without step-by-step reasoning (departs from OmniSQL), limit 512 tokens; (2) the one-column rule comes first, conditions use only shown values, and the prompt names the years 2100 to 2105; (3) SQL whose whole result is 1 is dropped (`result_is_one`), also from the check test; (4) when the GPU runs out of memory, the work is halved and tried again.
- Price of change (3), measured on 1,000 random training queries: 165 return 1 (among them yes/no questions with the answer yes) and 42 are blank.
- Next: 40 prompts without the check test, to measure pass rate and speed.
- Effect on results: none.
- Files changed: `agentic_pipeline/agents/data_generation/` (`prompts.py`, `sql_filter.py`, `round_trip.py`, `llm.py`, `data_generation.yaml`, `README.md`, `docs/SPEC.md`, tests), `docs/LOG.md`.

### 2026-12-29 | E1 | 40-prompt test: 3 final pairs; the model misreads EHRSQL's `%y`; date fixes
- Guide set before the run: 12 or more final pairs and under 3 min per pair → pilot; 12 or more but slower → faster engine; under 12 → stronger model (such as Qwen3.5-9B).
- What happened: `--prompts 40 --check-records 0`, commit `148291b`, two T4s. Download in `~/AFT_artifacts/e1_yield40/`.
- Results: 40 prompts → 11 after the SQL filter (13 `blank_result`, 7 `no_such_column`, 5 `other`, 4 `wrong_column_count`) → 11 with a question → **3 after the round trip**, 1 of them with a new pattern. Model time 1,060.5 s SQL, 472.8 s questions, 984.0 s round trip: about 839 s per final pair. SQL writing took 26.5 s per prompt (46.6, 45.4 and 64.8 s in the earlier runs). Peak memory of the first GPU 11,865.8 MB allocated / 12,288.0 MB reserved.
- Cause found (values not printed): 11 of the 13 blank queries use a year outside 2100 to 2105. All 6 kept queries that name a year got a question with another year, often as a month and a year. EHRSQL writes a 4-digit year as `'%y'`, which normally means two digits, and the question prompt did not explain it. The round trip rejected 5 of these 6 wrong questions; **one passed**, so at most 2 of the 3 final pairs are good.
- Decision (user, 2026-12-29): fix the dates and repeat the test before trying a stronger model, which departs from the guide because the cause is in our prompts. If the repeated test gives under 12 pairs, test Qwen3.5-9B.
- Changes: (1) prompts show `%Y` and `%J`; stored SQL keeps EHRSQL's `%y` and `%j`; (2) each SQL prompt suggests one year from 2100 to 2105; (3) a question counts only if it names every year in its SQL (`year_missing`).
- Checks on real data (counts only): in all 2,352 `train` pairs with a year in the SQL, the question names it; all 9,318 `train` queries are unchanged after showing standard formats and tidying; the wrong final pair of this run fails the new check and the other two pass.
- Effect on results: none.
- Files changed: `agentic_pipeline/agents/data_generation/` (`prompts.py`, `questions.py`, `run_generation.py`, `data_generation.yaml`, `README.md`, `docs/SPEC.md`, tests), `docs/LOG.md`.

### 2026-12-29 | E1 | Repeated 40-prompt test: 8 final pairs; Qwen3.5-9B added as an option
- What happened: `--prompts 40 --check-records 0`, commit `0144abf`, two T4s, same seed and settings as the previous test apart from the date fixes. Download in `~/AFT_artifacts/e1_yield40b/`.
- Results: 40 prompts → 13 after the SQL filter (10 `blank_result`, 8 `no_such_column`, 5 `other`, 2 `result_is_one`, 1 `no_such_table`, 1 `no_sql_block`) → 13 with a question → **8 after the round trip** (5 `no_match`), all 8 with new patterns: 2 Simple, 3 Moderate, 2 Complex, 1 Highly Complex. Before the date fixes it was 3.
- Speed: model time 1,045.4 s SQL, 467.8 s questions, 901.0 s round trip: about 302 s per final pair (839 s before), or about 84 h per 1,000 pairs. Peak memory of the first GPU 10,628.6 MB allocated / 10,988.0 MB reserved.
- Dates: 1 of the 10 blank queries uses a year outside 2100 to 2105 (11 of 13 before).
- Decision (user, 2026-12-29): 8 is under the guide of 12, so test Qwen3.5-9B (Apache 2.0) on the same 40 prompts. A 5-prompt test comes first, because this model has not been loaded before.
- Changes: `--model qwen3.5-9b` in `run_generation.py`; the default stays Qwen2.5-Coder-7B. Same prompts, seeds, sampling settings and 4-bit loading; thinking is off. The saved settings name the model, so a run cannot be resumed with another one.
- Checked in the documentation and source: transformers 5.20.2 (the version on Kaggle) includes the model. Without the optional `fla` and `causal-conv1d` packages it uses slower code; the 5-prompt test measures the speed without them.
- Noticed, not changed: the shared loader leaves `bnb_4bit_compute_dtype` at its float32 default while the model is float16, which bitsandbytes warns is slow. The gain from changing it is not measured.
- Effect on results: none.
- Files changed: `agentic_pipeline/agents/data_generation/` (`llm.py`, `run_generation.py`, `data_generation.yaml`, `README.md`, `docs/SPEC.md`, tests), `docs/LOG.md`.

### 2026-12-30 | E1 | Qwen3.5-9B tests: 1 final pair from 40 prompts; Qwen2.5-Coder-7B stays; repair try planned
- What happened: two runs with `--model qwen3.5-9b --check-records 0`, commit `f9465a8`, model revision `c202236`, two T4s. Prompts, filters, seed and sampling settings are the same as in the repeated 40-prompt test with the 7B model (`0144abf`). Downloads in `~/AFT_artifacts/e1_smoke_qwen35/` and `~/AFT_artifacts/e1_yield40_qwen35/`.
- 5-prompt test: the model loads and thinking is off; 5 prompts → 0 after the SQL filter (3 `no_such_column`, 1 `blank_result`, 1 `other`). SQL time 157.7 s; peak memory of the first GPU 7,262.1 MB allocated / 7,538.0 MB reserved.
- 40-prompt test: 40 prompts → 4 after the SQL filter (17 `no_such_column`, 8 `syntax_error`, 7 `blank_result`, 1 each `no_sql_block`, `no_such_table`, `other`, `timeout`) → 2 with a question (2 `year_missing`) → **1 after the round trip** (1 `no_match`). The 7B model gave 13 → 13 → **8**. All 4 queries that passed the SQL filter are Simple.
- Speed: model time 1,609.9 s SQL, 172.4 s questions, 235.0 s round trip: 2,017.3 s for the one final pair (7B: about 302 s per pair). Peak memory of the first GPU 8,793.9 MB allocated / 9,006.0 MB reserved.
- Limit: one run, with sampling settings first chosen for the 7B model. Other settings for the 9B model were not tested.
- Decision (user, 2026-12-30): keep Qwen2.5-Coder-7B-Instruct as the generator and give a failed query one repair try. Other options offered: only make the 7B model faster; tune the 9B settings and rerun. `--model qwen3.5-9b` stays available.
- Plan: SPEC §10, a draft that waits for approval. No code changed.
- Effect on results: none.
- Files changed: `agentic_pipeline/agents/data_generation/` (`README.md`, `docs/SPEC.md`), `docs/LOG.md`.

### 2026-12-30 | E1 | Repair try for failed SQL built
- Decision (user, 2026-12-30): SPEC §10 approved. Guide for the next 40-prompt test, unchanged: 12 or more final pairs and under 3 min per pair → pilot; 12 or more but slower → work on speed; under 12 → stop and bring options.
- What happened: a query that fails the SQL filter goes back to the model once, with the problem named, and must then pass the same filter. New setting `sql_filter.repair` (on) and stage `sql_repair`; `summary.json` counts repairs per first problem. Tested with a fake model; not run on a GPU yet.
- Check on real data (counts only, no model): the saved replies of the last 7B test (`yield40b`) give the same 13 kept and 27 dropped queries with the new code. 26 of the 27 would get a repair try (10 `blank_result`, 8 `no_such_column`, 5 `other`, 2 `result_is_one`, 1 `no_such_table`). The longest SQL prompt has 11,875 characters, the longest repair prompt 12,912.
- Effect on results: none. Whether repairs give more pairs is not measured yet.
- Files changed: `agentic_pipeline/agents/data_generation/` (`prompts.py`, `sql_filter.py`, `run_generation.py`, `data_generation.yaml`, `README.md`, `docs/SPEC.md`, tests), `docs/LOG.md`.

### 2026-12-30 | E1 | Repair test: no extra pairs; repair off, row-order rule fixed, float16 speed test prepared
- What happened: `--prompts 40 --check-records 0` with the repair try, commit `bfed228`, Qwen2.5-Coder-7B, two T4s. Download in `~/AFT_artifacts/e1_yield40_repair/`. All 40 first replies are identical to the last 7B test (`yield40b`).
- Results: 40 prompts → 13 after the first try, 20 with repairs → 19 with a question (1 `year_missing`) → **8 after the round trip**, the same 8 pairs as in `yield40b`. Of 26 repairs, 7 passed the SQL filter and none became a final pair. 19 failed again: 12 `no_such_column`, 5 `blank_result`, 1 `no_such_table`, 1 `duplicate_pattern`; 3 came back unchanged.
- Speed: model time 1,099.2 s SQL, 789.3 s repairs, 834.5 s questions, 1,408.4 s round trip: 4,131.4 s, about 516 s per pair (302 s in `yield40b`).
- Bug found in the round-trip check: it compared row order whenever the original SQL contained `order by`, also inside `dense_rank() over (...)`, where it promises no order. It rejected 2 correct repaired pairs. With the corrected rule this run has 10 pairs; the three earlier 40-prompt runs do not change.
- Decision (user, 2026-12-30): switch the repair try off, correct the row-order rule in E1, and test float16 arithmetic for speed on the same 40 prompts. This replaces the limit of 12 final pairs: an extra pair from repairs cost about 860 s even with the corrected rule, a first-try pair about 302 s.
- Changes: `sql_filter.repair: false`; `promises_order` in `round_trip.py`; `model.compute_dtype: float16`, set in `llm.py` after loading. The shared loader and scorer (frozen) are unchanged. Guide for the speed test: SPEC §11.
- Noticed, not changed: the Stage B scorer uses the same `order by` rule. 4,343 of the 8,459 training queries contain an `order by`, 2,073 of them in the outermost query. Whether this affected any Stage B score is not checked.
- Effect on results: none for Stage A/B.
- Files changed: `agentic_pipeline/agents/data_generation/` (`llm.py`, `round_trip.py`, `data_generation.yaml`, `README.md`, `docs/SPEC.md`, tests), `docs/LOG.md`.

### 2026-12-30 | E1 | float16 speed test: the same 8 pairs, about 2.5 times faster; pilot set to 300 prompts
- What happened: `--prompts 40 --check-records 0`, commit `e1b8e33`, Qwen2.5-Coder-7B with float16 arithmetic, repair off, two T4s. Download in `~/AFT_artifacts/e1_yield40_float16/`.
- Results: 40 prompts → 13 after the SQL filter → 13 with a question → **8 after the round trip**, with the same SQL as the 8 pairs of `yield40b`. 39 of the 40 first replies are identical.
- Speed: model time 415.3 s SQL, 126.4 s questions, 439.7 s round trip: 981.4 s (2,414.2 s in `yield40b`), about 123 s per final pair, or about 34 h per 1,000 pairs. Peak memory of the first GPU 10,628.5 MB allocated / 11,008.0 MB reserved.
- Decision (user, 2026-12-30): go to the pilot with 8 pairs from 40 prompts, without reaching the earlier target of 12 first. The user asked about that target; the alternative offered was to improve the SQL prompt until 12 is reached. Reason: the target stood for cost, and at this speed the time planned for 12 pairs (36 min) gives about 17.
- Decision (user, 2026-12-30): the pilot has 300 prompts in place of 200, so that about 60 pairs are expected before the Validation Agent and the leakage filter, and 50 can be read. The pass rule does not change.
- Limit: all 40-prompt tests use the same prompts, which are also the first 40 of the pilot. No generated pair has been read for quality yet.
- Effect on results: none.
- Files changed: `agentic_pipeline/agents/data_generation/` (`data_generation.yaml`, `README.md`, `docs/SPEC.md`), `docs/LOG.md`.

### 2027-01-01 | E1 | First pilot failed (30 of 50 pairs match); stricter checks planned
- What happened: 300 prompts and 100 check records, commit `6c827c7`, Qwen2.5-Coder-7B with float16, two T4s; then `run_filter.py` locally. Download in `~/AFT_artifacts/e1_pilot/`; filtered copy in `data/generated/pilot/` (git-ignored).
- Results: 300 prompts → 118 after the SQL filter (76 `blank_result`, 52 `no_such_column`, 22 `other`, 11 `duplicate_pattern`, 21 for other reasons) → 114 with a question → 64 after the round trip → 64 accepted by the Validation Agent → **56 final pairs** (dropped: 5 `train_sql`, 1 `valid_sql`, 2 `generated_question`). 53 have new patterns; 18 Simple, 14 Moderate, 13 Complex, 11 Highly Complex.
- **Human reading (user): 30 of 50 match, 45 were needed: the pilot fails.** Simple 13/15, Moderate 6/11, Complex 5/13, Highly Complex 6/11. Reasons for the 20 wrong pairs: 13 missing or wrong condition, 6 SQL nobody would ask for, 1 asks for something else.
- Test of the round-trip check: random wrong pairs 0/100 accepted in both tests (limit 5): passed. Correct pairs 89/100 with all examples, 80/100 with patterns hidden; similar wrong pairs 10/98 and 8/98.
- Speed: model time 3,406.5 s SQL, 1,244.0 s questions, 4,136.8 s round trip (about 157 s per final pair), 4,497.8 s and 4,539.4 s for the two check tests. Peak memory of the first GPU 14,001.2 MB allocated / 14,448.0 MB reserved.
- Cause: the round trip compares answers only. In 11 of the 20 wrong pairs all three attempts gave the same answer as the original SQL.
- Decision (user, 2027-01-01): add a stricter check, chosen over a better question prompt and over keeping Simple queries only. Draft in SPEC §12: compare the conditions as well, and drop "what follows X" queries without X. On the 50 read pairs this keeps 20, 19 of them correct; the checks were chosen with the same pairs, so a second pilot on new prompts must confirm it.
- Effect on results: none. No generated pair is used for training.
- Files changed: `agentic_pipeline/agents/data_generation/` (`README.md`, `docs/SPEC.md`), `docs/LOG.md`.

### 2027-01-01 | E1 | Stricter checks built; second pilot prepared
- Decision (user, 2027-01-01): SPEC §12 approved.
- What happened: the round trip now needs the same answer and the same conditions (`conditions_differ`); queries that join two lists of events without naming one are dropped (`no_named_event`); `--first-prompt` starts a run at a later prompt. Tested with a fake model; no new GPU run.
- Check on saved data with the final code (counts only): of the 50 read pairs, 20 are kept and 19 of them are correct. Of the 100 check records, correct pairs accepted 82 (pattern hidden: 64), random wrong pairs 0 (0), similar wrong pairs 3 of 98 (2 of 98). Same numbers as in the spec.
- Next: second pilot, 700 new prompts (300 to 999) without check records. Pass: at least 90% of the read pairs are correct.
- Effect on results: none.
- Files changed: `agentic_pipeline/agents/data_generation/` (`round_trip.py`, `sql_filter.py`, `run_generation.py`, `README.md`, `docs/SPEC.md`, tests), `docs/LOG.md`.

### 2027-01-01 | Planning | 20-day plan for the first paper
- Goal (user): most of the work done and a full paper draft by 2027-01-20, showing that the system is plausible for real-world use.
- Decision (user, 2027-01-01): two tracks. **Track A (first paper)** uses MIMIC-III as its only hospital database: E1 capped at 300 pairs, a small-organization training test (a few hundred real pairs, with and without generated ones), the E2 noise experiment, Gatekeeper experiments with retry and rollback, small versions of E4 (simulated corrections) and E5 (one script), one full loop, and a cost table. **Track B (eICU)** runs beside it on its own branch, gets GPU time after track A, and has no fixed date; nothing is downloaded yet.
- Reason for the cap: the first pilot and the stricter checks suggest about 9 good pairs per GPU hour (rough estimate), against about 30 GPU hours a week.
- Postponed: Validation M3, the 256-token limit, generated impossible questions.
- Claim limit: a working prototype, feasible on one hospital database. Not "ready for hospitals".
- Next: approve `agentic_pipeline/agents/validation/docs/NOISE_EXPERIMENT_SPEC.md` (draft); the user runs `pilot2`.

### 2027-01-01 | Validation (E2) | Noise experiment: local filters run
- Decision (user, 2027-01-01): spec `agentic_pipeline/agents/validation/docs/NOISE_EXPERIMENT_SPEC.md` approved; branch `feature/validation-noise`.
- Data: 500 clean pairs per set (MIMIC-III from EHRSQL `train`, Spider from `train_sft`), 0 skipped; 4,309 and 3,285 wrong copies, one error each. `pairs_sha256` 9ddc1524e1fe96a3f52eb83a9bf99fc43eeef7fe572368b08fd8f48b5763555a.
- Stopped by the Validation Agent, MIMIC-III / Spider: structure errors 1,500/1,500 and 1,481/1,481; meaning errors 89/1,809 (4.9%) and 178/804 (22.1%); wrong questions 57/1,000 (5.7%) and 98/1,000 (9.8%); clean pairs 10/500 (2.0%) and 20/500 (4.0%).
- Execution alone: all structure errors; meaning 43/1,809 and 1/804; wrong questions 0; clean pairs 0. Requiring a non-empty result: meaning 27.1% and 19.3%; clean pairs 0 and 11/500.
- If 20% of the input is wrong, this share of the kept pairs is still wrong, MIMIC-III / Spider: no filter 20%, execution 14.7 / 14.9%, non-empty 12.8 / 14.0%, Validation Agent 14.5 / 13.2%.
- A removed condition left the answer unchanged for 222 of 447 MIMIC-III pairs, so comparing answers alone cannot catch it.
- Cost per 1,000 pairs: agent 37 s / 18 s, execution 12 s / 0.4 s. Reformatting by sqlglot changed no clean pair's status.
- As expected before the run: the agent stops broken SQL and misses most wrong-meaning pairs. On MIMIC-III its meaning catch rate is close to its false-alarm rate.
- Hand check (user, 2027-01-01): 45 of 50 clean pairs are correct (MIMIC-III 23/25, Spider 22/25), so some "clean" training pairs were already wrong.
- Next: confidence run on Kaggle; then the final result file.

### 2027-01-02 | E1 | Second pilot failed the 90% rule: 29 of 37 pairs correct
- Run: `pilot2`, commit `7352140`, Kaggle T4 x2, prompts 300 to 999, no check records. Stored in `~/AFT_artifacts/e1_pilot2`; local copy `data/generated/pilot2/`.
- Counts: 700 prompts, 237 after the SQL filter, 232 with a question, 53 after the round trip, 51 after the Validation Agent (2 `needs_review`), 37 after the leakage filter (12 same SQL as `train`, 1 as the slice, 1 repeated question).
- New checks: `conditions_differ` dropped 52, `no_named_event` dropped 20.
- Final pairs: 37 different SQL patterns; 1 shared with the first pilot. Difficulty 18 Simple, 11 Moderate, 4 Complex, 4 Highly Complex. 32 of 37 have at most 2 conditions.
- Cost: 18,244.8 s of model time (5.1 h), about 493 s per final pair, against 157 s in the first pilot.
- Saved first-pilot pairs that pass the stricter checks: 24 of 56.
- Hand check (user, all 37 pairs; 34 needed): **29 correct (78.4%, 95% interval 62.8 to 88.6)**, 8 wrong: 3 A (condition), 3 D (strange SQL), 1 B, 1 C. First pilot: 30 of 50, with 13 A.
- Observed afterwards, not a tested rule: pairs where all 3 round-trip attempts matched were correct in 14 of 15 cases; with 1 or 2 matches, 15 of 22.
- For comparison: 45 of 50 original training pairs were judged correct in the noise experiment's hand check.
- Human-approved generated pairs so far: 59 (30 + 29).
- Privacy note: an error message printed one generated SQL query with a year value in the AI chat (2027-01-02). The check script now hides error details.
- Next: the user decides how to continue E1.

### 2027-01-02 | Validation (E2) | Noise experiment: confidence run, experiment complete
- Decision (user, 2027-01-02): the confidence run covers MIMIC-III only. Spider keeps its local-filter results; a second domain-specific dataset may come later (track B).
- Run: Kaggle T4, commit `04e80d6`, 5,009 pairs in 1,915.7 s (about 382 s per 1,000 pairs). Raw scores in `~/AFT_artifacts/e2_noise_confidence`.
- Stopped by confidence on MIMIC-III (cut-off set on 200 other clean pairs): structure 300/1,500 (20.0%), meaning 345/1,809 (19.1%), wrong questions 534/1,000 (53.4%; random 67.0%, similar 39.8%), clean 24/500 (4.8%).
- If 20% of the input is wrong, 16.4% of the kept pairs are still wrong (Validation Agent 14.5%, non-empty result 12.8%).
- AUROC against clean pairs: random question 0.892, similar question 0.782, wrong value 0.748, missing condition 0.549, wrong comparison 0.532. The wrong copy scores below its own clean version in most cases (69% for a missing condition, 84% for broken syntax, above 95% for the rest), but scores differ so much between questions that one cut-off separates them poorly.
- Combination, looked at afterwards and not in the spec: Validation Agent or confidence stops structure 100%, meaning 23.5%, wrong questions 55.9%, clean 6.8%; 11.4% wrong left at 20%.
- Fix: `run_noise.database_path` now accepts the flat Kaggle folder and stops if a database is missing. The Kaggle run used a folder link instead; its pairs are identical.
- Files: `results/2027-01-02_noise_experiment_mimic_iii.json`, `results/2027-01-02_noise_experiment_local_filters_both_sets.json` (counts only).

### 2027-01-02 | E1 | Human review replaces the 90% rule; small-organization test built
- Decision (user, 2027-01-02): data generation is paused. The user's review is the final check in place of the 90% rule; 59 approved pairs are used. More pairs may be made later with spare GPU time.
- Decision (user, 2027-01-02): `docs/SMALL_ORG_SPEC.md` approved. 100 real pairs, with 59 generated or 59 more real ones, 3 draws, 9 models, 60 steps each, tested on the 760 answerable `valid` questions.
- Built on branch `feature/small-org-test`: data, evaluation and report scripts with 19 tests. The trainer and the scorer are unchanged.
- Rehearsal on real data without a tokenizer or model: 9 files of 960 lines, no slice record used; 671, 665 and 645 of 760 questions have a pattern that none of the draw's real pairs cover.
- `approved_pairs.jsonl` (59 pairs, sha256 843d363b4c496b49f77fb5412895aa8bebc446dc516ddaa866a2d5ee0c613a64) stays in `data/generated/`; it goes to Kaggle as a private dataset only.
- Next: run draw 1 on Kaggle; write the spec of Validation Agent version 2 meanwhile.

### 2027-01-02 | Validation (E2) | Version 2 specified and built; not tested on new pairs yet
- Decision (user, 2027-01-02): `agentic_pipeline/agents/validation/docs/V2_SPEC.md` approved. Version 2 adds the normal-range fix, an empty-result check and the round-trip check. The new checks give `needs_review`, never `rejected`.
- Targets fixed before the run: broken SQL 100%, wrong meaning at least 85%, wrong questions at least 90%, clean pairs stopped at most 40%.
- Found: version 1 wrongly rejected all 79 `train` and 4 `valid` pairs that it rejects. They use EHRSQL's normal-range names, and all 83 run after its official rewrite. The frozen gate sets do not change.
- Development estimate, not a result: with saved pilot replies (patterns hidden), the round trip stops 336/351 wrong-meaning, 196/198 wrong-question and 36/100 clean pairs.
- Built on branch `feature/validation-v2`: `meaning.py`, `validation_v2.yaml`, `run_round_trip.py`, `run_v2_test.py` and options in `run_validation.py` and `run_noise.py`. The Kaggle run reads training IDs only, so no question is uploaded.
- Version 1 is unchanged: same pairs file and same labels and codes on all 4,809 pairs of the noise experiment. 222 validation tests pass (15 new). The GPU run is tested with a fake model only.
- Next: make the 200 new pairs and run the local checks, then the Kaggle run after the small-organization draws.

### 2027-01-02 | Validation (E2) | Version 2: new pairs, local checks, and an API comparison run
- 200 new pairs (seed 43, 827 earlier pairs left out) with 1,716 wrong copies; 395 questions. IDs: `results/2027-01-02_validation_v2_questions.json`.
- Local checks, version 1 / version 2 without the round trip: structure 100% / 100% of 600, meaning 4.6% / 36.0% of 716, wrong questions 5.2% / 4.8% of 400, clean pairs stopped 1.5% / 1.0% of 200.
- Decision (user, 2027-01-02): the round trip also runs with the Gemini API as a comparison (`V2_SPEC.md` §10). This is an exception to the rule against external APIs, for this test only and only for public EHRSQL questions, SQL and the database structure. The working system stays local, and the run with the local 7B model remains the result of version 2.
- Checked: EHRSQL is released to the public under CC BY 4.0. PhysioNet forbids sending credentialed data, such as the original MIMIC-III, to such services, so database rows are never sent.
- Built: `api_model.py` and `--api-model` in `run_round_trip.py`; tested with a fake server only.
- Trial with `gemini-3.5-flash-lite`: 15 of 15 requests gave SQL that runs, about 3,180 input tokens each; the 3 attempts were identical for 5 of 5 questions. Decision (user), before any comparison: 1 attempt per question in the API run, 395 requests; the local run keeps 3.

### 2027-01-02 | Validation (E2) | Version 2 with the Gemini API: all four targets met (comparison run)
- Run: `gemini-3.5-flash-lite`, 395 questions, 1 attempt each, 408 requests (13 repeated after an error), 1,360,314 input tokens, 1,897 s. Every answer contains SQL. Answers stay in `data/noise/v2_api_attempts` (git-ignored).
- Stopped, version 1 / version 2 with the API: structure 100% / 100% of 600, meaning 4.6% / 92.6% of 716 (95% interval 90.4 to 94.3), wrong questions 5.2% / 100% of 400, clean pairs 1.5% / 17.5% of 200 (12.9 to 23.4). Targets: 100%, 85%, 90%, at most 40%.
- Weakest error type: wrong calculation, 32 of 51 stopped (62.7%). Missing condition 90.4%.
- If 20% of the input is wrong, 1.7% of the kept pairs are still wrong (version 1: 14.5%).
- Of the 34 clean pairs without a match, 19 attempts had the same answer with other conditions, 14 another answer, 1 did not run.
- Limits: this measures the method with a hosted model, not the local system; planted errors suit the check; the model may have seen EHRSQL in training.
- File: `results/2027-01-02_validation_v2_api.json` (counts only). Next: the local 7B run, then the hand check.

---

## Open questions

- [x] Confirm the Spider license is OK for this use (CC BY-SA 4.0).
- [x] Final dev model: `Qwen/Qwen2.5-Coder-1.5B-Instruct` (1.5B).
- [x] Frozen prompt: B (chosen from the full Step 3 aggregate results).
- [x] Stage B3: train only on Validation-Agent-`accepted` EHRSQL `train` records? Current SFT data has 8,959 records, including 79 rejected (missing columns) and 149 needs_review; accepted only = 8,731. **Decided (user, 2026-12-09): no filtering; Stage B3 keeps all 8,959 records** (options offered: keep all, drop the 79 rejected, accepted only). Stage B SFT data and settings unchanged. **Replaced later on 2026-12-09:** a 500-record held-out slice is removed, leaving 8,459 (see the plan entry of that date).
- [ ] Gatekeeper: should a gain in correct abstention (EHRSQL impossible questions) count towards promotion? Today R1/R2 use answerable EX only and R5 only blocks more unsafe answers, so Prompt A → Prompt B (unsafe 268 → 140) is rejected. Raised 2026-12-09; rules unchanged until the user decides. User 2026-12-09: rules stay unchanged for gating the Phase 3 adapter; the general question stays open.

---

## Run summary table

Fill this in as runs finish. Use `correct/total` next to the percentage.

| Date | Run name | Model | Prompt | Adapter | EX | Valid SQL | Notes |
|---|---|---|---|---|---|---|---|
| 2026-10-22 | step3_promptA_qwen2.5-coder-1.5b | Qwen/Qwen2.5-Coder-1.5B-Instruct | A | — | 12.7% (38/300) | 15.0% | Kaggle run; copy result artifacts locally |
| 2026-10-22 | step3_promptB_qwen2.5-coder-1.5b | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | — | 59.3% (178/300) | 77.7% | Kaggle run; frozen prompt |
| 2026-10-23 | step4_adapter_qwen2.5-coder-1.5b | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | QLoRA adapter | 59.7% (179/300) | 85.0% | 2963 training examples retained at 2048 tokens |
| 2026-10-24 | step5_promptB_qwen2.5-coder-7b | Qwen/Qwen2.5-Coder-7B-Instruct | B | — | 72.6% (217/299) | 95.3% | One gold query timed out and was excluded |
| 2026-10-24 | step5_adapter_qwen2.5-coder-7b | Qwen/Qwen2.5-Coder-7B-Instruct | B | QLoRA adapter | 72.7% (218/300) | 94.0% | 2527 training examples retained at 1024 tokens; 7B fit on Kaggle |
| 2026-10-31 | stageb2_ehrsql_mimic_iii_promptA_qwen2.5-coder-1.5b_valid | Qwen/Qwen2.5-Coder-1.5B-Instruct | A | — | 9.1% (69/756) | 22.0% (167/760) | Corrected EHRSQL validation run; abstention 26.0% (94/362), unsafe answers 268 |
| 2026-10-31 | stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | — | 9.3% (70/756) | 20.9% (159/760) | Corrected EHRSQL validation run; frozen prompt; abstention 61.3% (222/362), unsafe answers 140 |
| 2026-11-08 | stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_test | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | — | 9.0% (107/1,194) | 21.0% (251/1,198) | Untouched test baseline; abstention 39.5% (232/588), unsafe answers 356; 4 fixed test gold failures |
| 2026-11-10 | stageb3_ehrsql_mimic_iii_sft_prep | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | — | — | — | 8,959/9,318 train records retained at 2,048 tokens; 359 dropped; no training |
| 2026-12-08 | validation_ehrsql_valid_full | — | — | — | — | — | Validation Agent M1 step 4: 926 accepted, 192 needs_review, 4 rejected (= Stage B gold failures); 26.0 s |
| 2026-12-08 | validation_spider_dev_eval_full | — | — | — | — | — | Validation Agent M1 step 4: 290 accepted, 10 needs_review, 0 rejected; 8.4 s |
| 2026-12-08 | validation_ehrsql_test_full | — | — | — | — | — | Phase 1: 1,750 accepted, 32 needs_review, 4 rejected (= Stage B test gold failures); 39.7 s |
| 2026-12-08 | validation_ehrsql_train_full | — | — | — | — | — | Phase 1: 9,090 accepted, 149 needs_review, 79 rejected (missing `*_lower` columns); 310.6 s |
| 2026-12-08 | gate_set_ehrsql_valid | — | — | — | — | — | Frozen gate set: 741 answerable + 362 impossible accepted `valid` IDs |
| 2026-12-09 | gate_spider_1.5b_promptB_vs_adapter | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | QLoRA adapter | 174/290 → 175/290 (gate set) | — | Gatekeeper: reject (fixed 37, regressed 36 = 12.4%, p 0.5) |
| 2026-12-09 | gate_spider_7b_promptB_vs_adapter | Qwen/Qwen2.5-Coder-7B-Instruct | B | QLoRA adapter | 212/289 → 213/289 (gate set) | — | Gatekeeper: reject (fixed 24, regressed 23 = 8.0%, p 0.5; 1 gold failure excluded) |
| 2026-12-09 | gate_ehrsql_1.5b_promptA_vs_promptB | Qwen/Qwen2.5-Coder-1.5B-Instruct | A → B | — | 69/741 → 70/741 (gate set) | — | Gatekeeper: reject (fixed 19, regressed 18 = 2.4%, p 0.5; unsafe 268 → 140) |
| 2026-12-12 | stageb2_ehrsql_mimic_iii_promptA_qwen2.5-coder-1.5b_valid_scorer_v2 | Qwen/Qwen2.5-Coder-1.5B-Instruct | A | — | 2.6% (20/760) | 21.8% (166/760) | Re-scored with scorer v2 (no model run); abstention 26.0% (94/362), unsafe answers 268 |
| 2026-12-12 | stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid_scorer_v2 | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | — | 2.1% (16/760) | 20.9% (159/760) | Re-scored with scorer v2 (no model run); abstention 61.3% (222/362), unsafe answers 140 |
| 2026-12-12 | gate_ehrsql_1.5b_promptA_vs_promptB_scorer_v2 | Qwen/Qwen2.5-Coder-1.5B-Instruct | A → B | — | 20/741 → 16/741 (gate set) | — | Gatekeeper: reject (fixed 2, regressed 6 = 0.8%, p 0.965; unsafe 268 → 140) |
| 2026-12-13 | phase4_retrieval_report | — | C (retrieval only) | — | — | — | BM25 k=5: same-template example in top 5 for 465/500 slice, 635/741 gate questions; exact gold SQL in top 5: 48 / 92 |
| 2026-12-13 | stageb3_train_ehrsql_qlora | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | QLoRA adapter (trained) | — | — | 8,459 records, 1,058 steps; Colab 0→500 (times not recorded), Kaggle T4 500→1,058 in 30,227.5 s; final loss ~0.001 |
| 2026-12-13 | stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_valid | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | QLoRA adapter | 71.7% (545/760) | 87.9% (668/760) | Scorer v2; abstention 0.0% (0/362), unsafe answers 362; median latency 9.4 s |
| 2026-12-13 | stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid_rerun_2026-12-13 | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | — | 2.1% (16/760) | 20.9% (159/760) | Re-run in Notebook 2; all 1,122 predictions identical to 2026-10-31 (v2 re-score); median latency 6.3 s |
| 2026-12-13 | phase4_ehrsql_mimic_iii_promptC_k5_qwen2.5-coder-1.5b_valid | Qwen/Qwen2.5-Coder-1.5B-Instruct | C (k=5) | — | 25.0% (190/760) | 50.4% (383/760) | Scorer v2; abstention 47.2% (171/362), unsafe answers 191; median latency 6.7 s; no training |
| 2026-12-13 | gate_ehrsql_1.5b_promptB_vs_adapter_valid | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | QLoRA adapter | 16/741 → 540/741 (gate set) | — | Gatekeeper: reject (fixed 525, regressed 1; fails R5: unsafe 140 → 362) |
| 2026-12-13 | gate_ehrsql_1.5b_promptB_vs_promptC_k5_valid | Qwen/Qwen2.5-Coder-1.5B-Instruct | B → C | — | 16/741 → 190/741 (gate set) | — | Gatekeeper: reject (fixed 179, regressed 5; fails R5: unsafe 140 → 191) |
| 2026-12-17 | research_metrics_valid_promptA_B_adapter_promptC | Qwen/Qwen2.5-Coder-1.5B-Instruct | A, B, C | QLoRA adapter (one row) | Rexe = EX | — | Report only. RS(0): A 10.2, B 21.2, C 32.2, adapter 48.6, always-ABSTAIN 32.3; F1ans: 84.0 / 87.2 / 83.5 / 80.8 |
| 2026-12-18 | phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_valid_offline | Qwen/Qwen2.5-Coder-1.5B-Instruct | B (router) → B + adapter | QLoRA adapter | 66.6% (506/760) | — | Offline combination of two scored runs; abstention 222/362, unsafe 140; gate vs Prompt B: ready_for_human_review (505/741, fixed 490, regressed 1); RS(0) 64.9 |
| 2026-12-19 | phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_valid | Qwen/Qwen2.5-Coder-1.5B-Instruct | B (router) → B + adapter | QLoRA adapter | 66.6% (506/760) | 80.7% (613/760) | Kaggle T4, commit 7b55938; abstention 222/362, unsafe 140; 0 differences vs offline; median latency 14.5 s; gate ready_for_human_review (regressed ID accepted) |
| 2026-12-20 | stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_test_rerun_2026-12-20 | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | — | 2.0% (24/1,198) | 21.0% (251/1,198) | Phase 7 final exam, scorer v2; abstention 232/588, unsafe 356; all 1,786 predictions identical to 2026-11-08; median latency 7.2 s |
| 2026-12-20 | stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_test | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | QLoRA adapter | 73.7% (883/1,198) | 89.4% (1,071/1,198) | Phase 7 final exam, scorer v2; abstention 0/588, unsafe 588; median latency 10.7 s |
| 2026-12-21 | phase4_ehrsql_mimic_iii_promptC_k5_qwen2.5-coder-1.5b_test | Qwen/Qwen2.5-Coder-1.5B-Instruct | C (k=5) | — | 24.0% (287/1,198) | 49.7% (596/1,198) | Phase 7 final exam, scorer v2; abstention 212/588, unsafe 376; median latency 7.3 s |
| 2026-12-21 | phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_test_offline | Qwen/Qwen2.5-Coder-1.5B-Instruct | B (router) → B + adapter | QLoRA adapter | 66.9% (802/1,198) | — | Phase 7 final exam (offline from runs 1 + 2); abstention 232/588, unsafe 356; winning rule vs Prompt B: wins (fixed 779, regressed 1, p 1.2e-232); median latency 17.2 s; RS(0) 57.9 |
| 2026-12-23 | stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_train_slice | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | QLoRA adapter | 78.2% (391/500) | 92.4% (462/500) | Phase 3b, 500 held-out train questions, `--save-confidence`; cut-off `max_token_entropy` > 1.0838 (refuses 25/500); median latency 12.6 s (T4 ×2) |
| 2026-12-24 | stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_valid_confidence | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | QLoRA adapter | 71.7% (545/760) | 87.9% (668/760) | Phase 3b `--save-confidence`; SQL identical to 2026-12-13; AUROC impossible vs answerable 0.902; median latency 10.3 s (T4 ×2) |
| 2026-12-24 | phase3b_ehrsql_mimic_iii_adapter_confidence_qwen2.5-coder-1.5b_valid | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | QLoRA adapter + cut-off | 71.1% (540/760) | — | Cut-off > 1.0838; abstention 237/362, unsafe 125; gate vs two-step: ready_for_human_review (535/741, fixed 34, regressed 4); **accepted as incumbent** |
| 2026-12-24 | phase3b_ehrsql_mimic_iii_routerB_adapter_confidence_qwen2.5-coder-1.5b_valid | Qwen/Qwen2.5-Coder-1.5B-Instruct | B (router) → B + adapter + cut-off | QLoRA adapter | 66.1% (502/760) | — | Offline; abstention 296/362, unsafe 66; gate vs two-step: reject (R1/R2); RS(0) 71.1, RS(5) −29.6 |
| 2026-12-25 | phase3b_ehrsql_mimic_iii_adapter_confidence_qwen2.5-coder-1.5b_test | Qwen/Qwen2.5-Coder-1.5B-Instruct | B | QLoRA adapter + cut-off | 72.0% (862/1,198) | — | Report-only test run (freeze §9); abstention 387/588, unsafe 201; vs two-step test: would win (fixed 75, regressed 15, p 4.6e-11); RS(0) 69.9; test closed |
