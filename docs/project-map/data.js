/*
 * Project Map data: the ONLY file to edit when the project changes.
 * Every fact here comes from docs/LOG.md, handoff/HANDOFF.md, results/ or the
 * source code at `meta.checkedCommit`. Never mark planned work as built.
 *
 * status: "completed" | "in_progress" | "planned" | "blocked"
 * layer:  "built"   = exists in this repository
 *         "proposed" = described by the survey, not built
 * Connection `built: false` = proposed by the survey, not implemented.
 * Map tab: built features are clickable; proposed ones are blurred and not clickable.
 */
window.PROJECT_MAP = {
  meta: {
    title: "Agentic Fine-Tuning: Project Map",
    repo: "https://github.com/AkshatGupte/Agentic-Fine-Tuning",
    branch: "feature/small-org-test",
    checkedCommit: "1236642",
    checkedDate: "2027-01-02",
    sources: ["docs/LOG.md", "handoff/HANDOFF.md", "results/", "source code"],
  },

  features: [
    // ------------------------------------------------------------ BUILT
    {
      id: "stage-a",
      name: "Stage A — Spider pipeline test",
      layer: "built",
      status: "completed",
      summary: "Proved the fine-tuning pipeline works end to end on the Spider benchmark.",
      what: "Runs a small model (Qwen2.5-Coder 1.5B and 7B) on 300 fixed Spider questions, scores its SQL by running it, and trains a QLoRA adapter to compare with prompting alone.",
      why: "Before building any agent, the pipeline (data → prompt → Kaggle training → scoring) had to be shown to work.",
      input: [
        "Spider: questions, gold SQL, SQLite databases",
        "Fixed samples (seed 42): data/splits/train_sft.json (3,000), dev_eval.json (300)",
      ],
      steps: [
        "Read the database schema",
        "Build the frozen prompt (Prompt B: 3 fixed examples)",
        "Model writes SQL (greedy, max 256 tokens)",
        "Run predicted and gold SQL read-only, 10 s limit",
        "Compare rows → correct / wrong + error type",
        "Train a QLoRA adapter on train_sft; score it the same way",
      ],
      output: [
        "One result JSON per run in results/",
        "One line per question in results/predictions/ (question, gold_sql, predicted_sql, correct, error_type)",
      ],
      example: {
        source: "results/predictions/step3_promptB_qwen2.5-coder-1.5b.jsonl, line 1",
        input: "Question: “Give the code of the airport with the least flights.” + schema of database flight_2",
        process: [
          "Model wrote: SELECT AirportCode FROM airports ORDER BY COUNT(*) ASC LIMIT 1",
          "Gold SQL joins AIRPORTS and FLIGHTS, groups by AirportCode",
          "Scorer runs both and compares the results",
        ],
        output: "correct: false · error_type: \"other\"",
      },
      results: [
        ["1.5B Prompt A", "EX 12.7% (38/300)"],
        ["1.5B Prompt B (frozen)", "EX 59.3% (178/300)"],
        ["1.5B Prompt B + adapter", "EX 59.7% (179/300)"],
        ["7B Prompt B", "EX 72.6% (217/299)"],
        ["7B Prompt B + adapter", "EX 72.7% (218/300)"],
      ],
      parts: [
        { name: "Prompt A vs B; Prompt B frozen", status: "completed", note: "2026-10-22" },
        { name: "1.5B QLoRA adapter", status: "completed", note: "2026-10-23" },
        { name: "7B QLoRA adapter", status: "completed", note: "2026-10-24" },
      ],
      connections: {
        from: [{ id: "common", what: "SQL runner, schema reader", built: true }],
        to: [{ id: "gatekeeper", what: "prediction files (results/predictions/)", built: true }],
      },
      files: [
        ["finetuning/data/prepare_spider.py", "Make the fixed train_sft / dev_eval samples"],
        ["finetuning/harness/prompts.py", "Frozen Prompt A/B templates, SQL cleanup"],
        ["finetuning/harness/generate.py", "Model generates SQL"],
        ["finetuning/harness/scorer.py", "Execution-accuracy (EX) scoring"],
        ["finetuning/harness/run_baseline.py", "Run + score a prompt-only baseline"],
        ["finetuning/harness/check_gold.py", "Check that gold SQL runs"],
        ["finetuning/train/make_sft_data.py", "Build training records"],
        ["finetuning/train/train_qlora.py", "Train the QLoRA adapter"],
        ["finetuning/train/eval_adapter.py", "Score the adapter on dev_eval"],
        ["finetuning/configs/base.yaml", "Frozen settings"],
        ["docs/PROTOCOL.md", "Stage A protocol"],
      ],
      flags: [],
      sources: ["LOG 2026-10-22 … 2026-10-24 (Steps 1–5)"],
    },

    {
      id: "stage-b",
      name: "Stage B — EHRSQL hospital-records fine-tuning",
      layer: "built",
      status: "in_progress",
      summary: "Same pipeline on one realistic domain (MIMIC-III hospital records), plus questions the database cannot answer. Final exam done; a confidence cut-off now lets the adapter refuse, and adapter + cut-off is the current incumbent (confirmed once on test, report only).",
      what: "Runs the Stage A pipeline on EHRSQL (MIMIC-III) with a safety rule: an impossible question must get exactly ABSTAIN. Four setups were compared and given one final exam on the untouched test split. Phase 3b step 1 then let the adapter refuse: answers it was unsure about become ABSTAIN.",
      why: "Spider is generic. A real domain shows whether fine-tuning helps on one organization's own database, and whether the model refuses questions it cannot answer.",
      input: [
        "EHRSQL v1.5.0 MIMIC-III official splits: train 9,318 · valid 1,122 (362 impossible) · test 1,786 (588 impossible)",
        "mimic_iii.sqlite database",
        "QLoRA adapter trained on 8,459 train records (500 held out as a tuning slice)",
      ],
      steps: [
        "Load the official split (common/datasets/ehrsql.py)",
        "Build the prompt: Prompt B (frozen), or Prompt C = Prompt B + 5 similar training examples (BM25)",
        "Model writes SQL or ABSTAIN: base model, adapter, or two-step (Prompt B decides, adapter writes)",
        "Clean the output, keeping the ABSTAIN contract",
        "Phase 3b (optional): save each answer's token confidence; offline, answers with max token entropy > 1.0838 (set on the 500-question held-out slice) become ABSTAIN",
        "Scorer v2: apply EHRSQL's official SQL rewrite to gold and predicted SQL, then run both",
        "Score: answerable EX, valid SQL, correct abstention, unsafe answers",
      ],
      output: [
        "Result JSON per run in results/",
        "Per-question lines: id, is_impossible, correct, valid, error_type, unsafe_answer, unnecessary_abstention (+ route, router_sql for two-step; confidence with --save-confidence)",
        "Report-only files: research metrics, final-exam comparison, error samples",
      ],
      example: {
        source: "results/predictions/phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_test_offline.jsonl, line 1",
        input: "Question: “What is the method of fluconazole intake?” (answerable, test split)",
        process: [
          "Step 1 — Prompt B (adapter off) writes SQL with invented joins, so the question is answered, not refused: route = writer",
          "Step 2 — the adapter writes: select distinct prescriptions.route from prescriptions where prescriptions.drug = 'fluconazole'",
          "Scorer v2 runs it and the gold SQL: same rows",
        ],
        output: "correct: true · route: \"writer\" · unsafe_answer: false",
      },
      results: [
        ["Final exam (test, scorer v2)", "answerable EX · correct ABSTAIN / 588 · unsafe"],
        ["Prompt B", "2.0% (24/1,198) · 232 · 356"],
        ["Prompt C (k 5)", "24.0% (287/1,198) · 212 · 376"],
        ["Adapter", "73.7% (883/1,198) · 0 · 588"],
        ["Two-step (winner)", "66.9% (802/1,198) · 232 · 356 — beats Prompt B, p 1.2e-232"],
        ["Same setups on valid", "2.1% · 25.0% · 71.7% · 66.6% (stable)"],
        ["Cost (T4, median per question)", "Prompt B 7.2 s · Prompt C 7.3 s · adapter 10.7 s · two-step 17.2 s"],
        ["Phase 3b on valid (EX · correct ABSTAIN / 362 · unsafe)", "two-step 506/760 · 222 · 140"],
        ["Adapter + confidence cut-off (incumbent)", "540/760 · 237 · 125 — gate vs two-step: ready_for_human_review (535 vs 505/741), accepted"],
        ["Two-step + cut-off", "502/760 · 296 · 66 — gate: reject (no EX gain)"],
        ["Confidence separation (valid)", "impossible questions more unsure than answerable: AUROC 0.902"],
        ["Adapter + cut-off on test (report only, then test closed)", "862/1,198 (72.0%) · 387/588 · 201 — would beat two-step (802 · 232 · 356), p 4.6e-11"],
      ],
      parts: [
        { name: "B0 Dataset chosen, protocol frozen", status: "completed", note: "2026-10-28" },
        { name: "B1 Loader + abstention scorer", status: "completed", note: "2026-10-28" },
        { name: "B2 Baselines; Prompt B frozen; test baseline", status: "completed", note: "2026-11-05 / 11-09" },
        { name: "Scorer v2 (EHRSQL's official SQL rewrite)", status: "completed", note: "2026-12-12" },
        { name: "Phase 3: adapter trained, valid exam, gate (reject, R5)", status: "completed", note: "2026-12-13" },
        { name: "Phase 4: Prompt C retrieval, valid exam, gate (reject, R5)", status: "completed", note: "2026-12-13" },
        { name: "Research metrics (EHRSQL-paper style)", status: "completed", note: "2026-12-17" },
        { name: "Phase 5: two-step setup (ready_for_human_review, accepted)", status: "completed", note: "2026-12-20" },
        { name: "Phase 6: freeze for the final exam", status: "completed", note: "2026-12-20" },
        { name: "Phase 7: final exam on test (two-step wins)", status: "completed", note: "2026-12-21" },
        { name: "Phase 3b step 1: confidence cut-off (adapter + cut-off accepted as incumbent)", status: "completed", note: "2026-12-24" },
        { name: "Report-only test run of the incumbent (would win; test closed)", status: "completed", note: "2026-12-25" },
        { name: "Phase 3b step 2: train with generated impossible questions", status: "planned", note: "postponed by the user 2026-12-24 (GPU time); draft spec only" },
        { name: "Small-organization test: do generated pairs help?", status: "in_progress", note: "built 2027-01-02; no model trained yet", unverified: true },
        { name: "B4 Optional 7B comparison", status: "planned", note: "optional" },
      ],
      connections: {
        from: [
          { id: "common", what: "SQL runner, schema reader, EHRSQL loader", built: true },
          { id: "validation", what: "accepted training examples — not connected: Stage B3 keeps all 8,959 records (decision 2026-12-09). The small-organization test will use this link first, with 59 approved generated pairs", built: false },
        ],
        to: [{ id: "gatekeeper", what: "prediction files (results/predictions/)", built: true }],
      },
      files: [
        ["common/datasets/ehrsql.py", "Load + validate the official split files"],
        ["finetuning/harness/ehrsql_prompts.py", "Prompt A/B/C for EHRSQL"],
        ["finetuning/harness/ehrsql_retrieval.py", "BM25 store of 8,459 training examples (Prompt C)"],
        ["finetuning/harness/ehrsql_output.py", "Clean model output, keep ABSTAIN"],
        ["finetuning/harness/ehrsql_rewrite.py", "EHRSQL's official SQL rewrite (scorer v2)"],
        ["finetuning/harness/ehrsql_scorer.py", "EX + abstention scoring"],
        ["finetuning/harness/run_ehrsql_baseline.py", "Run one setup (prompt, adapter, two-step --router B)"],
        ["finetuning/harness/rescore_ehrsql.py", "Re-score saved predictions with scorer v2"],
        ["finetuning/harness/combine_router.py", "Build the two-step result from two saved runs"],
        ["finetuning/harness/research_metrics.py", "EHRSQL-paper style scores (report only)"],
        ["finetuning/harness/final_exam_compare.py", "Winning rule on test (imports the Gatekeeper's McNemar test)"],
        ["finetuning/harness/error_sample.py", "Reproducible error-analysis samples"],
        ["finetuning/harness/generate.py", "Greedy generation; token confidence (Phase 3b)"],
        ["finetuning/harness/apply_confidence.py", "Set the cut-off on the slice; turn unsure answers into ABSTAIN"],
        ["finetuning/train/make_ehrsql_sft_data.py", "Build training records"],
        ["finetuning/train/train_ehrsql_qlora.py", "Train the EHRSQL adapter"],
        ["finetuning/configs/ehrsql.yaml", "Settings, scorer version"],
        ["docs/STAGE_B_PROTOCOL.md", "Stage B protocol"],
        ["docs/PHASE6_FREEZE.md", "Rules fixed before the final exam"],
        ["docs/PHASE7_REPORT.md", "Final exam report"],
        ["docs/PHASE3B_CONFIDENCE_SPEC.md", "Phase 3b step 1: confidence cut-off (spec)"],
        ["docs/PHASE3B_REPORT.md", "Phase 3b report, including the report-only test run"],
        ["docs/SMALL_ORG_SPEC.md", "Small-organization test: sets, rules, limits"],
        ["finetuning/train/make_small_org_data.py", "Small-organization test: the 9 training files"],
        ["finetuning/harness/run_small_org.py", "Small-organization test: test one model on valid"],
        ["finetuning/harness/small_org_report.py", "Small-organization test: differences and fixed rules"],
      ],
      flags: [
        { kind: "gap", text: "Refusal is improved, not solved: with the confidence cut-off the adapter still answers 125 of 362 impossible valid questions (201 of 588 on test). Phase 3b step 2 (generated impossible questions, postponed) could close more of the gap." },
        { kind: "todo", text: "The frozen 256-token output limit cuts off about 55 of the adapter's test answers; raising it needs its own spec." },
      ],
      sources: ["LOG 2026-10-28 … 2026-12-21 (Stage B, Phases 3–7)", "docs/PHASE7_REPORT.md"],
    },

    {
      id: "common",
      name: "Shared SQL and dataset code",
      layer: "built",
      status: "completed",
      summary: "Read-only SQL runner, schema reader and EHRSQL loader, shared by fine-tuning and the Validation Agent.",
      what: "Three small modules every part reuses instead of writing its own: run one SQL query safely, read a database's tables, load EHRSQL splits.",
      why: "One safe SQL runner means every score and every check runs SQL the same way (read-only, one statement, time limit).",
      input: ["An SQL string + a SQLite file", "A SQLite file (for its schema)", "The EHRSQL data folder"],
      steps: [
        "executor.py: allow only one SELECT / WITH statement",
        "Open the database read-only (mode=ro), run with a 10 s limit",
        "Return rows, or an error category",
        "schema.py: read tables and columns from sqlite_master",
        "ehrsql.py: find split files (nested or flat layout), check fields",
      ],
      output: ["Query rows or error category", "Schema text for prompts", "Validated EHRSQL records"],
      example: null,
      exampleNote: "No standalone example: this code runs inside the Stage A, Stage B and Validation examples.",
      parts: [],
      connections: {
        from: [],
        to: [
          { id: "stage-a", what: "used by the Spider harness and trainers", built: true },
          { id: "stage-b", what: "used by the EHRSQL harness and trainers", built: true },
          { id: "validation", what: "schema reader, statement rules, EHRSQL paths", built: true },
          { id: "data-generation", what: "SQL runner, schema reader", built: true },
        ],
      },
      files: [
        ["common/sql/executor.py", "Run one read-only query with a timeout"],
        ["common/sql/schema.py", "Read a database schema"],
        ["common/datasets/ehrsql.py", "Load the EHRSQL split files"],
      ],
      flags: [],
      sources: ["LOG 2026-12-08 (Repository layout)", "imports checked in source code"],
    },

    {
      id: "validation",
      name: "Validation Agent",
      survey: "E2",
      layer: "built",
      status: "completed",
      summary: "Checks every Text-to-SQL example before use and labels it accepted, rejected or needs_review.",
      what: "Reads a dataset, runs a chain of checks on each question + SQL pair, and labels it. It reports; it never changes the data or “fixes” gold SQL.",
      why: "Broken examples teach broken SQL, and broken gold answers give wrong scores. The survey notes that reference SQL itself can be wrong.",
      input: ["A dataset file (Spider JSON or an EHRSQL split)", "The SQLite databases", "validation.yaml (check settings)"],
      steps: [
        "adapters.py: rewrite records into one shape, role train / test",
        "integrity.py: fields present, one read-only statement, unique IDs",
        "Database check: file exists, opens, has tables",
        "Text2SQL Dataset Analyzer (pinned f6ff1cc) on a temp copy: syntax → question/SQL consistency → antipatterns → execution (10 s)",
        "verdict.py: six checks → accepted / rejected / needs_review",
      ],
      output: [
        "validation_reports/<run>/results.jsonl + summary.json (git-ignored)",
        "Summary copy in results/YYYY-MM-DD_validation_*.json",
      ],
      example: {
        source: "results/2026-12-08_validation_ehrsql_valid_full_phase1.json, rejected_ids: ehrsql_valid_3cbeeac1a4b9e51d407aab16 (record details in the git-ignored validation_reports/ folder)",
        input: "Question: “Did patient 5828 have normal arterial BP [systolic] yesterday?” · gold SQL uses … between systolic_bp_lower and systolic_bp_upper …",
        process: ["Integrity: passed", "SQL parses", "Execution on mimic_iii.sqlite: no such column: systolic_bp_lower"],
        output: "status: rejected · error: UNKNOWN_COLUMN (one of Stage B's 4 known gold failures)",
      },
      results: [
        ["EHRSQL valid (1,122)", "1,103 accepted · 15 needs_review · 4 rejected"],
        ["EHRSQL test (1,786)", "1,750 · 32 · 4"],
        ["EHRSQL train (9,318)", "9,090 · 149 · 79"],
        ["Spider dev_eval (300)", "290 · 10 · 0"],
        ["Planted errors stopped (MIMIC-III / Spider)", "broken SQL 100% / 100% · wrong meaning 4.9% / 22.1% · wrong question 5.7% / 9.8%"],
        ["Clean pairs stopped by mistake", "2.0% / 4.0% (500 pairs each)"],
        ["Confidence filter, MIMIC-III only", "broken SQL 20.0% · wrong meaning 19.1% · wrong question 53.4% · clean pairs 4.8%"],
        ["Wrong pairs left if 20% of the input is wrong (MIMIC-III)", "Validation Agent 14.5% · execution 14.7% · non-empty result 12.8% · confidence 16.4%"],
        ["Hand check of clean training pairs", "45 of 50 correct"],
        ["Train/test overlap (8,459 training pairs → valid)", "same question 2/1,122 · same SQL 117/760 · same SQL pattern 706/760"],
      ],
      parts: [
        { name: "M1 Deterministic validation", status: "completed", note: "2026-12-08" },
        { name: "M2a SQLDriller label check", status: "dropped", note: "dropped 2026-12-08" },
        { name: "M2b Train/test overlap check (report only)", status: "completed", note: "2026-12-25" },
        { name: "E2 experiment: planted errors, several filters compared", status: "completed", note: "2027-01-02" },
        { name: "M3 Version 2: meaning check (round trip), empty-result flag", status: "planned", note: "next; spec not written yet" },
      ],
      connections: {
        from: [
          { id: "common", what: "schema reader, statement rules, EHRSQL paths", built: true },
          { id: "data-generation", what: "generated pairs, checked before the user reads them", built: true },
        ],
        to: [
          { id: "gate-sets", what: "accepted IDs of the valid / dev_eval splits", built: true },
          { id: "stage-b", what: "accepted training examples — not connected (decision 2026-12-09); the small-organization test will use it first", built: false },
        ],
      },
      files: [
        ["agentic_pipeline/agents/validation/run_validation.py", "Command line; runs the whole chain"],
        ["agentic_pipeline/agents/validation/adapters.py", "Spider / EHRSQL → one record shape"],
        ["agentic_pipeline/agents/validation/integrity.py", "Record integrity checks"],
        ["agentic_pipeline/agents/validation/verdict.py", "Check results → final label"],
        ["agentic_pipeline/agents/validation/validation.yaml", "Check settings"],
        ["agentic_pipeline/agents/validation/docs/DATA_CONTRACT.md", "Input/output format, codes (authoritative)"],
        ["agentic_pipeline/agents/validation/docs/PLAN.md", "Approach and milestones"],
        ["agentic_pipeline/agents/validation/leakage.py", "Overlap between training and test data"],
        ["agentic_pipeline/agents/validation/noise.py", "E2 experiment: plants one known error per pair"],
        ["agentic_pipeline/agents/validation/run_noise.py", "E2 experiment: runs the filters, writes the report"],
        ["agentic_pipeline/agents/validation/score_confidence.py", "E2 experiment: confidence filter (Kaggle)"],
        ["agentic_pipeline/agents/validation/docs/NOISE_EXPERIMENT_SPEC.md", "E2 experiment: errors, filters, rules"],
      ],
      flags: [
        { kind: "gap", text: "The agent stops broken SQL but misses most SQL that runs with the wrong meaning (4.9% stopped on MIMIC-III). Version 2 with a round-trip check is planned." },
      ],
      sources: ["LOG 2026-12-06, 2026-12-08 (M1, rule decisions, Phase 1)", "LOG 2026-12-25 (M2b)", "LOG 2027-01-01, 2027-01-02 (noise experiment)", "results/2027-01-02_noise_experiment_mimic_iii.json"],
    },

    {
      id: "gate-sets",
      name: "Frozen gate sets",
      layer: "built",
      status: "completed",
      summary: "Fixed lists of validated question IDs every new model is tested on. Never used for training.",
      what: "The “fixed exam”: the IDs of the questions the Validation Agent accepted, frozen in a file so every comparison uses the same questions.",
      why: "If the questions changed between rounds, a score change could come from easier questions, not a better model.",
      input: ["Validation results.jsonl for EHRSQL valid / Spider dev_eval"],
      steps: ["Keep only accepted records", "Split into answerable and impossible", "Save IDs with source run, commit and date"],
      output: [
        "results/2026-12-08_gate_set_ehrsql_valid.json — 741 answerable + 362 impossible",
        "results/2026-12-09_gate_set_spider_dev_eval.json — 290 (development only)",
      ],
      example: {
        source: "results/2026-12-08_gate_set_ehrsql_valid.json",
        input: "EHRSQL valid: 1,122 validated records",
        process: ["1,103 accepted", "19 excluded: 4 rejected + 15 needs_review", "Accepted split by is_impossible"],
        output: "741 answerable IDs + 362 impossible IDs",
      },
      parts: [],
      connections: {
        from: [{ id: "validation", what: "accepted IDs", built: true }],
        to: [{ id: "gatekeeper", what: "the fixed list of questions to compare on", built: true }],
      },
      files: [
        ["results/2026-12-08_gate_set_ehrsql_valid.json", "EHRSQL gate set"],
        ["results/2026-12-09_gate_set_spider_dev_eval.json", "Spider development gate set"],
      ],
      flags: [
        { kind: "gap", text: "The script that generated the gate sets was a one-off and is not stored in the repository. Each file records its source run instead." },
      ],
      sources: ["LOG 2026-12-08 (Phase 1)", "LOG 2026-12-09 (Gatekeeper)"],
    },

    {
      id: "gatekeeper",
      name: "Gatekeeper",
      survey: "E3",
      layer: "built",
      status: "completed",
      summary: "Decides whether a new model may replace the current one. Never promotes by itself.",
      what: "Compares the current model (incumbent) and a new model (candidate) question by question on a gate set, then applies 5 rules.",
      why: "A new model can score higher on average while breaking questions the old one got right. The gate catches that before a switch.",
      input: [
        "Incumbent prediction file (.jsonl)",
        "Candidate prediction file (.jsonl)",
        "A gate set (.json)",
        "gatekeeper.yaml (pass marks)",
      ],
      steps: [
        "Load both files, match lines to gate-set IDs; refuse test files",
        "Exclude questions whose gold SQL failed in either file",
        "Count fixed (old ✗ → new ✓) and regressed (old ✓ → new ✗)",
        "Rules: R1 EX +1 pp · R2 McNemar p < 0.05 · R3 ≤ 5% regressed · R4 protected set · R5 no more unsafe answers",
        "All pass → ready_for_human_review; any fail → reject",
      ],
      output: [
        "results/YYYY-MM-DD_gate_<name>.json: decision, each rule, fixed / regressed / new-unsafe IDs, file hashes",
      ],
      example: {
        source: "results/2026-12-09_gate_spider_1.5b_promptB_vs_adapter.json",
        input: "Old: 1.5B Prompt B · New: 1.5B + adapter · Spider gate set (290)",
        process: ["Correct: 174 → 175", "Fixed 37, regressed 36 (12.4%)", "McNemar p = 0.5"],
        output: "decision: reject · failed R1, R2, R3",
      },
      results: [
        ["Spider 1.5B Prompt B → adapter", "reject (37 fixed / 36 regressed)"],
        ["Spider 7B Prompt B → adapter", "reject (24 / 23)"],
        ["EHRSQL Prompt A → Prompt B (scorer v2)", "reject (2 / 6; unsafe 268 → 140)"],
        ["EHRSQL Prompt B → adapter", "reject on R5 (525 / 1; unsafe 140 → 362)"],
        ["EHRSQL Prompt B → Prompt C", "reject on R5 (179 / 5; unsafe 140 → 191)"],
        ["EHRSQL Prompt B → two-step", "ready_for_human_review (490 / 1; unsafe 140 → 140); regressed question reviewed and accepted"],
      ],
      parts: [
        { name: "Gate: rules R1–R5", status: "completed", note: "2026-12-09, 54 tests (55 today)" },
        { name: "First candidate to pass all rules (two-step setup)", status: "completed", note: "2026-12-20" },
        { name: "Rollback and retry", status: "planned", note: "no deployed model yet" },
        { name: "E3 evaluation across rounds", status: "planned", note: "needs several training rounds" },
        { name: "Protected set filled", status: "planned", note: "from analyst corrections (E4)" },
      ],
      connections: {
        from: [
          { id: "gate-sets", what: "fixed question list", built: true },
          { id: "stage-a", what: "Spider prediction files", built: true },
          { id: "stage-b", what: "EHRSQL prediction files", built: true },
          { id: "feedback", what: "protected questions (R4)", built: false },
        ],
        to: [{ id: "deployment", what: "promote the candidate (no deployed model exists yet)", built: false }],
      },
      files: [
        ["agentic_pipeline/agents/gatekeeper/gate.py", "Matching, rules R1–R5, McNemar"],
        ["agentic_pipeline/agents/gatekeeper/run_gate.py", "Command line, result file"],
        ["agentic_pipeline/agents/gatekeeper/gatekeeper.yaml", "Pass marks (thresholds)"],
        ["agentic_pipeline/agents/gatekeeper/docs/SPEC.md", "Approved spec"],
        ["agentic_pipeline/agents/gatekeeper/tests/test_gate.py", "Rule tests"],
        ["agentic_pipeline/agents/gatekeeper/tests/test_run_gate.py", "Command-line tests"],
      ],
      flags: [
        { kind: "question", text: "Open question: should fewer unsafe answers count towards promotion? Today Prompt A → Prompt B (unsafe 268 → 140) is rejected." },
      ],
      sources: ["LOG 2026-12-09 (Gatekeeper)", "LOG 2026-12-13 … 2026-12-20 (gates of Phases 3–5)", "agentic_pipeline/agents/gatekeeper/docs/SPEC.md"],
    },

    {
      id: "data-generation",
      name: "Data generation",
      survey: "E1",
      layer: "built",
      status: "in_progress",
      summary: "A local Qwen 7B model writes new question + SQL pairs for the hospital database; automatic checks and a person decide which ones are kept. Paused with 59 approved pairs.",
      what: "Writes the SQL first, runs it, then writes the question it answers. A round-trip check asks the model to write the SQL again from the question alone: the answer and the conditions must match.",
      why: "Generic datasets do not match an organization's own tables and habits, and writing pairs by hand takes expert time.",
      input: [
        "mimic_iii.sqlite database and a description of each column",
        "8,459 EHRSQL training pairs, used as style examples",
        "data_generation.yaml (settings)",
      ],
      steps: [
        "Build a prompt: schema, difficulty, three example pairs",
        "Qwen2.5-Coder-7B (4-bit, Kaggle) writes one SQL query",
        "SQL filter: it runs, returns something useful, has a new pattern and names an event",
        "The model writes 5 questions; the most typical one that names the year is kept",
        "Round trip: 3 tries to write the SQL from the question; the same answer and the same conditions are needed",
        "Validation Agent: accepted pairs only",
        "Overlap filter: drop pairs already in train, valid or the held-out slice",
        "A person reads the pairs; only those marked correct are used",
      ],
      output: [
        "data/generated/<run>/ (git-ignored: holds hospital values)",
        "59 pairs approved by the user: 30 from pilot 1, 29 from pilot 2",
      ],
      example: null,
      exampleNote: "No example is shown: generated pairs contain hospital values and this repository is public.",
      results: [
        ["Pilot 1 (300 prompts)", "56 final pairs · 30 of 50 read were correct (60%)"],
        ["Pilot 2 (700 prompts, stricter checks)", "37 final pairs · 29 of 37 were correct (78.4%); the rule asked for 90%"],
        ["Model time per final pair", "157 s (pilot 1) · 493 s (pilot 2)"],
        ["Stricter round-trip check on real pairs", "accepts 82 of 100 correct · 0 of 100 random wrong · 3 of 98 similar wrong"],
        ["Generator comparison (same 40 prompts)", "Qwen2.5-Coder-7B 8 final pairs · Qwen3.5-9B 1"],
      ],
      parts: [
        { name: "Spec and build steps 1–4", status: "completed", note: "2026-12-26" },
        { name: "Small Kaggle tests; model choice; float16", status: "completed", note: "2026-12-26 … 12-30" },
        { name: "Pilot 1 (failed the 90% rule)", status: "completed", note: "2027-01-01" },
        { name: "Stricter checks; pilot 2 (failed the 90% rule)", status: "completed", note: "2027-01-02" },
        { name: "Human review as the final check", status: "completed", note: "decision 2027-01-02; 59 approved pairs" },
        { name: "Proof that the pairs improve the SQL model", status: "in_progress", note: "small-organization test, first run pending", unverified: true },
        { name: "More pairs", status: "planned", note: "only with spare GPU time" },
      ],
      connections: {
        from: [
          { id: "common", what: "SQL runner, schema reader", built: true },
          { id: "feedback", what: "focused retraining data", built: false },
        ],
        to: [{ id: "validation", what: "generated pairs, checked before the user reads them", built: true }],
      },
      files: [
        ["agentic_pipeline/agents/data_generation/run_generation.py", "Steps 1–5 on Kaggle; resumable"],
        ["agentic_pipeline/agents/data_generation/run_filter.py", "Steps 6–7 locally; writes the review sheet"],
        ["agentic_pipeline/agents/data_generation/prompts.py", "SQL, question and round-trip prompts"],
        ["agentic_pipeline/agents/data_generation/sql_filter.py", "Keeps useful SQL"],
        ["agentic_pipeline/agents/data_generation/questions.py", "Picks the most typical question"],
        ["agentic_pipeline/agents/data_generation/round_trip.py", "Same answer and same conditions"],
        ["agentic_pipeline/agents/data_generation/llm.py", "Local model calls"],
        ["agentic_pipeline/agents/data_generation/data_generation.yaml", "Settings"],
        ["agentic_pipeline/agents/data_generation/docs/SPEC.md", "Approved spec and decisions"],
      ],
      flags: [
        { kind: "gap", text: "Automatic checks alone reach 78% correct pairs, so a person must read every pair before it is used." },
        { kind: "gap", text: "Whether the pairs improve the SQL model is not known yet; the small-organization test will measure it." },
      ],
      sources: ["LOG 2026-12-25 … 2027-01-02 (E1)", "agentic_pipeline/agents/data_generation/docs/SPEC.md"],
    },

    // ------------------------------------------------------------ PROPOSED (survey only)
    {
      id: "deployment",
      name: "Deployed local model",
      layer: "proposed",
      status: "planned",
      summary: "Survey proposal: the promoted model answers analysts' questions locally.",
      what: "Would serve the promoted small model on local hardware so analysts can ask questions about their database.",
      why: "Local serving keeps the database private and avoids per-question API costs.",
      input: ["Analyst question + schema (proposed)"],
      steps: ["Not built: today models only run inside Kaggle evaluation runs"],
      output: ["SQL / answer; failures and corrections go to Feedback (proposed)"],
      example: null,
      exampleNote: "Not built yet.",
      parts: [],
      connections: {
        from: [{ id: "gatekeeper", what: "promoted model", built: false }],
        to: [{ id: "feedback", what: "failures and corrections", built: false }],
      },
      files: [],
      flags: [],
      sources: ["Survey §VI-B 4"],
    },
    {
      id: "feedback",
      name: "Analyst feedback",
      survey: "E4",
      layer: "proposed",
      status: "planned",
      summary: "Survey proposal: analysts' corrections label earlier failures and guide the next training round.",
      what: "Would collect corrections from real users and turn them into new examples, which pass through Data generation and Validation.",
      why: "Adapts the model to changing needs after deployment.",
      input: ["Failures and analyst corrections (proposed)"],
      steps: ["Not built: no design or code yet"],
      output: ["New examples; protected questions for the Gatekeeper (proposed)"],
      example: null,
      exampleNote: "Not built yet.",
      parts: [],
      connections: {
        from: [{ id: "deployment", what: "failures and corrections", built: false }],
        to: [
          { id: "data-generation", what: "focused retraining data", built: false },
          { id: "gatekeeper", what: "protected questions (R4)", built: false },
        ],
      },
      files: [],
      flags: [],
      sources: ["Survey §VI-B 6", "HANDOFF §4: not before phases 1–5"],
    },
    {
      id: "orchestration",
      name: "API orchestration, local training and serving",
      survey: "E5",
      layer: "proposed",
      status: "planned",
      summary: "Survey proposal: cloud-API agents coordinate the loop; training and serving stay local.",
      what: "Describes how the agents would be run: external LLM APIs see only approved metadata; database contents stay local.",
      why: "Privacy and cost: no database rows (e.g. MIMIC-III) leave the organization.",
      input: ["Approved metadata only (proposed)"],
      steps: ["Not built: no design or code yet"],
      output: ["Audited API usage; local training and serving (proposed)"],
      example: null,
      exampleNote: "Not built yet.",
      parts: [],
      connections: { from: [], to: [] },
      files: [],
      flags: [],
      sources: ["Survey §VI-B 7", "HANDOFF §4: not before phases 1–5"],
    },
  ],

  // Architecture diagram on the Map tab. Logical canvas in pixels; node = box centre.
  // Every `to` connection above needs one edge here ("from>to"), and nothing else.
  layout: {
    width: 1400,
    height: 600,
    node: { w: 180, h: 84 },
    nodes: {
      "data-generation": [140, 110],
      "validation": [420, 110],
      "gate-sets": [700, 110],
      "gatekeeper": [980, 110],
      "deployment": [1260, 110],
      "orchestration": [140, 330],
      "stage-a": [700, 300],
      "feedback": [1260, 330],
      "common": [420, 430],
      "stage-b": [980, 430],
    },
    regions: [
      { label: "Fine-tuning experiments (run on Kaggle)", x: 590, y: 240, w: 500, h: 250 },
    ],
    edges: {
      "data-generation>validation": { label: "pairs" },
      "validation>gate-sets": { label: "accepted IDs" },
      "validation>stage-b": { label: "accepted training examples (not connected)", via: [[500, 200], [930, 200], [930, 392]], labelAt: [620, 200] },
      "gate-sets>gatekeeper": { label: "fixed question list" },
      "gatekeeper>deployment": { label: "promote" },
      "deployment>feedback": { label: "failures, corrections" },
      "feedback>data-generation": { label: "retraining data", via: [[1260, 560], [14, 560], [14, 110]] },
      "feedback>gatekeeper": { label: "protected questions" },
      "common>data-generation": { label: "SQL runner, schema", via: [[280, 430], [280, 180]], labelAt: [280, 250] },
      "common>validation": { label: "schema, SQL rules" },
      "common>stage-a": { label: "SQL runner, schema" },
      "common>stage-b": { label: "SQL runner, EHRSQL loader" },
      "stage-a>gatekeeper": { label: "Spider predictions", labelAt: [800, 232] },
      "stage-b>gatekeeper": { label: "EHRSQL predictions" },
    },
  },

  // Flow tab: guided walk-through of BUILT functionality only, on the Map diagram.
  // `focus` = built features to highlight; `edges` = layout edge keys ("from>to").
  // Built/proposed for each edge is read from the features' connections.
  walkthrough: {
    intro: "Follow the EHRSQL questions, and the new generated pairs, through the work already in place.",
    steps: [
      {
        title: "Check every question",
        focus: ["validation"],
        edges: ["common>validation"],
        input: "1,122 EHRSQL questions and their reference SQL.",
        what: "Checks that each question has valid, relevant SQL and that it runs safely.",
        output: "1,103 accepted, 15 need review, and 4 rejected because their reference SQL is broken.",
        source: "results/2026-12-08_validation_ehrsql_valid_full_phase1.json",
      },
      {
        title: "Keep a fixed question set",
        focus: ["gate-sets"],
        edges: ["validation>gate-sets"],
        input: "The 1,103 accepted questions from step 1.",
        what: "Save the accepted questions as a fixed set for checking future models.",
        output: "741 answerable questions and 362 that cannot be answered.",
        source: "results/2026-12-08_gate_set_ehrsql_valid.json",
      },
      {
        title: "Run the four setups",
        focus: ["stage-b"],
        edges: ["common>stage-b", "validation>stage-b"],
        input: "The 1,122 valid questions. Runs on Kaggle.",
        what: "Prompt B, Prompt C (5 similar examples), the fine-tuned adapter, and the two-step setup (Prompt B decides, adapter writes) each answer every question; scorer v2 checks each answer.",
        output: "Answerable EX on valid: Prompt B 16/760 · Prompt C 190/760 · adapter 545/760 · two-step 506/760.",
        note: "Training uses the original dataset, not the question review results. That connection is still only a proposal.",
        source: "results/predictions/phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_valid.jsonl",
      },
      {
        title: "Gate each candidate",
        focus: ["gatekeeper"],
        edges: ["gate-sets>gatekeeper", "stage-b>gatekeeper"],
        input: "Each candidate's answers, Prompt B's answers, and the fixed question set.",
        what: "Compares answers one by one with rules R1–R5. The adapter and Prompt C fix many answers but give more unsafe answers (R5).",
        output: "Two-step: ready_for_human_review (490 fixed, 1 regressed, unsafe 140 → 140). The person reviewed the regressed question and accepted it.",
        source: "results/2026-12-20_gate_ehrsql_1.5b_promptB_vs_routerB_adapter_valid.json",
      },
      {
        title: "Final exam on test",
        focus: ["stage-b"],
        edges: ["common>stage-b"],
        input: "The untouched test split (1,786 questions), rules fixed beforehand in docs/PHASE6_FREEZE.md.",
        what: "All four setups answer test once; a report-only script applies the winning rule (better EX by McNemar, no more unsafe answers).",
        output: "Two-step wins: 802/1,198 vs Prompt B 24/1,198, p 1.2e-232, unsafe 356 = 356. Later, one report-only run of the Phase 3b incumbent: 862/1,198, unsafe 201; test is now closed.",
        source: "results/2026-12-21_final_compare_test_promptB_vs_routerB_adapter.json",
      },
      {
        title: "Hold back unsure answers",
        focus: ["stage-b", "gatekeeper"],
        edges: ["stage-b>gatekeeper", "gate-sets>gatekeeper"],
        input: "The adapter's valid answers with each answer's token confidence, and a cut-off set beforehand on 500 held-out training questions.",
        what: "Answers where the adapter was badly unsure at some token (max entropy > 1.0838) become ABSTAIN; the Gatekeeper compares this with the two-step setup.",
        output: "Refuses 237 of 362 impossible and 45 of 760 answerable valid questions; gate set 535/741 vs 505/741, unsafe 125 vs 140: ready_for_human_review, accepted as the new incumbent.",
        source: "results/2026-12-24_gate_ehrsql_1.5b_routerB_adapter_vs_adapter_confidence_valid.json",
      },
      {
        title: "Write new training pairs",
        focus: ["data-generation", "validation"],
        edges: ["common>data-generation", "data-generation>validation"],
        input: "The hospital database and example pairs from the training set. Pilot 2 used 700 prompts on Kaggle.",
        what: "A local 7B model writes SQL, then a question for it. The round-trip check, the Validation Agent and an overlap filter remove weak pairs; a person reads the rest.",
        output: "Pilot 2: 700 prompts → 37 final pairs → 29 correct. With pilot 1, 59 approved pairs.",
        source: "docs/LOG.md",
      },
      {
        title: "Test the checks with planted errors",
        focus: ["validation"],
        edges: ["common>validation"],
        input: "500 hospital and 500 Spider training pairs, copied with one known error each (7,594 wrong pairs).",
        what: "Runs each filter and counts how many wrong pairs it stops and how many good ones it loses.",
        output: "The Validation Agent stops all broken SQL but only 4.9% of wrong-meaning SQL on the hospital data. A meaning check is the next improvement.",
        source: "results/2027-01-02_noise_experiment_local_filters_both_sets.json",
      },
      {
        title: "What happens next",
        focus: ["stage-b", "validation"],
        edges: ["validation>stage-b", "gatekeeper>deployment", "feedback>gatekeeper"],
        input: "59 approved generated pairs and 100 real pairs.",
        what: "The small-organization test trains small models with and without the generated pairs. Then come Validation Agent version 2, retry and rollback for the Gatekeeper, and small versions of feedback and orchestration.",
        output: "Not measured yet: the scripts are built, but no model has been trained for this test.",
        note: "Dashed parts are planned, not built.",
        source: "docs/LOG.md",
      },
    ],
  },

  // Project-wide discrepancies found while checking sources.
  flags: [
  ],

  // History tab. Entries are GENERATED from docs/LOG.md into history.js
  // (run build_history.py). Here: only the grouping into milestones and a
  // short project-map note per entry, keyed by the exact LOG heading.
  // `arch` = one-line architecture impact (a summary, labelled as such).
  // Milestone `status`: completed only when everything in it is done.
  milestones: [
    { id: "stage-a", title: "Spider pipeline", status: "completed" },
    { id: "stage-b01", title: "EHRSQL data setup", status: "completed" },
    { id: "stage-b2", title: "EHRSQL baseline tests", status: "completed" },
    { id: "stage-b3", title: "EHRSQL training prep", status: "completed" },
    { id: "validation-start", title: "Question checker", status: "completed" },
    { id: "docs", title: "Project notes", status: "completed" },
    { id: "validation-m1", title: "Question checks on real data", status: "completed" },
    { id: "layout", title: "Code reorganization", status: "completed" },
    { id: "phase1", title: "EHRSQL questions reviewed", status: "completed" },
    { id: "phase2", title: "Model comparison tool", status: "completed" },
    { id: "phase3", title: "Adapter trained and tested", status: "completed" },
    { id: "phase4", title: "Retrieval prompt (Prompt C)", status: "completed" },
    { id: "metrics", title: "Research metrics", status: "completed" },
    { id: "phase5", title: "Two-step setup", status: "completed" },
    { id: "phase6", title: "Freeze for the final exam", status: "completed" },
    { id: "phase7", title: "Final exam on test", status: "completed" },
    { id: "phase3b", title: "Teaching the model to refuse", status: "completed" },
    { id: "overlap", title: "Train/test overlap check", status: "completed" },
    { id: "e1-build", title: "Data generation built and tested small", status: "completed" },
    { id: "e1-pilots", title: "Data generation pilots", status: "completed" },
    { id: "e2-noise", title: "Validation experiment", status: "completed" },
    { id: "paper", title: "First paper and small-organization test", status: "in_progress" },
  ],
  historyNotes: {
    "2026-10-22 | Step 1 | Project setup and local Spider smoke test":
      { milestone: "stage-a", features: ["stage-a", "common"], arch: "Created the fixed Spider samples and the schema reader that later stages reuse." },
    "2026-10-22 | Step 1 | Dev model and Spider license confirmed":
      { milestone: "stage-a", features: ["stage-a"], arch: "No code change. Fixed the development model (Qwen2.5-Coder-1.5B-Instruct)." },
    "2026-10-22 | Step 1 | Kaggle setup check passed":
      { milestone: "stage-a", features: ["stage-a"], arch: "No code change. Confirmed Kaggle as the place where real runs happen." },
    "2026-10-22 | Step 2 | Local gold-query validation passed":
      { milestone: "stage-a", features: ["stage-a", "common"], arch: "SQL runner and EX scorer verified (300/300) before any model run." },
    "2026-10-22 | Step 3 | Prompt B frozen after Kaggle baseline comparison":
      { milestone: "stage-a", features: ["stage-a"], arch: "Fixed the Spider prompt used by all later training and evaluation." },
    "2026-10-23 | Step 4 | First Prompt-B QLoRA adapter run":
      { milestone: "stage-a", features: ["stage-a"], arch: "First full training loop: training data → QLoRA on Kaggle → same scorer. These predictions later fed the Gatekeeper." },
    "2026-10-24 | Step 5 | 7B Prompt-B QLoRA run completed":
      { milestone: "stage-a", features: ["stage-a"], arch: "Showed the 7B model fits on a Kaggle GPU with memory-saving settings." },
    "2026-10-28 | Stage B | EHRSQL MIMIC-III selected and verified":
      { milestone: "stage-b01", features: ["stage-b"], arch: "Added a second, realistic domain and the ABSTAIN rule for impossible questions." },
    "2026-10-28 | Stage B1 | EHRSQL loader, abstention scorer, and smoke test":
      { milestone: "stage-b01", features: ["stage-b", "common"], arch: "EHRSQL loader and a separate abstention scorer added beside Stage A code; Stage A unchanged." },
    "2026-10-28 | Stage B2 | Two unfrozen EHRSQL baseline prompts prepared":
      { milestone: "stage-b2", features: ["stage-b"], arch: "Two EHRSQL prompt candidates and a baseline runner added." },
    "2026-10-28 | Stage B1 | Support flat Kaggle EHRSQL upload layout":
      { milestone: "stage-b01", features: ["stage-b", "common"], arch: "Loader accepts both the nested and the flat (Kaggle) dataset layout." },
    "2026-10-31 | Stage B2 | Fixed EHRSQL gold-query accounting":
      { milestone: "stage-b2", features: ["stage-b"], arch: "Gold SQL now runs first; the 4 broken gold queries per split are excluded the same way in every run." },
    "2026-11-05 | Stage B2 | Prompt B frozen after corrected EHRSQL validation comparison":
      { milestone: "stage-b2", features: ["stage-b"], arch: "Fixed the EHRSQL prompt for the test baseline, training data and adapters." },
    "2026-11-09 | Stage B2 | Frozen Prompt-B test baseline completed":
      { milestone: "stage-b2", features: ["stage-b"], arch: "Reference test score that a future EHRSQL adapter will be compared with." },
    "2026-11-09 | Stage B3 | EHRSQL SFT preparation utility added":
      { milestone: "stage-b3", features: ["stage-b"], arch: "Training-data builder for EHRSQL added (code only)." },
    "2026-11-10 | Stage B3 | EHRSQL Prompt-B SFT data prepared":
      { milestone: "stage-b3", features: ["stage-b"], arch: "8,959 training records prepared on Kaggle." },
    "2026-11-10 | Stage B3 | EHRSQL QLoRA training runner added":
      { milestone: "stage-b3", features: ["stage-b"], arch: "EHRSQL QLoRA trainer written and unit-tested; it has not been run." },
    "2026-12-06 | Validation Agent | Approach selected for the survey's Validation component (E2)":
      { milestone: "validation-start", features: ["validation"], arch: "First survey agent started: analyzer library + thin project layer, in its own folder and Python environment." },
    "2026-12-07 | Project docs | Overview and task list added; redundant files removed":
      { milestone: "docs", features: [], arch: "Docs only; no architecture change." },
    "2026-12-08 | Validation Agent | M1 step 4 smoke runs":
      { milestone: "validation-m1", features: ["validation"], arch: "Validation Agent ran end to end on real Spider and EHRSQL data; its rejections matched Stage B's known gold failures." },
    "2026-12-08 | Validation Agent | Rule decisions: CONSISTENCY_UNRESOLVED and scalar_subquery_cardinality":
      { milestone: "validation-m1", features: ["validation"], arch: "Two noisy checks became warnings (set in validation.yaml); EHRSQL valid moved to 1,103 accepted." },
    "2026-12-08 | Repository layout | Fine-tuning code and shared code separated":
      { milestone: "layout", features: ["common", "stage-a", "stage-b"], arch: "Code split into common/, finetuning/ and agentic_pipeline/; shared SQL and dataset code moved to common/." },
    "2026-12-08 | Validation Agent | Phase 1: EHRSQL train and test validated; gate set frozen":
      { milestone: "phase1", features: ["validation", "gate-sets"], arch: "First link between parts: Validation output became the frozen EHRSQL gate set." },
    "2026-12-09 | Gatekeeper | E3 built (spec, gate.py, run_gate.py) and run on existing predictions":
      { milestone: "phase2", features: ["gatekeeper", "gate-sets"], arch: "Second survey agent built: it reads Stage A/B predictions and the gate sets and gives the first real verdicts." },
    "2026-12-09 | Plan | Phase 3 decisions and development plan update (Phases 4–9)":
      { milestone: "phase3", features: ["stage-b", "gatekeeper"], arch: "Plan only: the adapter will be gated against Prompt B; Phases 4–9 laid out." },
    "2026-12-09 | Stage B3 | Adapter evaluation, measurement and held-out slice built (step 3)":
      { milestone: "phase3", features: ["stage-b"], arch: "Adapter evaluation and timing added to the runner; 500 training records held out as a tuning slice." },
    "2026-12-10 | Plan | Fine-tuning agent placed after the Phase 3 gate (Phase 3b)":
      { milestone: "phase3", features: ["stage-b"], arch: "Plan only: a fine-tuning agent (Phase 3b) comes after the adapter's gate." },
    "2026-12-10 | Stage B3 | Prompt B `valid` failures sorted by cause (step 4b)":
      { milestone: "phase3", features: ["stage-b"], arch: "No code change. Found that the scorer ran EHRSQL SQL without the dataset's own rewrite." },
    "2026-12-12 | Stage B3 | Scorer v2: Prompt A/B `valid` re-scored, gate A → B re-run":
      { milestone: "phase3", features: ["stage-b", "gatekeeper"], arch: "Scorer v2 applies EHRSQL's official SQL rewrite; no gold query fails any more; every result records its scorer version." },
    "2026-12-13 | Plan | Phase 4 (context model) spec approved":
      { milestone: "phase4", features: ["stage-b"], arch: "Plan only: retrieval of similar training examples as a no-training alternative." },
    "2026-12-13 | Phase 4 | Context model: store, retrieval, Prompt C built; retrieval report (steps 1–3)":
      { milestone: "phase4", features: ["stage-b"], arch: "BM25 store of 8,459 training examples and Prompt C added to the runner." },
    "2026-12-13 | Stage B3 | Phase 3 training run: adapter trained (steps 0 → 1,058)":
      { milestone: "phase3", features: ["stage-b"], arch: "First EHRSQL adapter trained on Kaggle (8,459 records); the trainer is now verified on real data." },
    "2026-12-13 | Stage B3 | Adapter `valid` exam, Prompt B re-run, gate adapter vs Prompt B (Phase 3)":
      { milestone: "phase3", features: ["stage-b", "gatekeeper"], arch: "Adapter reaches 545/760 but never refuses; the Gatekeeper rejects it on R5 (unsafe answers)." },
    "2026-12-13 | Phase 4 | Prompt C `valid` exam and gate vs Prompt B (steps 4–5)":
      { milestone: "phase4", features: ["stage-b", "gatekeeper"], arch: "Prompt C reaches 190/760 without training; rejected on R5." },
    "2026-12-13 | Plan | Research-metrics report spec approved":
      { milestone: "metrics", features: ["stage-b"], arch: "Plan only: EHRSQL-paper style scores, report only." },
    "2026-12-17 | Report | Research metrics (EHRSQL-paper style) on `valid`":
      { milestone: "metrics", features: ["stage-b"], arch: "Report-only script added; never a Gatekeeper input." },
    "2026-12-18 | Plan | Phase 5 spec approved: Prompt B decides, adapter writes":
      { milestone: "phase5", features: ["stage-b"], arch: "Plan only: combine Prompt B's refusing with the adapter's SQL writing." },
    "2026-12-18 | Phase 5 | Offline two-step result (Prompt B decides, adapter writes) and gate (steps 1–2)":
      { milestone: "phase5", features: ["stage-b", "gatekeeper"], arch: "Two-step result built from two saved runs; first candidate to pass all Gatekeeper rules." },
    "2026-12-19 | Phase 5 | Two-step runner `--router B` (step 3)":
      { milestone: "phase5", features: ["stage-b"], arch: "The runner can run the two-step setup with one model load (adapter off, then on)." },
    "2026-12-20 | Phase 5 | Kaggle two-step run on `valid`, reproduction check and gate (steps 4–5)":
      { milestone: "phase5", features: ["stage-b", "gatekeeper"], arch: "Real two-step run matches the offline result exactly; first latency figures." },
    "2026-12-20 | Plan | Phase 6 (freeze) decisions":
      { milestone: "phase6", features: ["stage-b"], arch: "Plan only: four setups and the winning rule fixed before any test answer." },
    "2026-12-20 | Plan | Phase 6 freeze document written; open points decided":
      { milestone: "phase6", features: ["stage-b"], arch: "Freeze document with checksums, settings, run order; Gatekeeper left unchanged." },
    "2026-12-20 | Phase 6 | Final-exam comparison script built (`final_exam_compare.py`)":
      { milestone: "phase6", features: ["stage-b", "gatekeeper"], arch: "Report-only script applies the winning rule on test, reusing the Gatekeeper's McNemar formula." },
    "2026-12-20 | Phase 7 | Prompt B `test` run (1 of 3) and reproduction check":
      { milestone: "phase7", features: ["stage-b"], arch: "Prompt B's test answers reproduced the November run exactly." },
    "2026-12-21 | Phase 7 | Adapter `test` run (2 of 3)":
      { milestone: "phase7", features: ["stage-b"], arch: "Adapter reaches 883/1,198 on test; still never refuses." },
    "2026-12-21 | Plan | Phase 3b order: confidence threshold first, then generated impossible questions":
      { milestone: "phase3b", features: ["stage-b", "data-generation"], arch: "Plan only: refusal fix order decided." },
    "2026-12-21 | Plan | Phase 3b step 1 spec approved: confidence threshold":
      { milestone: "phase3b", features: ["stage-b"], arch: "Plan only: threshold chosen on the held-out training slice, tested on valid." },
    "2026-12-21 | Plan | Error-analysis sample: 20 + 20 per setup (freeze §6 point 5 changed)":
      { milestone: "phase7", features: ["stage-b"], arch: "Report method changed before any sample was drawn; no effect on results." },
    "2026-12-21 | Phase 7 | Prompt C `test` run (3 of 3), two-step result, winning rule, research metrics":
      { milestone: "phase7", features: ["stage-b", "gatekeeper"], arch: "Final exam decided: two-step wins (802 vs 24, p 1.2e-232)." },
    "2026-12-21 | Phase 7 | Error analysis on `test` (20 + 20 per setup)":
      { milestone: "phase7", features: ["stage-b"], arch: "Report only: error causes; 256-token limit cuts off about 55 adapter answers." },
    "2026-12-22 | Phase 3b | Step 1 source check: EHRSQL abstains on maximum token entropy":
      { milestone: "phase3b", features: ["stage-b"], arch: "Plan only: the cut-off statistic is EHRSQL's maximum token entropy." },
    "2026-12-22 | Phase 3b | Step 1 build: `--save-confidence`, `--split train_slice`, `apply_confidence.py`":
      { milestone: "phase3b", features: ["stage-b"], arch: "Runs can save token confidence; an offline tool turns unsure answers into ABSTAIN." },
    "2026-12-23 | Phase 3b | Decision: the two-step setup is the incumbent for Phase 3b gates":
      { milestone: "phase3b", features: ["gatekeeper"], arch: "Gate comparisons now use the two-step setup as the model to beat." },
    "2026-12-24 | Phase 3b | Train-slice run with confidence; cut-off fixed before `valid`":
      { milestone: "phase3b", features: ["stage-b"], arch: "Cut-off fixed on held-out training questions (max entropy > 1.0838)." },
    "2026-12-24 | Phase 3b | Step 1 result: confidence cut-off on `valid`; adapter + cut-off accepted as incumbent":
      { milestone: "phase3b", features: ["stage-b", "gatekeeper"], arch: "Adapter + confidence cut-off replaces the two-step setup as incumbent (535 vs 505/741, unsafe 125 vs 140)." },
    "2026-12-24 | Phase 3b | Step 2 postponed; wrap-up docs for step 1":
      { milestone: "phase3b", features: ["stage-b"], arch: "Plan only: generated impossible questions postponed; adapter + cut-off stays incumbent." },
    "2026-12-25 | Phase 3b | Freeze addendum: one report-only `test` run for the incumbent; README terms":
      { milestone: "phase3b", features: ["stage-b"], arch: "Plan only: rules fixed for one report-only test run of the incumbent." },
    "2026-12-25 | Phase 3b | Report-only `test` run of the incumbent (freeze §9); `test` closed":
      { milestone: "phase3b", features: ["stage-b"], arch: "Incumbent confirmed on test (862/1,198, unsafe 201 vs two-step 802, 356); test closed." },
    "2026-12-25 | Phase 8 | Validation M2b: train/test leakage check (report only)":
      { milestone: "overlap", features: ["validation", "stage-b"], arch: "Report-only overlap check added; 2 of 1,122 valid questions also appear in training." },
    "2026-12-25 | Plan | Data generation (E1): scope override and method choice":
      { milestone: "e1-build", features: ["data-generation"], arch: "Plan only: build E1 with OmniSQL's method, own code and a local model." },
    "2026-12-26 | E1 | Data generation spec approved; build step 1 (prompts)":
      { milestone: "e1-build", features: ["data-generation"], arch: "Data generation starts to exist: settings, column descriptions and prompts." },
    "2026-12-26 | E1 | Build step 2: SQL filter and question picking":
      { milestone: "e1-build", features: ["data-generation"], arch: "SQL filter and question picking added." },
    "2026-12-26 | E1 | Build step 3: SQL tidying, model call, round-trip check, run script":
      { milestone: "e1-build", features: ["data-generation"], arch: "Model calls, round-trip check and a resumable run script added." },
    "2026-12-26 | E1 | Build step 4: Validation Agent and leakage filter":
      { milestone: "e1-build", features: ["data-generation", "validation"], arch: "Data generation now feeds the Validation Agent: the first real link between two agents." },
    "2026-12-26 | E1 | Kaggle smoke run; round-trip check too strict; six fixes":
      { milestone: "e1-build", features: ["data-generation"], arch: "First GPU run works end to end; six fixes to prompts and filters." },
    "2026-12-27 | E1 | Second small Kaggle run; round-trip check still too strict; three changes":
      { milestone: "e1-build", features: ["data-generation"], arch: "The round trip now shows the five most similar training pairs." },
    "2026-12-28 | E1 | Third small Kaggle run: check improved, SQL writing is the bottleneck; four changes":
      { milestone: "e1-build", features: ["data-generation"], arch: "Round-trip check accepts 16 of 20 correct pairs; SQL prompts simplified." },
    "2026-12-29 | E1 | 40-prompt test: 3 final pairs; the model misreads EHRSQL's `%y`; date fixes":
      { milestone: "e1-build", features: ["data-generation"], arch: "Prompts show standard date formats; questions must name the year." },
    "2026-12-29 | E1 | Repeated 40-prompt test: 8 final pairs; Qwen3.5-9B added as an option":
      { milestone: "e1-build", features: ["data-generation"], arch: "Date fixes raise 3 final pairs to 8; a second generator can be chosen." },
    "2026-12-30 | E1 | Qwen3.5-9B tests: 1 final pair from 40 prompts; Qwen2.5-Coder-7B stays; repair try planned":
      { milestone: "e1-build", features: ["data-generation"], arch: "No code change: the 7B model stays the generator." },
    "2026-12-30 | E1 | Repair try for failed SQL built":
      { milestone: "e1-build", features: ["data-generation"], arch: "Optional second try for SQL that fails the filter." },
    "2026-12-30 | E1 | Repair test: no extra pairs; repair off, row-order rule fixed, float16 speed test prepared":
      { milestone: "e1-build", features: ["data-generation"], arch: "Repair switched off; row order counts only if the whole query is ordered." },
    "2026-12-30 | E1 | float16 speed test: the same 8 pairs, about 2.5 times faster; pilot set to 300 prompts":
      { milestone: "e1-build", features: ["data-generation"], arch: "Generation runs in float16: the same pairs, about 2.5 times faster." },
    "2027-01-01 | E1 | First pilot failed (30 of 50 pairs match); stricter checks planned":
      { milestone: "e1-pilots", features: ["data-generation"], arch: "Comparing answers alone lets missing conditions through." },
    "2027-01-01 | E1 | Stricter checks built; second pilot prepared":
      { milestone: "e1-pilots", features: ["data-generation"], arch: "The round trip now also compares the conditions of both queries." },
    "2027-01-01 | Planning | 20-day plan for the first paper":
      { milestone: "paper", features: ["data-generation", "validation", "gatekeeper", "feedback", "orchestration"], arch: "Plan only: first paper on MIMIC-III, a second hospital later." },
    "2027-01-01 | Validation (E2) | Noise experiment: local filters run":
      { milestone: "e2-noise", features: ["validation"], arch: "Planted errors show that the agent stops broken SQL and misses most wrong meaning." },
    "2027-01-02 | E1 | Second pilot failed the 90% rule: 29 of 37 pairs correct":
      { milestone: "e1-pilots", features: ["data-generation"], arch: "Stricter checks raise quality from 60% to 78%, at about three times the GPU time per pair." },
    "2027-01-02 | Validation (E2) | Noise experiment: confidence run, experiment complete":
      { milestone: "e2-noise", features: ["validation"], arch: "Confidence finds wrong questions (53.4%) better than wrong SQL; no filter is enough alone." },
    "2027-01-02 | E1 | Human review replaces the 90% rule; small-organization test built":
      { milestone: "paper", features: ["data-generation", "stage-b"], arch: "A person is now the last check; scripts to test the value of 59 approved pairs added." },
  },
};
