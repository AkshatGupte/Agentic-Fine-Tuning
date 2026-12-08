# Gatekeeper (survey component E3)

Decides whether a newly trained model (the **candidate**) may replace the
current one (the **incumbent**). It compares both models' answers on a fixed
**gate set** (validated questions never used for training) and outputs
`reject` or `ready_for_human_review`. It never promotes a model by itself.

It reads existing prediction files (`results/predictions/*.jsonl`); it does
not run SQL or models.

**Status:** spec approved (2026-12-09); build steps 1–2 of 4 done (setup; `gate.py` with 42 tests).

## Files

| File | Purpose | Status |
|---|---|---|
| `docs/SPEC.md` | Rules R1–R5, inputs, output, build steps (authoritative) | approved |
| `requirements.txt` | Dependencies (PyYAML, pytest) | done |
| `gatekeeper.yaml` | Thresholds and runner settings | done |
| `gate.py` | Load, match IDs, rules R1–R5, McNemar | done (step 2) |
| `run_gate.py` | Command-line entry point, output JSON | step 3 |
| `tests/` | Tests on tiny fixture files (42 tests) | step 2 done; step 3 next |

## Setup (fish, from the repository root)

```fish
uv venv -p 3.11 .venv-gatekeeper
uv pip install --python .venv-gatekeeper -r agentic_pipeline/agents/gatekeeper/requirements.txt
.venv-gatekeeper/bin/python -m pytest agentic_pipeline/agents/gatekeeper/tests -q
```
