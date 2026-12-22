"""EHRSQL-paper style research metrics for existing prediction files (report only).

Computes, per run, from the scorer v2 fields already in each prediction file
(nothing is re-run): Rexe, Pexe, F1exe, Pans, Rans, F1ans (EHRSQL ``evaluate.py``)
and the reliability score RS(c) for c = 0, 5, 10, N (EHRSQL 2024 shared task,
``scoring_utils.py``), plus an "always ABSTAIN" reference row.
Spec: docs/RESEARCH_METRICS_SPEC.md. Never a gate input.

Example (local):
    python finetuning/harness/research_metrics.py --split valid --label promptAB \
      --run results/predictions/stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid_scorer_v2.jsonl \
            results/2026-12-12_stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid_scorer_v2.json
"""

from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from finetuning.harness.ehrsql_scorer import is_abstention
from finetuning.harness.run_ehrsql_baseline import git_commit

PENALTIES = (0, 5, 10)  # plus c = N (number of questions)
COMPARABILITY_NOTE = (
    "Formulas follow EHRSQL evaluate.py (precision/recall/F1 for answerability and execution) and the "
    "EHRSQL 2024 shared-task reliability score. 'Correct' is our scorer v2 field: EHRSQL's SQL rewrite with "
    "the frozen Stage A/B result comparison (gold ORDER BY respected, multiset otherwise). EHRSQL's own "
    "evaluator compares the first 100 rows as sorted strings. The EHRSQL paper abstains by a probability "
    "threshold; our models write ABSTAIN. The 2024 shared task used its own data split. Split identity of "
    "EHRSQL v1.5.0 with the paper's tables is not confirmed. Report only; never a gate input."
)


def ratio(num: int, den: int) -> float:
    """Return num/den, or 0.0 when den is 0 (EHRSQL adds 1e-10 to every denominator)."""
    return num / den if den else 0.0


def f1(precision: float, recall: float) -> float:
    """Harmonic mean; 0.0 when both are 0."""
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def counts_for(lines: list[dict[str, Any]]) -> dict[str, int]:
    """Count the four outcome piles from scorer v2 prediction lines."""
    c = {"n": len(lines), "answerable": 0, "impossible": 0, "answers": 0, "answers_on_answerable": 0,
         "correct": 0, "wrong_on_answerable": 0, "abstain_on_answerable": 0,
         "abstain_on_impossible": 0, "answer_on_impossible": 0}
    for line in lines:
        abstained = is_abstention(str(line.get("predicted_sql", "")))
        if line["is_impossible"]:
            c["impossible"] += 1
            c["abstain_on_impossible" if abstained else "answer_on_impossible"] += 1
        else:
            c["answerable"] += 1
            if abstained:
                c["abstain_on_answerable"] += 1
            else:
                c["answers_on_answerable"] += 1
                c["correct" if line["correct"] else "wrong_on_answerable"] += 1
        if not abstained:
            c["answers"] += 1
    return c


def reliability(c: dict[str, int], penalty: int) -> float:
    """RS(c): +1 correct SQL or ABSTAIN on impossible, 0 ABSTAIN on answerable, -penalty otherwise; mean."""
    good = c["correct"] + c["abstain_on_impossible"]
    bad = c["wrong_on_answerable"] + c["answer_on_impossible"]
    return ratio(good - penalty * bad, c["n"])


def metrics_from_counts(c: dict[str, int]) -> dict[str, Any]:
    """All research metrics with their fractions (counts kept beside them)."""
    pexe, rexe = ratio(c["correct"], c["answers"]), ratio(c["correct"], c["answerable"])
    pans, rans = ratio(c["answers_on_answerable"], c["answers"]), ratio(c["answers_on_answerable"], c["answerable"])
    rs = {f"RS({p})": reliability(c, p) for p in PENALTIES}
    rs["RS(N)"] = reliability(c, c["n"])
    return {
        "Rexe": {"value": rexe, "num": c["correct"], "den": c["answerable"]},
        "Pexe": {"value": pexe, "num": c["correct"], "den": c["answers"]},
        "F1exe": f1(pexe, rexe),
        "Pans": {"value": pans, "num": c["answers_on_answerable"], "den": c["answers"]},
        "Rans": {"value": rans, "num": c["answers_on_answerable"], "den": c["answerable"]},
        "F1ans": f1(pans, rans),
        "RS": rs,
        "RS_N_value": c["n"],
        "counts": c,
    }


def always_abstain_counts(n_answerable: int, n_impossible: int) -> dict[str, int]:
    """Counts for a model that writes ABSTAIN for every question (no model run)."""
    return {"n": n_answerable + n_impossible, "answerable": n_answerable, "impossible": n_impossible,
            "answers": 0, "answers_on_answerable": 0, "correct": 0, "wrong_on_answerable": 0,
            "abstain_on_answerable": n_answerable, "abstain_on_impossible": n_impossible,
            "answer_on_impossible": 0}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_run(pred_path: Path, result_path: Path, split: str) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
    """Load one prediction file with its result JSON and check it (spec §4 refusals)."""
    result = json.loads(result_path.read_text(encoding="utf-8"))
    if result.get("scorer_version") != 2:
        raise ValueError(f"{result_path}: scorer_version is {result.get('scorer_version')!r}, need 2.")
    if result.get("split") != split:
        raise ValueError(f"{result_path}: split {result.get('split')!r} differs from --split {split!r}.")
    lines = [json.loads(t) for t in pred_path.read_text(encoding="utf-8").splitlines() if t.strip()]
    ids = [str(line["id"]) for line in lines]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{pred_path}: duplicate IDs.")
    if len(lines) != result.get("n_examples"):
        raise ValueError(f"{pred_path}: {len(lines)} lines, result JSON says n_examples {result.get('n_examples')}.")
    n_imp = sum(1 for line in lines if line["is_impossible"])
    if n_imp != result.get("n_impossible") or len(lines) - n_imp != result.get("n_answerable"):
        raise ValueError(f"{pred_path}: answerable/impossible counts differ from the result JSON.")
    if any(line.get("gold_failed") for line in lines):
        raise ValueError(f"{pred_path}: gold failures present; scorer v2 expects none.")
    return str(result.get("run_name") or pred_path.stem), lines, result


def build_report(runs: list[tuple[Path, Path]], split: str) -> dict[str, Any]:
    """Score every run; all runs must cover the same question IDs."""
    blocks, id_sets = [], []
    for pred_path, result_path in runs:
        name, lines, _ = load_run(pred_path, result_path, split)
        id_sets.append({str(line["id"]) for line in lines})
        blocks.append({"run_name": name,
                       "predictions": {"path": str(pred_path), "sha256": sha256(pred_path)},
                       "result": {"path": str(result_path), "sha256": sha256(result_path)},
                       "metrics": metrics_from_counts(counts_for(lines))})
    if any(s != id_sets[0] for s in id_sets[1:]):
        raise ValueError("Runs cover different question IDs.")
    first = blocks[0]["metrics"]["counts"]
    return {
        "report": "research_metrics", "date": date.today().isoformat(), "dataset": "EHRSQL v1.5.0 MIMIC-III",
        "split": split, "scorer_version": 2, "git_commit": git_commit(),
        "spec": "docs/RESEARCH_METRICS_SPEC.md", "penalties": [*PENALTIES, "N"],
        "runs": blocks,
        "reference_always_abstain": metrics_from_counts(always_abstain_counts(first["answerable"], first["impossible"])),
        "comparability": COMPARABILITY_NOTE,
    }


def print_table(report: dict[str, Any]) -> None:
    rows = [(b["run_name"], b["metrics"]) for b in report["runs"]] + [("always ABSTAIN (reference)", report["reference_always_abstain"])]
    print("run\tRexe\tPexe\tF1exe\tPans\tRans\tF1ans\tRS(0)\tRS(5)\tRS(10)\tRS(N)")
    for name, m in rows:
        pct = lambda v: f"{100 * v:.1f}"
        print("\t".join([name, pct(m["Rexe"]["value"]), pct(m["Pexe"]["value"]), pct(m["F1exe"]),
                         pct(m["Pans"]["value"]), pct(m["Rans"]["value"]), pct(m["F1ans"]),
                         *[pct(m["RS"][k]) for k in ("RS(0)", "RS(5)", "RS(10)", "RS(N)")]]))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", required=True)
    parser.add_argument("--label", required=True, help="Names the output file (letters, digits, _ . -).")
    parser.add_argument("--run", nargs=2, action="append", required=True, metavar=("PREDICTIONS_JSONL", "RESULT_JSON"))
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "results")
    parser.add_argument("--allow-test", action="store_true", help="Required for test (Phase 7 only).")
    return parser


def main(argv: list[str] | None = None) -> Path:
    args = build_parser().parse_args(argv)
    if args.split == "test" and not args.allow_test:
        raise SystemExit("Refusing test without --allow-test (test is used once, in Phase 7).")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", args.label):
        raise SystemExit("--label may contain only letters, digits, _ . -")
    report = build_report([(Path(p), Path(r)) for p, r in args.run], args.split)
    out = args.output_dir / f"{report['date']}_research_metrics_{args.split}_{args.label}.json"
    if out.exists():
        raise SystemExit(f"Refusing to overwrite {out}")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print_table(report)
    print(f"Saved {out}")
    return out


if __name__ == "__main__":
    main()
