# Phase 4 — Context model: base model + retrieved examples (spec draft v1)

Status: **approved by the user, 2026-12-13**, with all §6 recommendations
(BM25, k = 5, full schema, no glossary in v1, branch `phase4/context-model`). Decisions behind it: `docs/LOG.md`,
2026-12-09 plan entry, point 8 ("base model + retrieval of schema cards,
glossary and example pairs; store built from train only; tuned on the slice;
retrieval recall logged"). Stage B settings stay frozen.

## 1. Idea in one paragraph

Prompt B gives the model the schema and the question only. The context model
gives the same model, unchanged, a few **solved training questions that look
like the new one** (question + gold SQL), picked from a store, before the
question. Analogy: an open-book exam where the student may look at worked
examples of similar questions. Nothing is trained; changing the store changes
the model's behaviour. Phase 7 compares it with the adapter on accuracy,
stability, adaptability and cost.

## 2. Measured facts (local, read-only, 2026-12-12; train data only)

| Fact | Value |
|---|---|
| Store (8,459 records = SFT records minus the 500-record slice) | 167 question templates (`q_tag`) |
| Slice questions whose template is in the store | 500/500 |
| Word-overlap retrieval (BM25 on question text), slice: a top-k example has the same template | k=1: 354/500 · k=3: 436/500 · **k=5: 465/500** · k=10: 483/500 |
| Slice: top-5 contains the identical gold SQL | 48/500 |
| Prompt B length (schema + question + SQL, from the SFT prep file) | 1,721–2,271 tokens, median 1,828 |
| Schema text | 5,610 characters, 17 tables |
| One example (question + SQL) | median 484 characters, p95 1,244 |

Scratch measurement: the build must reproduce these numbers with the real code.
Token counts for the new prompt are measured on Kaggle (no tokenizer locally).

## 3. What gets built

1. `finetuning/harness/ehrsql_retrieval.py`: builds the store from the train
   split minus the 359 SFT-dropped IDs minus the slice (checks 8,459); BM25
   word-overlap ranking on question text, standard library only; returns the
   top k records. Deterministic (ties broken by ID). Never reads `valid`/`test`
   records into the store.
2. **Prompt C** in `finetuning/harness/ehrsql_prompts.py`: Prompt B's
   instruction and schema **unchanged**, then `### Examples` with k
   question/SQL pairs, then the question. Prompt A/B text untouched.
3. `run_ehrsql_baseline.py --prompt C --store-k <k>`: same model, generation
   (greedy, 256 tokens), 4-bit loader, cleaning, scorer v2 and output format.
   Each prediction line gets `retrieved_ids`. Result JSON records store size,
   k, method, slice/SFT file checksums. Without `--prompt C` the output stays
   identical (tested).
4. `retrieval_report.py`: recall@k on the slice (and, for reporting only, on
   the `valid` gate questions, after k is frozen); retrieval time per query.
   `q_tag` is used **only to measure**, never as retrieval input.

## 4. Evaluation

`valid` with Prompt C on Kaggle → gate: incumbent Prompt B (v2), candidate
Prompt C, rules R1–R5 unchanged. Also reported: valid SQL, abstention, unsafe
answers, latency (prompt is longer), peak GPU memory, and the research metrics
if that report exists by then. Best run in the same Kaggle session as the
adapter's `valid` exam and the Prompt B re-run (one environment for all three).

## 5. Risks

- **Abstention.** All store examples are answerable (`train` has 0 impossible
  questions). Showing 5 SQL answers may push the model to answer trick
  questions too (R5). Measured only on `valid`; the slice cannot show it.
- **Copying.** In 48/500 slice cases a retrieved example has the exact gold
  SQL, so part of any gain is lookup. Reported separately (same split as the
  adapter: gate questions whose gold SQL is in the store vs not).
- **Length.** k=5 adds about 2,400 characters to a 5,610-character schema;
  latency and memory measured, never estimated.

## 6. Decisions for the user (recommendation first)

1. **Retrieval method:** (a) BM25 word overlap, no download, 465/500 at k=5
   **(recommended)**; (b) an embedding model (needs a download and your
   approval), only if (a) proves too weak.
2. **k:** (a) fix k=5 from slice recall and prompt length, no GPU tuning
   **(recommended)**; (b) run the slice on Kaggle for k=3 and k=5 and keep the
   better EX (2 × 500 questions of GPU time).
3. **Schema:** (a) full schema as in Prompt B, so only the examples differ
   **(recommended)**; (b) retrieved "schema cards" (per-table notes, join keys):
   the schema already fits, so this adds a second change to measure.
4. **Glossary:** (a) none in v1: the retrieved gold SQL already shows the
   dataset's conventions (e.g. `current_time`) **(recommended)**; (b) a short
   list from EHRSQL's published evaluator and the schema, each entry with its
   source, written before any `valid` run. Never from the step-4b failure sort.
5. **Branch:** `phase4/context-model`, made from `stage-b/b3-adapter`.

## 7. Build steps (each: tests, report, wait)

| Step | Content | Time (agent) |
|---|---|---|
| 1 | Retrieval module + store checks + tests; reproduce §2 recall | ~1.5 h |
| 2 | Prompt C + runner flag + tests (Prompt A/B output unchanged) | ~1.5 h |
| 3 | Retrieval report on the slice; LOG entry | ~30 min |
| 4 | Kaggle `valid` run (cells in chat) | GPU time not known yet |
| 5 | Gate vs Prompt B, LOG entry, human review if needed | ~30 min |
