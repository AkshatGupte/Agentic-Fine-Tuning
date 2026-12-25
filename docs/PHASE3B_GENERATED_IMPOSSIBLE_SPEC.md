# Phase 3b step 2 — Train the adapter with generated impossible questions (spec v1, draft)

Status: **draft, not approved; postponed by the user on 2026-12-24 (GPU time).** Follows LOG 2026-12-21 "Phase 3b order" (step 2: train with
generated impossible questions labelled `ABSTAIN`) and LOG 2026-12-24 (step 1 accepted: adapter +
confidence cut-off is the incumbent). Never uses `test` for design or gates; never trains on `valid`.

## 0. Objective and success

- **Objective:** fewer impossible questions answered with SQL, without losing answerable accuracy.
  Today the incumbent (adapter + cut-off) still answers 125 of 362 impossible `valid` questions.
- **Success (fixed before any run):** the candidate passes the Gatekeeper against the incumbent
  (adapter + cut-off) on the frozen gate set: R1 ≥ +1 pp over 535/741, R2 p < 0.05, R3 regressed ≤ 5%,
  R5 unsafe ≤ 125.
- **If it fails:** report how many impossible questions the new adapter refuses on its own and with
  its cut-off; the incumbent stays.

Because R1 needs an EX gain, a candidate that only refuses more (same EX) is rejected by rule even if
it is safer. This is the frozen gate; the result is still reported (same situation as Phase 3b
candidate B).

## 1. Idea in one paragraph

The adapter never writes `ABSTAIN` because its training data has no impossible questions (`train`:
0 of 9,318). We add generated questions that the database cannot answer, each with the target
`ABSTAIN`, and train a new adapter with the frozen settings. Analogy: the specialist so far only
practised answerable requests; now the practice set also has requests they should decline.

## 2. Scope note (needs your approval)

`AGENTS.md` lists "synthetic data generation" as out of scope, and `CLAUDE.md` overrides that only
for validation. This step needs an explicit override **for this generator only**: a plain script,
not a data-generation agent (survey E1 stays unbuilt).

## 3. What gets built

1. `finetuning/train/make_impossible_questions.py` (stdlib): writes N generated impossible questions
   (`id`, `question`, `kind`, `template_id`, `is_impossible: true`), seed 42. Method per §6.2.
2. **Leak filter:** drops any generated question equal to, or a near-duplicate of, a `valid` or
   `test` question (normalised text; similarity cut-off fixed in the code before running). Reports
   counts only; no question text from `test` is printed or used to design templates.
3. `make_ehrsql_sft_data.py --impossible-file <file>`: adds the generated questions as Prompt B
   records with completion `ABSTAIN`. Without the flag the output is byte-identical (tested); the
   existing refusal of real impossible examples stays.
4. Training: `train_ehrsql_qlora.py` unchanged; frozen settings (r 16, alpha 32, lr 2e-4, 2 epochs,
   seed 42) on the 8,459 answerable records + N generated; the 500-question slice stays held out.
5. Tests with tiny files and fakes; LOG entry.

## 4. Evaluation (`valid` only)

1. New adapter on the slice with `--save-confidence` → new cut-off at X = 5% (step 1 method).
2. New adapter on `valid` with `--save-confidence`.
3. Candidates: (A2) new adapter alone; (A2+) new adapter + its own cut-off.
4. Gatekeeper vs the incumbent (adapter + cut-off); research metrics; report how many impossible
   questions the adapter refuses by itself, by kind where a kind can be read from the question.

## 5. Cost (estimates from earlier runs; not measured for this run)

- Training steps grow with data: 8,459 records gave 1,058 steps; with N = 1,000 about 1,180 steps.
  The last training's Kaggle part ran 558 steps in 30,227.5 s (about 54 s per step on T4), so the
  whole run is roughly 18 h of GPU: **two sessions with a resume** (Stage B3 also needed two:
  Colab, then Kaggle).
- Then two inference runs: slice (about 2 h last time) and `valid` (about 3.9 h last time; both
  on T4 ×2 by mistake).

## 6. Decisions for the user (recommendation first)

1. **Where the kinds of impossible question come from:**
   **(a) from the database schema and the EHRSQL paper's description of its unanswerable questions,
   confirmed by a read-only web read (recommended)**; (b) also the Phase 7 error-analysis kinds.
   Note: (b) was drawn from `test`, so using it to design training data is a design decision taken
   on `test` (against the freeze rule). `valid`'s impossible questions are also not used to write
   templates (they are part of the gate set). Honesty note: some `valid` and `test` impossible
   questions have already been read during earlier phases.
2. **How questions are written:**
   **(a) hand-written templates per kind, slots filled from `train` question text (patient IDs,
   drug and procedure names) locally (recommended: reproducible, no external service, no MIMIC data
   leaves the machine)**; (b) an external LLM writes questions from the schema and kind descriptions
   only, slots filled locally (more varied wording; needs an approval for an external API);
   (c) the local Qwen model writes them on Kaggle.
3. **How many (N):** **(a) 1,000 (about 11% of training; recommended)**; (b) 500; (c) 2,000. More
   impossible examples may raise unnecessary refusals on answerable questions.
4. **Training start:** **(a) from scratch with the frozen settings (recommended; a clean comparison
   with the current adapter)**; (b) continue training the current adapter (fewer GPU hours, but the
   two adapters are no longer comparable as "same recipe, more data").
5. **Leak filter against `valid` and `test`:** **(a) yes, exact and near-duplicate, counts only
   (recommended)**; (b) `valid` only (`test` not read at all).

## 7. Risks and honesty notes

- Template questions may be easier than real ones: the model can learn the wording, not the idea.
  The `valid` gate measures whether it carries over to the real phrasings.
- More `ABSTAIN` training may raise unnecessary refusals on answerable questions (R1, R3 watch this).
- The 256-token output limit stays frozen; about 4% of answers are cut off either way.

## 8. Build steps (each: tests, report, wait)

| Step | Content | Time (agent) |
|---|---|---|
| 1 | Source check (6.1a): read-only read of the EHRSQL paper's unanswerable-question description | ~20 min |
| 2 | Generator + leak filter + tests; sample of 30 generated questions for your review | ~1.5 h |
| 3 | `--impossible-file` in the SFT builder + tests; LOG | ~45 min |
| 4 | Kaggle: training (two sessions), then slice and `valid` runs (cells in chat) | GPU ~18 h + ~6 h (estimates) |
| 5 | Cut-off from slice → `valid` → gate, metrics, LOG, report | ~30 min |
