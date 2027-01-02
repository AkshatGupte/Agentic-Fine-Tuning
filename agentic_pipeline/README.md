# Agentic Pipeline

The agents of the framework proposed in the team's survey, *An Agentic
Framework for Automated, Per-Organization Fine-Tuning of Small Language Models
for Text-to-SQL*. The survey proposes the framework; this folder is its first
implementation, built one agent at a time.

## The loop (from the survey)

```text
Schema + SQL logs -> Data generation (E1) -> Validation (E2) -> Fine-tuning
        ^                                                          |
        |                                                          v
 Analyst feedback (E4) <- Deployed local SLM <- promote <- Gatekeeper (E3)
```

E5 (API-orchestrated agents with local training and serving) is about how
the agents are run, not a separate step.

## Map: where everything is

| Component | Survey | Folder | Status |
|---|---|---|---|
| **Data generation** | **E1** | [`agents/data_generation/`](agents/data_generation/) | **in development (spec approved 2026-12-26)** |
| **Validation** | **E2** | [`agents/validation/`](agents/validation/) | **in development (M1)** |
| Fine-tuning | — | `finetuning/` (repository root) | Stage A/B code; not an agent yet |
| **Gatekeeper**, rollback, retry | **E3** | [`agents/gatekeeper/`](agents/gatekeeper/) | **gate built (2026-12-09); rollback/retry later** |
| Analyst feedback | E4 | `agents/feedback/` | planned |

Planned folders are created only when work on that agent starts.

## Folder rules

1. **One agent, one folder:** `agents/<component>/`. Everything about that
   agent lives there:

   ```text
   agents/<component>/
     README.md          # what it does, status, how to run
     docs/              # its plan and data contract
     requirements.txt   # its own dependencies
     <component>.yaml   # its settings
     *.py               # its code
     tests/             # its tests
   ```

2. **Shared code** goes in `common/` at the repository root (used by
   fine-tuning and agents alike), only when a second user needs the same
   code. No speculative shared code.
3. **Shared docs** go in `agentic_pipeline/docs/` (currently
   `DEVELOPMENT_WORKFLOW.md`: Git, environments, tests, safety).
4. **Existing project code is reused, never changed by agents:**
   `common/` (SQL executor, schema reader, dataset loaders) is shared;
   `finetuning/` (harness, train, configs) and `docs/` at the repository root
   belong to Stage A (Spider) and Stage B (EHRSQL fine-tuning).
5. **One branch per agent:** `feature/<component>-agent`, started from `main`.
   See `docs/DEVELOPMENT_WORKFLOW.md`.
