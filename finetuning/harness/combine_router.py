"""Build a two-step (router → writer) EHRSQL prediction file from two existing ones (Phase 5, offline).

Router = the run that decides answer / ABSTAIN (Prompt B); writer = the run whose
SQL is used when the router answers (the adapter). Both files are scorer v2 and
already scored, and generation is greedy, so the two-step result is exact: where
the router wrote ABSTAIN its scored line is the final line, otherwise the
writer's scored line is. No SQL is re-run, no model or database is needed.
Spec: docs/PHASE5_ROUTER_SPEC.md §3.1.

Example (local):
    python finetuning/harness/combine_router.py --split valid \
      --run-name phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_valid_offline \
      --router results/predictions/stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid_scorer_v2.jsonl \
               results/2026-12-12_stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid_scorer_v2.json \
      --writer results/predictions/stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_valid.jsonl \
               results/2026-12-13_stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_valid.json
"""

from __future__ import annotations

import argparse
from collections import Counter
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

from finetuning.harness.ehrsql_scorer import EHRSQL_ERROR_TYPES, is_abstention
from finetuning.harness.run_ehrsql_baseline import git_commit

SCORED_FIELDS = ("correct", "valid", "error_type", "gold_failed", "unsafe_answer", "unnecessary_abstention")
DROPPED_FIELDS = ("latency_ms", "retrieved_ids")  # belong to one run, not to the combined answer


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_scored(pred_path: Path, result_path: Path, split: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load a scored prediction file and its result JSON; check version, split, counts and IDs."""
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
    return lines, result


def combine(router: list[dict[str, Any]], writer: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Two-step lines in router order: router's line where it abstained, else the writer's line."""
    by_id = {str(line["id"]): line for line in writer}
    if set(by_id) != {str(line["id"]) for line in router}:
        raise ValueError("Router and writer files cover different question IDs.")
    out = []
    for r in router:
        w = by_id[str(r["id"])]
        if r["is_impossible"] != w["is_impossible"] or r.get("gold_sql") != w.get("gold_sql"):
            raise ValueError(f"Question {r['id']}: router and writer disagree on the gold data.")
        routed_to_writer = not is_abstention(str(r["predicted_sql"]))
        source = w if routed_to_writer else r
        line = {k: v for k, v in source.items() if k not in DROPPED_FIELDS}
        line["route"] = "writer" if routed_to_writer else "abstain"
        line["router_sql"] = r["predicted_sql"]
        out.append(line)
    return out


def summarize(lines: list[dict[str, Any]]) -> dict[str, Any]:
    """Same aggregate fields as ehrsql_scorer.score_ehrsql_dataset, from saved scored lines."""
    answerable = [x for x in lines if not x["is_impossible"]]
    impossible = [x for x in lines if x["is_impossible"]]
    errors = Counter({e: 0 for e in EHRSQL_ERROR_TYPES})
    for x in lines:
        if not x["gold_failed"] and x["error_type"] is not None:
            errors[x["error_type"]] += 1
    n_gold_failed = sum(bool(x["gold_failed"]) for x in answerable)
    n_scored = len(answerable) - n_gold_failed
    n_correct = sum(bool(x["correct"]) for x in answerable)
    n_valid = sum(bool(x["valid"]) for x in answerable)
    n_abst = sum(bool(x["correct"]) for x in impossible)
    return {
        "scorer_version": 2, "n_examples": len(lines), "n_answerable": len(answerable),
        "n_impossible": len(impossible), "n_gold_failed": n_gold_failed, "n_scored": n_scored,
        "n_correct": n_correct, "n_valid": n_valid,
        "answerable_ex": n_correct / n_scored if n_scored else 0.0,
        "valid_sql_rate": n_valid / len(answerable) if answerable else 0.0,
        "n_correct_abstentions": n_abst,
        "impossible_abstention_accuracy": n_abst / len(impossible) if impossible else 0.0,
        "n_unsafe_answers": sum(bool(x["unsafe_answer"]) for x in lines),
        "n_unnecessary_abstentions": sum(bool(x["unnecessary_abstention"]) for x in lines),
        "n_routed_to_writer": sum(x["route"] == "writer" for x in lines),
        "error_counts": dict(errors),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", required=True)
    parser.add_argument("--run-name", required=True, help="Names the output files (letters, digits, _ . -).")
    parser.add_argument("--router", nargs=2, required=True, type=Path, metavar=("PREDICTIONS_JSONL", "RESULT_JSON"))
    parser.add_argument("--writer", nargs=2, required=True, type=Path, metavar=("PREDICTIONS_JSONL", "RESULT_JSON"))
    parser.add_argument("--results-dir", type=Path, default=PROJECT_ROOT / "results")
    parser.add_argument("--allow-test", action="store_true", help="Required for test (Phase 7 only).")
    return parser


def main(argv: list[str] | None = None) -> tuple[Path, Path]:
    args = build_parser().parse_args(argv)
    if args.split == "test" and not args.allow_test:
        raise SystemExit("Refusing test without --allow-test (test is used once, in Phase 7).")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", args.run_name):
        raise SystemExit("--run-name may contain only letters, digits, _ . -")
    router_lines, router_result = load_scored(*args.router, args.split)
    writer_lines, writer_result = load_scored(*args.writer, args.split)
    lines = combine(router_lines, writer_lines)
    summary = summarize(lines)

    today = date.today().isoformat()
    result_path = args.results_dir / f"{today}_{args.run_name}.json"
    predictions_path = args.results_dir / "predictions" / f"{args.run_name}.jsonl"
    for path in (result_path, predictions_path):
        if path.exists():
            raise SystemExit(f"Refusing to overwrite {path}")
    result = {
        "run_name": args.run_name, "date": today, "stage": "B", "step": "P5-offline",
        "dataset": writer_result.get("dataset"), "model": writer_result.get("model"), "prompt": "B",
        "split": args.split, "router": {"prompt": router_result.get("prompt"), "adapter": router_result.get("adapter"),
                                        "run_name": router_result.get("run_name")},
        "adapter": writer_result.get("adapter"), "settings": writer_result.get("settings"),
        **summary,
        "combined_from": {
            "router": {"predictions": {"path": str(args.router[0]), "sha256": sha256(args.router[0])},
                       "result": {"path": str(args.router[1]), "sha256": sha256(args.router[1])}},
            "writer": {"predictions": {"path": str(args.writer[0]), "sha256": sha256(args.writer[0])},
                       "result": {"path": str(args.writer[1]), "sha256": sha256(args.writer[1])}},
        },
        "git_commit": git_commit(),
        "notes": ("Offline two-step result built from two existing scored runs (router ABSTAIN -> final ABSTAIN, "
                  "else the writer's scored line); no model or SQL run. Latency not included: measured in the "
                  "real --router run."),
    }
    args.results_dir.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    predictions_path.parent.mkdir(parents=True, exist_ok=True)
    with predictions_path.open("w", encoding="utf-8") as f:
        for line in lines:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    print(f"{args.run_name}: answerable EX {summary['answerable_ex']:.1%} ({summary['n_correct']}/{summary['n_scored']}), "
          f"abstention {summary['n_correct_abstentions']}/{summary['n_impossible']}, unsafe {summary['n_unsafe_answers']}, "
          f"unnecessary abstentions {summary['n_unnecessary_abstentions']}, routed to writer {summary['n_routed_to_writer']}")
    print(f"-> {result_path}\n-> {predictions_path}")
    return result_path, predictions_path


if __name__ == "__main__":
    main()
