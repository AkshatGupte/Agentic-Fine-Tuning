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
    title: "Agentic Fine-Tuning — Project Map",
    repo: "https://github.com/AkshatGupte/Agentic-Fine-Tuning",
    branch: "main",
    checkedCommit: "cd13fdd",
    checkedDate: "2026-12-09",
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
      unverified: "train_ehrsql_qlora.py has unit tests but has never been run: no EHRSQL adapter exists yet.",
      summary: "Same pipeline on one realistic domain (MIMIC-III hospital records), plus questions the database cannot answer.",
      what: "Runs the Stage A pipeline on EHRSQL (MIMIC-III) and adds a safety rule: an impossible question must get exactly ABSTAIN.",
      why: "Spider is generic. A real domain shows whether fine-tuning helps on one organization's own database, and whether the model refuses questions it cannot answer.",
      input: [
        "EHRSQL v1.5.0 MIMIC-III official splits: train 9,318 · valid 1,122 (362 impossible) · test 1,786 (588 impossible)",
        "mimic_iii.sqlite database",
      ],
      steps: [
        "Load the official split (common/datasets/ehrsql.py)",
        "Build Prompt B (frozen 2026-11-05)",
        "Model writes SQL or ABSTAIN",
        "Clean the output, keeping the ABSTAIN contract",
        "Score: answerable EX, valid SQL, correct abstention, unsafe answers",
        "Exclude the 4 known broken gold queries per split (configs/ehrsql.yaml)",
      ],
      output: [
        "Result JSON per run in results/",
        "Per-question lines: id, is_impossible, correct, valid, error_type, gold_failed, unsafe_answer, unnecessary_abstention",
      ],
      example: {
        source: "results/predictions/stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid.jsonl, line 1",
        input: "Question: “What is the method of administration for lidocaine 5% ointment?” (answerable)",
        process: [
          "Model wrote SQL using a table not in the schema (ICD9_CODE)",
          "Gold SQL: select distinct prescriptions.route from prescriptions where prescriptions.drug = 'lidocaine 5% ointment'",
          "Scorer runs the prediction: SQLite error",
        ],
        output: "correct: false · valid: false · error_type: \"no_such_table\" · unsafe_answer: false",
      },
      results: [
        ["Prompt A, valid", "EX 9.1% (69/756) · unsafe 268"],
        ["Prompt B, valid (frozen)", "EX 9.3% (70/756) · unsafe 140"],
        ["Prompt B, test", "EX 9.0% (107/1,194) · unsafe 356"],
        ["SFT data", "8,959 of 9,318 train records fit 2,048 tokens"],
      ],
      parts: [
        { name: "B0 Dataset chosen, protocol frozen", status: "completed", note: "2026-10-28" },
        { name: "B1 Loader + abstention scorer", status: "completed", note: "2026-10-28" },
        { name: "B2 Baselines; Prompt B frozen; test baseline", status: "completed", note: "2026-11-05 / 11-09" },
        { name: "B3 SFT data (8,959 records)", status: "completed", note: "2026-11-10" },
        { name: "B3 QLoRA trainer code", status: "completed", unverified: true, note: "written + unit-tested, never run" },
        { name: "B3 Train adapter on Kaggle + gate it", status: "planned", note: "Phase 3 (next)" },
        { name: "B4 Optional 7B comparison", status: "planned", note: "optional" },
      ],
      connections: {
        from: [
          { id: "common", what: "SQL runner, schema reader, EHRSQL loader", built: true },
          { id: "validation", what: "accepted training examples — not connected: user decided 2026-12-09 that Stage B3 keeps all 8,959 records", built: false },
        ],
        to: [{ id: "gatekeeper", what: "prediction files (results/predictions/)", built: true }],
      },
      files: [
        ["common/datasets/ehrsql.py", "Load + validate the official split files"],
        ["finetuning/harness/ehrsql_prompts.py", "Prompt A/B for EHRSQL"],
        ["finetuning/harness/ehrsql_output.py", "Clean model output, keep ABSTAIN"],
        ["finetuning/harness/ehrsql_scorer.py", "EX + abstention scoring"],
        ["finetuning/harness/run_ehrsql_baseline.py", "Run one baseline, save artifacts"],
        ["finetuning/harness/check_ehrsql_gold.py", "Find broken gold queries"],
        ["finetuning/train/make_ehrsql_sft_data.py", "Build training records"],
        ["finetuning/train/train_ehrsql_qlora.py", "Train the EHRSQL adapter (not run yet)"],
        ["finetuning/configs/ehrsql.yaml", "Settings + known gold failures"],
        ["docs/STAGE_B_PROTOCOL.md", "Stage B protocol"],
      ],
      flags: [
        { kind: "todo", text: "Kaggle notebook cells must be updated to the new folder paths before the next Kaggle run (handoff §2)." },
      ],
      sources: ["LOG 2026-10-28 … 2026-11-10 (Stage B, B1–B3)", "docs/STAGE_B_TASKS.md"],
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
        source: "validation_reports/2026-12-08_ehrsql_valid_full_phase1, record ehrsql_valid_3cbeeac1a4b9e51d407aab16",
        input: "Question: “Did patient 5828 have normal arterial BP [systolic] yesterday?” · gold SQL uses … between systolic_bp_lower and systolic_bp_upper …",
        process: ["Integrity: passed", "SQL parses", "Execution on mimic_iii.sqlite: no such column: systolic_bp_lower"],
        output: "status: rejected · error: UNKNOWN_COLUMN (one of Stage B's 4 known gold failures)",
      },
      results: [
        ["EHRSQL valid (1,122)", "1,103 accepted · 15 needs_review · 4 rejected"],
        ["EHRSQL test (1,786)", "1,750 · 32 · 4"],
        ["EHRSQL train (9,318)", "9,090 · 149 · 79"],
        ["Spider dev_eval (300)", "290 · 10 · 0"],
      ],
      parts: [
        { name: "M1 Deterministic validation", status: "completed", note: "2026-12-08" },
        { name: "M2a SQLDriller label check", status: "dropped", note: "dropped 2026-12-08" },
        { name: "M3 Meaning checks (local only)", status: "planned", note: "Phase 4" },
        { name: "E2 evaluation experiment", status: "planned", note: "Phase 5" },
      ],
      connections: {
        from: [
          { id: "common", what: "schema reader, statement rules, EHRSQL paths", built: true },
          { id: "data-generation", what: "generated examples (survey loop)", built: false },
        ],
        to: [
          { id: "gate-sets", what: "accepted IDs of the valid / dev_eval splits", built: true },
          { id: "stage-b", what: "accepted training examples — not connected (decision 2026-12-09)", built: false },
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
      ],
      flags: [],
      sources: ["LOG 2026-12-06, 2026-12-08 (M1, rule decisions, Phase 1)"],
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
        ["EHRSQL Prompt A → Prompt B", "reject (19 / 18; unsafe 268 → 140)"],
      ],
      parts: [
        { name: "Gate: rules R1–R5", status: "completed", note: "2026-12-09, 54 tests" },
        { name: "Rollback and retry", status: "planned", note: "after Stage B3" },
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
      sources: ["LOG 2026-12-09 (Gatekeeper)", "agentic_pipeline/agents/gatekeeper/docs/SPEC.md"],
    },

    // ------------------------------------------------------------ PROPOSED (survey only)
    {
      id: "data-generation",
      name: "Data generation",
      survey: "E1",
      layer: "proposed",
      status: "planned",
      summary: "Survey proposal: turn an organization's schema and SQL logs into training examples.",
      what: "Would create (question, schema, SQL) examples through schema-based generation and reverse labeling.",
      why: "Generic datasets do not match an organization's own tables and habits.",
      input: ["Schema metadata", "SQL logs (proposed)"],
      steps: ["Not built: no design or code yet"],
      output: ["Examples sent to Validation (proposed)"],
      example: null,
      exampleNote: "Not built yet.",
      parts: [],
      connections: {
        from: [{ id: "feedback", what: "focused retraining data", built: false }],
        to: [{ id: "validation", what: "generated examples", built: false }],
      },
      files: [],
      flags: [],
      sources: ["Survey §VI-B 1", "HANDOFF §4: not before phases 1–5"],
    },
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
    node: { w: 180, h: 76 },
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
      "data-generation>validation": { label: "generated examples" },
      "validation>gate-sets": { label: "accepted IDs" },
      "validation>stage-b": { label: "accepted training examples (not connected)", via: [[500, 200], [930, 200], [930, 392]], labelAt: [620, 200] },
      "gate-sets>gatekeeper": { label: "fixed question list" },
      "gatekeeper>deployment": { label: "promote" },
      "deployment>feedback": { label: "failures, corrections" },
      "feedback>data-generation": { label: "retraining data", via: [[1260, 560], [14, 560], [14, 110]] },
      "feedback>gatekeeper": { label: "protected questions" },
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
    intro: "Follows one real dataset — the EHRSQL valid split (1,122 questions) — through the parts that exist. The order shows how data flows, not the order things were built.",
    steps: [
      {
        title: "Check every question",
        focus: ["validation"],
        edges: ["common>validation"],
        input: "valid.json: 1,122 questions with gold SQL (362 impossible), plus mimic_iii.sqlite.",
        what: "The Validation Agent checks each question + SQL pair: fields present, SQL parses, question and SQL agree, no risky SQL patterns, SQL runs. It uses the shared schema reader from common/.",
        output: "A label per question: 1,103 accepted · 15 needs_review · 4 rejected (the 4 rejected are Stage B's known broken gold queries).",
        source: "results/2026-12-08_validation_ehrsql_valid_full_phase1.json",
      },
      {
        title: "Freeze the gate set",
        focus: ["gate-sets"],
        edges: ["validation>gate-sets"],
        input: "The 1,103 accepted question IDs from step 1.",
        what: "Keep only accepted questions, split them into answerable and impossible, and save the list. It never changes after this.",
        output: "The fixed “exam”: 741 answerable + 362 impossible question IDs.",
        source: "results/2026-12-08_gate_set_ehrsql_valid.json",
      },
      {
        title: "Models answer the questions",
        focus: ["stage-b"],
        edges: ["common>stage-b", "validation>stage-b"],
        input: "The same valid split, read directly from the dataset, plus a prompt (A or B). Run on Kaggle.",
        what: "The 1.5B model writes SQL or ABSTAIN for every question. The Stage B scorer runs it and marks each answer correct or wrong, and unsafe if it gave SQL to an impossible question.",
        output: "One prediction file per model: 1,122 lines each. Prompt A and Prompt B both exist.",
        note: "Stage B does not use the Validation Agent's output. It reads the dataset directly. The dashed link is proposed only (decision 2026-12-09: Stage B3 trains on all 8,959 records).",
        source: "results/predictions/stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid.jsonl",
      },
      {
        title: "Gatekeeper compares old and new",
        focus: ["gatekeeper"],
        edges: ["gate-sets>gatekeeper", "stage-b>gatekeeper"],
        input: "Old model: Prompt A predictions. New model: Prompt B predictions. The gate set from step 2.",
        what: "Compares both files on the 741 answerable gate questions, one by one. Counts fixed and broken questions, then checks rules R1–R5.",
        output: "Verdict: reject. Correct 69 → 70 of 741 (+0.13 pp); fixed 19, broken 18; p = 0.5. Unsafe answers 268 → 140 (rule R5 passed).",
        source: "results/2026-12-09_gate_ehrsql_1.5b_promptA_vs_promptB.json",
      },
      {
        title: "Where the built system stops",
        focus: ["gatekeeper"],
        edges: ["gatekeeper>deployment", "feedback>gatekeeper"],
        input: "The verdict file from step 4.",
        what: "Today a person reads the verdict. In the survey's design, a passing model would be promoted to a deployed model, and analyst feedback would flow back. None of that is built.",
        output: "The verdict file is the last real output.",
        note: "Dashed, blurred parts are survey proposals with no code yet.",
        source: "agentic_pipeline/agents/gatekeeper/docs/SPEC.md",
      },
    ],
  },

  // Project-wide discrepancies found while checking sources.
  flags: [
    { kind: "docs", text: "docs/PROJECT_OVERVIEW.md §8 is out of date: it lists the Gatekeeper as not started." },
    { kind: "docs", text: "CLAUDE.md still names the deleted branch feature/validation-agent." },
  ],

  // History tab. Entries are GENERATED from docs/LOG.md into history.js
  // (run build_history.py). Here: only the grouping into milestones and a
  // short project-map note per entry, keyed by the exact LOG heading.
  // `arch` = one-line architecture impact (a summary, labelled as such).
  // Milestone `status`: completed only when everything in it is done.
  milestones: [
    { id: "stage-a", title: "Stage A: Spider pipeline proven", status: "completed" },
    { id: "stage-b01", title: "Stage B0–B1: EHRSQL chosen; loader and abstention scorer", status: "completed" },
    { id: "stage-b2", title: "Stage B2: baselines; Prompt B frozen", status: "completed" },
    { id: "stage-b3", title: "Stage B3: training data and trainer ready (training not run)", status: "in_progress" },
    { id: "validation-start", title: "Validation Agent (E2): approach chosen", status: "completed" },
    { id: "docs", title: "Project docs reorganised", status: "completed" },
    { id: "validation-m1", title: "Validation Agent M1: real-data runs and rule decisions", status: "completed" },
    { id: "layout", title: "Repository layout split", status: "completed" },
    { id: "phase1", title: "Phase 1: EHRSQL validated; gate set frozen", status: "completed" },
    { id: "phase2", title: "Phase 2: Gatekeeper (E3) built", status: "completed" },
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
  },
};
