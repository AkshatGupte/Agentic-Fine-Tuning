# Agentic Fine-Tuning for Text-to-SQL

Final-year project: an agentic framework that fine-tunes a small language model
for Text-to-SQL, per organization. Project rules: `AGENTS.md`.

## Layout

| Folder | Contents |
|---|---|
| `common/` | Code shared by every part: read-only SQL runner and schema reader (`common/sql/`), dataset loaders (`common/datasets/`). |
| `finetuning/` | Stage A (Spider) and Stage B (EHRSQL) fine-tuning and evaluation: `harness/`, `train/`, `configs/`, `data/` (prep scripts), `scripts/` (smoke tests), `requirements.txt`. |
| `agentic_pipeline/` | The survey's agents, one folder each (`agents/validation/`); map in `agentic_pipeline/README.md`. |
| `handoff/` | Notes for continuing work in a new session. |
| `data/` | Data only: `splits/` (fixed Spider samples, committed) and `raw/` (datasets, git-ignored). |
| `docs/` | Protocols (frozen settings), task lists, Kaggle guide, decision log (`LOG.md`). |
| `results/` | One JSON per run, and per-example predictions. |

Run every command from the repository root, for example:

```fish
python finetuning/harness/check_gold.py --data-root data/raw/spider
python -m pytest finetuning
.venv-validation/bin/python -m pytest agentic_pipeline/agents/validation/tests
```
