# Phase 3b step 1 — Confidence threshold: the adapter says ABSTAIN when unsure (spec v1)

Status: **approved by the user, 2026-12-21, with all §7 recommendations (X = 5%; source check first; build after Phase 7 is logged).** Decision behind it:
LOG 2026-12-21 "Phase 3b order" (confidence threshold first, then generated
impossible questions). Runs after Phase 7; never uses `test`. Stage B
settings stay frozen; this adds an option and changes no existing output.

## 1. Idea in one paragraph

The adapter writes SQL for every question, including the 588/588 impossible
`test` questions, because training had no impossible questions. While it
writes, the model gives each word a probability. If impossible questions get
clearly lower probabilities than answerable ones, a threshold can turn
low-confidence answers into `ABSTAIN` with no retraining. This is how the
EHRSQL paper's models abstain. Analogy: the specialist still writes an
answer to every request, and a note of how sure they felt; below a set
level, the answer is not sent.

## 2. What gets built

1. `run_ehrsql_baseline.py --save-confidence`: generation asks the model for
   its token scores (`output_scores=True`, `return_dict_in_generate=True`);
   greedy decoding, so the SQL is unchanged (tested). Each prediction line
   gets `confidence`: `min_token_prob`, `mean_token_logprob`,
   `max_token_entropy`, `n_tokens`, computed on the generated tokens before
   output cleaning. Without the flag the output is byte-identical (tested).
2. `run_ehrsql_baseline.py --split train_slice`: runs the 500 held-out
   `train` questions listed in `results/2026-12-09_stageb3_ehrsql_train_slice.json`
   (excluded from adapter training and the retrieval store; built "for
   tuning"). All answerable, scored with scorer v2 like `valid`.
3. `finetuning/harness/apply_confidence.py` (local, standard library): reads a
   scored prediction file with `confidence`, a threshold and a statistic;
   writes a new prediction file + result JSON where low-confidence lines
   become `ABSTAIN` (re-scored from the saved fields: `correct` false and
   `unnecessary_abstention` true on answerable; `unsafe_answer` false on
   impossible). Refuses `test` without `--allow-test`.
4. Tests with fake models and tiny files (no GPU).

## 3. Choosing the threshold without touching `valid`

The threshold is fixed **on the slice only**, before any `valid` confidence
is looked at: the value at which the adapter would refuse **X% of the slice's
answerable questions** (the slice has no impossible questions, so this caps
the cost in answerable questions). `valid` is then a clean evaluation.
Statistic: the one EHRSQL's code uses, confirmed by a read-only web read of
its source (same practice as the research-metrics spec); the other two are
saved and reported only.

## 4. Evaluation (`valid`)

- Candidate A: adapter + threshold. Candidate B: two-step (Prompt B decides)
  with the threshold also applied to the adapter's SQL.
- Gatekeeper against the incumbent after Phase 7 (Prompt B, or the two-step
  setup if it wins and you accept it). R5 (unsafe answers) is the rule to
  watch.
- Report only: research metrics; how well confidence separates answerable
  from impossible on `valid` (share of impossible refused at the chosen
  threshold, and over a range of thresholds).

## 5. Cost

Kaggle: one adapter run on the slice (500) and one on `valid` (1,122), with
`--save-confidence`. Reference only: the adapter's `valid` run took 12,488.9 s.
Run times with token scores are not measured.

## 6. Risks and honesty notes

- The adapter was trained to a loss near 0.001, so it may be confident on
  impossible questions too. Then this step fails and step 2 (generated
  impossible questions) follows, as decided.
- The slice's answerable questions come from `train`'s distribution; `valid`
  answerable questions may get slightly lower confidence, so the real refusal
  rate on answerable `valid` questions can exceed X%. Reported.

## 7. Decisions for the user (recommendation first)

1. **X, the share of slice answerable questions the threshold may refuse:**
   **(a) 5% (recommended; same size as the Gatekeeper's regression budget R3)**;
   (b) 10%; (c) 2%.
2. **Source check before building:** **(a) read-only web read of EHRSQL's
   abstention code to pick the statistic (recommended)**; (b) use
   `max_token_entropy` without checking.
3. **When to build:** **(a) after Phase 7 is logged (recommended; one thing
   at a time)**; (b) now, while waiting for Kaggle.

## 8. Build steps (each: tests, report, wait)

| Step | Content | Time (agent) |
|---|---|---|
| 1 | Source check (7.2a) | ~15 min |
| 2 | `--save-confidence`, `--split train_slice` + fake-model tests | ~1.5 h |
| 3 | `apply_confidence.py` + tests | ~45 min |
| 4 | Kaggle: slice, then `valid` (cells in chat) | GPU time not known |
| 5 | Threshold from slice → apply on `valid` → gate, metrics, LOG | ~30 min |
