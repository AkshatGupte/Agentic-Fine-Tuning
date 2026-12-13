# Stage B3 — Adapter evaluation, measurement, held-out slice (spec v1)

Status: **approved by the user, 2026-12-09**: §6 point 1 = option (a), keep the
frozen evaluation loader for the adapter (known limitation, logged); point 2 =
5 warm-up queries; point 3 = `latency_ms` field in prediction lines. Decisions behind it:
`docs/LOG.md`, 2026-12-09 plan entry. Stage B settings stay frozen: Prompt B,
`Qwen/Qwen2.5-Coder-1.5B-Instruct`, greedy, 256 new tokens, seed 42, 10 s SQL
timeout, the per-split gold-failure IDs, the QLoRA settings.

## 1. Held-out train slice (new script, runs locally)

`finetuning/train/make_ehrsql_train_slice.py`

- Pool = SFT records (answerable `train` IDs minus the 359 `dropped_ids` in
  `results/2026-11-10_stageb3_ehrsql_mimic_iii_sft_prep.json`; must be 8,959)
  ∩ Validation `accepted` (`validation_reports/2026-12-08_ehrsql_train_full/results.jsonl`,
  IDs `ehrsql_train_<id>`; must be 8,731).
- Slice = `random.Random(42).sample(sorted(pool), 500)`.
- Writes `results/<date>_stageb3_ehrsql_train_slice.json`: the 500 IDs, pool
  and slice counts, seed, method, SHA-256 of the three input files, git commit.
- Stops with an error if any count differs from 8,959 / 8,731 / 500.
- Needs no model, tokenizer, GPU or download.

## 2. SFT filter (new script, runs on Kaggle, CPU)

`finetuning/train/filter_ehrsql_sft_data.py --data-file <8,959 JSONL> --slice <slice JSON> --output <JSONL>`

- Copies every line whose `id` is not in the slice; lines are not changed.
- Checks: input has 8,959 unique IDs; all 500 slice IDs are in it; output has
  8,459. Prints the SHA-256 of input and output. Any mismatch → error, no file.
- The trainer stays unchanged in what it trains on; it receives the filtered
  file through `--data-file`. Phase 4 reuses the same 8,459 IDs for its store.

## 3. `--adapter` for `finetuning/harness/run_ehrsql_baseline.py`

- `--adapter <dir>`: load the base model exactly as today
  (`load_model_and_tokenizer`), then `PeftModel.from_pretrained(model, dir)`,
  `eval()`. Prompt, generation, cleaning, scoring and the prediction line
  format are the same code paths as the baseline.
- Refuses to start if `<dir>/adapter_info.json` is missing, or its `model` or
  `prompt` differs from the run's model / `--prompt`.
- Result JSON: `step` `"B3"`, `adapter` = path plus `adapter_info` fields
  (`n_training_examples`, `data_file`, `git_commit`). Run name
  `stageb3_ehrsql_mimic_iii_promptB_<model>_adapter_<split>`.
- Without `--adapter` the output stays identical to today (apart from the
  new measurement fields, §4). `--split test` stays possible (Phase 7); using
  it before Phase 7 is a process rule, not a code block.

## 4. Measurement

**Evaluation** (`run_ehrsql_baseline.py`, with or without adapter), new
`measurement` block in the result JSON:

| Field | How |
|---|---|
| `gpu` | `torch.cuda.get_device_name(0)`, GPU count; `null` on CPU |
| `versions` | python, torch, transformers, peft, bitsandbytes (explains a Phase 7 reproduction mismatch) |
| `latency_ms` | wall time of tokenize + generate + decode per query, `torch.cuda.synchronize()` before each clock read; batch size 1 (frozen), so per batch = per query. SQL execution is excluded |
| `warmup_excluded` | the first **5** queries are left out of the latency statistics (their answers are still scored) |
| `latency_ms.median`, `.p95`, `.n` | over the remaining queries; p95 = nearest-rank |
| `peak_gpu_memory_mb` | `torch.cuda.max_memory_allocated()` and `max_memory_reserved()`, reset before model load |
| `wall_time_s` | whole run |

Each prediction line gets one extra field, `latency_ms`, so the statistics can
be recomputed. The Gatekeeper ignores unknown fields (to be confirmed by a
test).

**Training** (`train_ehrsql_qlora.py`, small addition): `adapter_info.json`
gets `measurement`: GPU name and count, versions, `train_runtime_s` (from the
Trainer's own metric), peak GPU memory, `resumed_from` (checkpoint or `null`).
If a run is resumed across sessions, each session's runtime is recorded in the
LOG by hand and summed; the file holds only the last session.

## 5. Tests (no GPU, no download)

Slice: counts, determinism (same 500 IDs twice), refusal on wrong counts.
Filter: 8,959 → 8,459, unchanged lines, refusal on a missing slice ID.
Runner: `--adapter` refusal on missing / mismatched `adapter_info.json`;
baseline path unchanged with a fake model; latency statistics on fixed
numbers (warm-up exclusion, median, nearest-rank p95); CPU run gives
`gpu: null`. Gatekeeper accepts a prediction file with `latency_ms`.
Then a CPU smoke run of each script and one LOG entry.

**Change (user, 2026-12-09):** no local torch/transformers/peft exists, so the
runner and trainer get no local CPU smoke run. Their logic is covered by
fake-model tests; the first Kaggle cell runs `--smoke` (6 questions) on the
real GPU before any full run. The slice and filter scripts were smoke-run
locally.

## 6. Open points for the user

1. **4-bit type differs between training and evaluation.** Training loads the
   base model as NF4 with fp16 compute; the evaluation loader
   (`generate.py`, frozen, also used for both Prompt B runs) uses
   `BitsAndBytesConfig(load_in_4bit=True)`, i.e. the library default (FP4).
   Stage A evaluated its adapters the same way. Options: (a) keep the frozen
   loader for the adapter too: same as the incumbent and Stage A, the adapter
   may lose a little; (b) NF4 for the adapter only: incumbent and candidate
   then differ in more than the adapter; (c) NF4 everywhere: changes a frozen
   setting and needs Prompt B re-run on `valid`. **Recommendation: (a)**, logged
   as a known limitation.
2. Warm-up: exclude the first **5** queries. OK?
3. Extra `latency_ms` field in prediction lines. OK?

Build estimate after approval: about 2–3 hours of agent work for §1–§5, one
report per script.
