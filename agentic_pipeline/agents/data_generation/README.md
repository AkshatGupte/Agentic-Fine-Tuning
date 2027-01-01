# Data Generation Agent (survey component E1)

Writes new training pairs (question, SQL) for the MIMIC-III database: a local Qwen model writes the
SQL first, the SQL is run, and the model then writes the question it answers. The method follows
OmniSQL's SQL and question synthesis (Li et al. 2025), written as our own code.

**Status:** in development. Spec approved 2026-12-26; build steps 1 to 4 done: all code is
written. The round-trip check passes 16 of 20 correct pairs. A 40-prompt test gives 8 final pairs
(3 before the year fix), under the guide of 12. Qwen3.5-9B gives 1 on the same prompts, so
Qwen2.5-Coder-7B stays. A repair try for failed
queries gives no extra pairs and is switched off (SPEC §10). With float16 (SPEC §11) the
same 8 pairs take 123 s each instead of 302 s. The first pilot failed:
30 of 50 pairs match, 45 were needed. Stricter checks are
built (SPEC §12). Next: a second pilot on new prompts.

| File | Purpose | Status |
|---|---|---|
| `docs/SPEC.md` | Steps, filters, pilot rule, decisions | approved |
| `data_generation.yaml` | Settings | done (step 1) |
| `column_descriptions.yaml` | Meaning of each database column | done (step 1) |
| `prompts.py` | SQL, question and round-trip prompts | done (step 1) |
| `sql_filter.py` | Keeps SQL that runs, returns something and has a new pattern | done (step 2) |
| `questions.py` | Reads the model's questions, keeps the most typical one | done (step 2) |
| `llm.py` | Local Qwen and embedding model calls | done (step 3) |
| `round_trip.py` | Checks that a question leads back to the same answer; measures the check | done (step 3) |
| `run_generation.py` | Runs SPEC steps 1 to 5; resumes a stopped run | done (step 3) |
| `run_filter.py` | Runs SPEC steps 6 and 7: Validation Agent, leakage filter, review sheet | done (step 4) |

**Privacy:** prompts and generated pairs contain MIMIC-III values. They stay in the git-ignored
`data/generated/` and go only to the local model, never to an external API or an AI chat.

## Run (Kaggle GPU)

```bash
python -m agentic_pipeline.agents.data_generation.run_generation \
    --data-root <ehrsql folder> --run-name smoke --smoke     # 5 prompts, 5 check records
python -m agentic_pipeline.agents.data_generation.run_generation \
    --data-root <ehrsql folder> --run-name pilot             # 300 prompts, 100 check records
```

Add `--model qwen3.5-9b` to use Qwen3.5-9B instead of the default Qwen2.5-Coder-7B; use a new run
name for each model.

Second pilot: `--run-name pilot2 --first-prompt 300 --prompts 700 --check-records 0`.

The same command resumes a stopped run. Output in `data/generated/<run-name>/`: `generated.jsonl`
(pairs that passed), `dropped.jsonl` (with reasons), `summary.json` (counts only), plus the saved
model replies and step results.

Then locally (fish), with the run folder copied to `data/generated/`:

```fish
.venv-validation/bin/python -m agentic_pipeline.agents.data_generation.run_filter \
    --run-dir data/generated/pilot --data-root data/raw/ehrsql/dataset/ehrsql
```

This adds `pairs.jsonl` (the final pairs), `dropped_filter.jsonl`, `review.csv` (50 pairs to read)
and `summary_filter.json` (counts only) to the run folder.

## Tests (fish)

Tests use the Validation Agent's environment, which has every package needed so far.

```fish
.venv-validation/bin/python -m pytest agentic_pipeline/agents/data_generation -q
```
