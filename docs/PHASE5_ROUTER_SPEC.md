# Phase 5 — Two-step model: Prompt B decides, adapter writes (spec v1)

Status: **approved by the user, 2026-12-18**, with §6 recommendations (1a two-step
B → adapter; 2a offline combine + gate first, then one Kaggle run; 3a continue on
`phase4/context-model`). Background:
Phase 3 (adapter) and Phase 4 (Prompt C) were both rejected by the Gatekeeper
on R5 only (unsafe answers 362 and 191 vs 140); research metrics
(`results/2026-12-17_research_metrics_valid_promptA_B_adapter_promptC.json`)
show Prompt B best at deciding when to answer (F1ans 87.2) and the adapter
best at writing SQL (Rexe 71.7). Stage B settings stay frozen.

## 1. Idea in one paragraph

Every question first goes to the base model with Prompt B. If it writes
`ABSTAIN`, that is the final answer. Otherwise its SQL is discarded and the
same question goes to the fine-tuned adapter (Prompt B), whose SQL is the final
answer. Analogy: a front desk that turns away requests the hospital cannot
handle, and a specialist who does the work on the rest. Nothing is trained;
both parts already exist.

## 2. Measured facts (local, read-only, 2026-12-18; no model run)

Generation is greedy and both parts have already answered every `valid`
question, so the two-step result can be computed exactly from the committed
prediction files (Prompt B v2 file + adapter file):

| `valid` (1,122) | Prompt B | Adapter | **B decides → adapter writes** |
|---|---|---|---|
| Answerable EX | 16/760 | 545/760 | **506/760 (66.6%)** |
| Gave up on answerable | 64 | 0 | 64 |
| Correct abstentions | 222/362 | 0/362 | 222/362 |
| Unsafe answers | 140 | 362 | **140** (the same 140 IDs as Prompt B) |
| F1ans / Pexe | 87.2 / 1.9 | 80.8 / 48.6 | 87.2 / 60.5 (506/836) |
| RS(0) / RS(10) | 21.2 / −709.6 | 48.6 / −465.7 | **64.9 / −229.2** |
| Gate preview vs Prompt B (741 + 362) | — | 540/741, fails R5 | **505/741, fixed 490, regressed 1, unsafe 140: passes R1–R5** |

Other pairings computed the same way: B decides → Prompt C writes 180/760,
unsafe 130; Prompt C decides → adapter writes 493/760, unsafe 191 (fails R5).
Scratch calculation: the build must reproduce these numbers with real code.

## 3. What gets built

1. `finetuning/harness/combine_router.py` (local, no model): takes a router
   prediction file and a writer prediction file (same split, scorer v2), builds
   the two-step prediction file + result JSON from their saved, already-scored
   fields (no SQL re-run): `ABSTAIN` where the router abstained, else the
   writer's line. Each line gets `route` (`abstain` / `writer`) and
   `router_sql`. Refuses mismatched IDs/splits and `test` without
   `--allow-test`.
2. `run_ehrsql_baseline.py --router B --adapter <dir>`: the real two-step run.
   One model load: step 1 with the adapter switched off (`disable_adapter()`),
   step 2 with it on; same loader, prompt, generation, cleaning, scorer v2.
   Prediction lines add `route`, `router_sql`, `latency_ms` (both steps) and
   `latency_router_ms` / `latency_writer_ms`. Without `--router` the output
   stays identical (tested). Run name
   `phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_<split>`.
3. Tests with fake models (no GPU): routing logic, ABSTAIN passthrough, field
   names, refusals, unchanged Prompt A/B/C paths; `combine_router.py`
   reproduces §2 on the real files.

## 4. Evaluation

1. Offline: `combine_router.py` → Gatekeeper (incumbent Prompt B v2) →
   research metrics. Minutes, no GPU.
2. Kaggle (cells in chat): `--router B` on `valid`. Checks: step-1 outputs
   identical to the Prompt B re-run, final predictions identical to the offline
   file. Measures latency per question and per step, peak GPU memory, wall time
   (never estimated).
3. If the gate says `ready_for_human_review`: the user reviews the regressed
   ID(s) and the unsafe list before any "promote" decision (logged).

## 5. Risks and honesty notes

- **Chosen on `valid`.** This design was picked after looking at `valid`
  results; the one-time `test` run (Phase 7) is the real check. Logged.
- Unsafe answers stay at 140: R5 passes by equality, not improvement; RS(5)
  and RS(10) stay negative.
- Prompt B gives up on 64 answerable questions (39 fewer correct than the
  adapter alone).
- Cost: two generations for every answered question; latency measured on
  Kaggle.
- The adapter with its base switched off is assumed to reproduce Prompt B's
  outputs; the Kaggle run checks it.

## 6. Decisions for the user (recommendation first)

1. **Design:** (a) B decides → adapter writes **(recommended)**; (b) the
   original hybrid (adapter + 5 retrieved examples), likely still never
   abstains; (c) (a) now, (b) later as a separate step.
2. **Verification:** (a) offline combine + gate first, then one Kaggle run to
   confirm and measure **(recommended)**; (b) Kaggle run only.
3. **Branch:** (a) continue on `phase4/context-model` **(recommended; no new
   branch without your request)**; (b) a new `phase5/router` branch.

## 7. Build steps (each: tests, report, wait)

| Step | Content | Time (agent) |
|---|---|---|
| 1 | `combine_router.py` + tests; reproduce §2 | ~45 min |
| 2 | Offline gate + research metrics; LOG entry | ~15 min |
| 3 | `--router B` in the runner + fake-model tests | ~1.5 h |
| 4 | Kaggle `valid` run (cells in chat) | GPU time not known yet |
| 5 | Import, reproduction check, gate, LOG | ~30 min |
