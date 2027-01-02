# Small-organization test: Specification (v1, 2027-01-02)

Status: **approved by the user, 2027-01-02.** Built and tested on made-up data; no model trained yet.

## 1. Question

An organization has only 100 checked question/SQL pairs. Do 59 generated, human-approved pairs make
its fine-tuned model better? Are they worth as much as 59 more real pairs?

This measures the purpose of the Data Generation agent (survey E1: "organization-specific accuracy").
Adding 59 pairs to the full 8,459 would change too little to measure.

## 2. Three training sets

| Set | Content | Pairs |
|---|---|---|
| **A** | real pairs only | 100 |
| **B** | A + the approved generated pairs | 159 |
| **C** | A + 59 other real pairs | 159 |

- B against A: do generated pairs help? C against A: what would real pairs have given?
- Repeated for **3 random draws** of real pairs (seeds 1, 2, 3), because one draw of 100 can be lucky.
  The 59 generated pairs are the same each time. 9 models in total.
- Real pairs come from the 8,459 training records. The 500-record slice is not used.
- Generated pairs: every pair the user marked correct, 30 from the first pilot and 29 from the second.

## 3. Training

- Same model, prompt and QLoRA settings as the current adapter (`Qwen2.5-Coder-1.5B-Instruct`,
  Prompt B, r 16, alpha 32, learning rate 2e-4, seed 42).
- **Every model gets the same amount of training: 960 examples = 60 steps of 16.** Records are repeated
  evenly and shuffled to fill 960 lines. Without this, B and C would also win by training longer. The
  trainer is not changed: it reads the prepared file once (1 epoch).
- 60 steps is fixed now and not tuned. It may not be the best value for 100 pairs.

## 4. Test

- All **760 answerable `valid` questions**, scorer v2, greedy, 256 new tokens, 10 s limit. `test` stays
  closed. Impossible questions and the confidence cut-off are left out: this test is about writing SQL.
- Evaluation uses float16 and small batches to save GPU time, the same for all 9 models. The scores are
  therefore compared only with each other, not with the frozen 71.7%.

| Number | Role |
|---|---|
| Correct answers, B minus A, average of 3 draws | **main result** |
| Correct answers, C minus A | what real pairs give |
| The same on questions whose SQL pattern is in none of the draw's real pairs (A or C) | second result |
| Share of SQL that runs; GPU time | extra |

**Uncertainty:** 95% interval from 10,000 resamples of the 760 questions (each question keeps its
results from all draws together), plus the three differences shown one by one.

## 5. Rules, fixed before the run

| Result | Conclusion |
|---|---|
| B beats A in all 3 draws and the interval is above 0 | Generated pairs help a small organization |
| The interval includes 0, or the draws disagree | No clear effect with 59 pairs |
| A beats B in all 3 draws and the interval is below 0 | Generated pairs hurt |

Every outcome is reported. The gain of B as a share of the gain of C is shown but not tested.

**Expectation, written before the run:** C gains more than B. Many `valid` questions repeat training
patterns. The approved pairs share a pattern with 1 of 760 questions; 100 random real pairs share
one with about 59 to 68, and 159 with about 84 to 109 (three trial draws). B can only gain by teaching
the database layout and the SQL style, so a small or unclear gain is likely.

## 6. Limits the paper must state

- **Generation was not done by a small organization.** Its prompts took style examples from the full
  8,459 training records (174 different ones for these 59 pairs), and the round-trip check also used
  training examples. The test shows what the pairs are worth, not that 100 pairs are enough to make them.
- The generated pairs were all read by a person. The real pairs were not, and about 1 in 10 may be wrong.
- One database, one model size, 59 pairs, three draws.

## 7. Cost (rough)

| Part | Per model | 9 models |
|---|---|---|
| Training, at the last run's speed (3.4 s per example) | 0.9 h | 8 h |
| Evaluation, 760 questions at 4 to 9 s (not measured for this setup) | 0.8 to 2 h | 8 to 17 h |

Two models run side by side, one per T4, so about **8 to 13 hours of Kaggle session time**. The first
session runs draw 1 only (A, B, C) and gives the real speed. No rule changes after seeing draw 1.

## 8. Build

| File | Purpose |
|---|---|
| `finetuning/train/make_small_org_data.py` | the 9 training files and a plan with IDs and checksums |
| `finetuning/configs/train_small_org.yaml` | the frozen settings with 1 epoch |
| `finetuning/harness/run_small_org.py` | evaluate one model; resumable |
| `finetuning/harness/small_org_report.py` | the numbers of §4; counts only |
| tests | made-up data and a fake model |

- Reused unchanged: the trainer, `build_record`, `generate_sql`, scorer v2, `sql_keys`.
- The 59 pairs contain MIMIC-III values, so they never go into git. The agent makes
  `approved_pairs.jsonl` in `data/generated/`; the user uploads it as a **private** Kaggle dataset.
- Records longer than 2,048 tokens are not drawn, as in the earlier training. If a generated pair is too
  long, it is left out and C gets the same number of pairs.

## 9. Steps

| # | Step | Who |
|---|---|---|
| 1 | Approve this spec | user |
| 2 | Build and test | agent |
| 3 | Upload the pairs; run draw 1 | user |
| 4 | Check speed and results files; run draws 2 and 3 | agent, user |
| 5 | Report, log, result file | agent |

Validation Agent version 2 is specified and built while steps 3 and 4 run.
