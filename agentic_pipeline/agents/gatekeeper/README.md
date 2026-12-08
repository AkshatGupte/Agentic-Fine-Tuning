# Gatekeeper (survey component E3)

Decides whether a newly trained model (the **candidate**) may replace the
current one (the **incumbent**). It compares both models' answers on a fixed
**gate set** (validated questions never used for training) and outputs
`reject` or `ready_for_human_review`. It never promotes a model by itself.

It reads existing prediction files (`results/predictions/*.jsonl`); it does
not run SQL or models.

**Status:** spec approved (2026-12-09); build steps 1–4 done (2026-12-09): 54 tests; run on existing Stage A/B predictions (all three `reject`; `docs/LOG.md` 2026-12-09). Rollback/retry: later.

## Files

| File | Purpose | Status |
|---|---|---|
| `docs/SPEC.md` | Rules R1–R5, inputs, output, build steps (authoritative) | approved |
| `requirements.txt` | Dependencies (PyYAML, pytest) | done |
| `gatekeeper.yaml` | Thresholds and runner settings | done |
| `gate.py` | Load, match IDs, rules R1–R5, McNemar | done (step 2) |
| `run_gate.py` | Command-line entry point, output JSON | done (step 3) |
| `tests/` | Tests on tiny fixture files (54 tests) | done |

## Setup (fish, from the repository root)

```fish
uv venv -p 3.11 .venv-gatekeeper
uv pip install --python .venv-gatekeeper -r agentic_pipeline/agents/gatekeeper/requirements.txt
.venv-gatekeeper/bin/python -m pytest agentic_pipeline/agents/gatekeeper/tests -q
```

## Run (fish, from the repository root)

```fish
.venv-gatekeeper/bin/python -m agentic_pipeline.agents.gatekeeper.run_gate \
    --source ehrsql --split valid \
    --incumbent results/predictions/<current model>.jsonl \
    --candidate results/predictions/<new model>.jsonl \
    --gate-set results/2026-12-08_gate_set_ehrsql_valid.json \
    --run-name <name>
```

Writes `results/<YYYY-MM-DD>_gate_<name>.json` and prints the decision.
Exit code 0 = decision made (`reject` or `ready_for_human_review`);
2 = inputs could not be compared (no file written). `--split test` is refused.
Spider: `--source spider --split dev_eval` (line order from `data/splits/dev_eval.json`).
