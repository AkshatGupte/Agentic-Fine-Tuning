# Data Generation Agent (survey component E1)

Writes new training pairs (question, SQL) for the MIMIC-III database: a local Qwen model writes the
SQL first, the SQL is run, and the model then writes the question it answers. The method follows
OmniSQL's SQL and question synthesis (Li et al. 2025), written as our own code.

**Status:** in development. Spec approved 2026-12-26; build steps 1 (prompts) and 2
(SQL filter, question picking) done. No pairs have
been generated yet.

| File | Purpose | Status |
|---|---|---|
| `docs/SPEC.md` | Steps, filters, pilot rule, decisions | approved |
| `data_generation.yaml` | Settings | done (step 1) |
| `column_descriptions.yaml` | Meaning of each database column | done (step 1) |
| `prompts.py` | SQL, question and round-trip prompts | done (step 1) |
| `sql_filter.py` | Keeps SQL that runs, returns something and has a new pattern | done (step 2) |
| `questions.py` | Reads the model's questions, keeps the most typical one | done (step 2) |
| `llm.py`, `round_trip.py`, `run_generation.py` | Model call and generation run | step 3 |
| `run_filter.py` | Validation Agent and leakage filter | step 4 |

**Privacy:** prompts and generated pairs contain MIMIC-III values. They stay in the git-ignored
`data/generated/` and go only to the local model, never to an external API or an AI chat.

## Tests (fish)

Tests use the Validation Agent's environment, which has every package needed so far.

```fish
.venv-validation/bin/python -m pytest agentic_pipeline/agents/data_generation -q
```
