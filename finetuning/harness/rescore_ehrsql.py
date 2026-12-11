"""Re-score an existing EHRSQL prediction file with another scorer version (default: v2).

Reads the saved ``predicted_sql`` per ``id`` and the gold SQL from the official
split file, scores again, and writes a new result JSON and prediction JSONL with
``_scorer_v<N>`` in the name. The original files are never changed. No model or
GPU is needed (docs/STAGE_B_SCORER_V2_SPEC.md section 4).

Example (local):
    python finetuning/harness/rescore_ehrsql.py --split valid \
      --predictions results/predictions/stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid.jsonl \
      --result results/2026-10-31_stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid.json
"""

from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from common.datasets.ehrsql import database_path, load_ehrsql_split
from finetuning.harness.ehrsql_scorer import score_ehrsql_dataset
from finetuning.harness.run_ehrsql_baseline import (
    git_commit,
    gold_failure_ids_for_split,
    load_config,
    scorer_version_from_config,
)

OUTCOME_FIELDS = ("correct", "valid", "error_type", "gold_failed", "unsafe_answer", "unnecessary_abstention")
METRIC_FIELDS = (
    "scorer_version", "n_examples", "n_answerable", "n_impossible", "n_gold_failed", "n_scored", "n_correct",
    "n_valid", "answerable_ex", "valid_sql_rate", "n_correct_abstentions", "impossible_abstention_accuracy",
    "n_unsafe_answers", "n_unnecessary_abstentions", "error_counts",
)


def align_predictions(examples: list[dict[str, Any]], lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return prediction lines in split order; every split ID must appear exactly once."""
    by_id: dict[str, dict[str, Any]] = {}
    for line in lines:
        line_id = str(line["id"])
        if line_id in by_id:
            raise ValueError(f"Duplicate prediction ID: {line_id}")
        by_id[line_id] = line
    split_ids = [str(example["id"]) for example in examples]
    missing = [i for i in split_ids if i not in by_id]
    extra = sorted(set(by_id) - set(split_ids))
    if missing or extra:
        raise ValueError(f"Prediction IDs differ from the split: {len(missing)} missing, {len(extra)} extra.")
    aligned = [by_id[i] for i in split_ids]
    for example, line in zip(examples, aligned, strict=True):
        if line.get("question") != example["question"]:
            raise ValueError(f"Question text differs for ID {example['id']}.")
        if not isinstance(line.get("predicted_sql"), str):
            raise ValueError(f"Missing predicted_sql for ID {example['id']}.")
    return aligned


def rescored_lines(aligned: list[dict[str, Any]], outcomes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Copy each prediction line and replace only its scoring fields."""
    out = []
    for line, outcome in zip(aligned, outcomes, strict=True):
        new = dict(line)
        for field in OUTCOME_FIELDS:
            new[field] = outcome[field]
        out.append(new)
    return out


def sha256(path: Path) -> str:
    """Return the SHA-256 hex digest of one file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--result", type=Path, default=None, help="Original result JSON (metadata is copied).")
    parser.add_argument("--split", choices=("valid", "test"), required=True)
    parser.add_argument("--config", type=Path, default=Path("finetuning/configs/ehrsql.yaml"))
    parser.add_argument("--data-root", type=Path, default=None)
    parser.add_argument("--results-dir", type=Path, default=None)
    parser.add_argument("--scorer-version", type=int, default=None, help="Default: the config's version.")
    parser.add_argument("--allow-test", action="store_true", help="Required for test (Phase 7 only).")
    return parser


def main() -> None:
    """Re-score one prediction file and write new result files."""
    args = build_parser().parse_args()
    if args.split == "test" and not args.allow_test:
        raise SystemExit("Refusing to re-score test without --allow-test (test is re-scored in Phase 7 only).")
    config = load_config(args.config)
    version = args.scorer_version or scorer_version_from_config(config)
    data_root = args.data_root or Path(os.environ.get("DATA_ROOT", config["paths"]["data_root"]))
    results_dir = args.results_dir or Path(config["paths"]["results_dir"])
    timeout_s = float(config["sql"]["timeout_seconds"])

    examples = load_ehrsql_split(data_root, args.split)
    lines = [json.loads(raw) for raw in args.predictions.read_text(encoding="utf-8").splitlines() if raw.strip()]
    aligned = align_predictions(examples, lines)
    gold_failure_ids = gold_failure_ids_for_split(config, args.split, version)
    summary = score_ehrsql_dataset(
        examples,
        [line["predicted_sql"] for line in aligned],
        database_path(data_root),
        timeout_s,
        known_gold_failure_ids=gold_failure_ids,
        scorer_version=version,
    )

    original = json.loads(args.result.read_text(encoding="utf-8")) if args.result else {}
    base_name = original.get("run_name") or args.predictions.stem
    run_name = f"{base_name}_scorer_v{version}"
    today = date.today().isoformat()
    result_path = results_dir / f"{today}_{run_name}.json"
    predictions_path = results_dir / "predictions" / f"{run_name}.jsonl"
    for path in (result_path, predictions_path):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite {path}.")

    result = {key: value for key, value in original.items() if key not in METRIC_FIELDS}
    result.update({key: summary[key] for key in METRIC_FIELDS})
    result.update(
        {
            "run_name": run_name,
            "date": today,
            "split": args.split,
            "gold_failure_ids": sorted(gold_failure_ids),
            "rescored_from": {
                "predictions": {"path": str(args.predictions), "sha256": sha256(args.predictions)},
                "result": {"path": str(args.result), "sha256": sha256(args.result)} if args.result else None,
                "original_date": original.get("date"),
                "original_git_commit": original.get("git_commit"),
                "original_scorer_version": original.get("scorer_version", 1),
            },
            "git_commit": git_commit(),
            "notes": f"Re-scored with EHRSQL scorer v{version}; predicted SQL unchanged.",
        }
    )
    settings = dict(result.get("settings", {}))
    settings.update({"timeout_s": timeout_s, "fixed_gold_failure_count": len(gold_failure_ids), "scorer_version": version})
    result["settings"] = settings

    results_dir.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    predictions_path.parent.mkdir(parents=True, exist_ok=True)
    with predictions_path.open("w", encoding="utf-8") as file:
        for line in rescored_lines(aligned, summary["outcomes"]):
            file.write(json.dumps(line, ensure_ascii=False) + "\n")
    print(
        f"{run_name}: answerable EX {summary['answerable_ex']:.1%} ({summary['n_correct']}/{summary['n_scored']}), "
        f"valid SQL {summary['valid_sql_rate']:.1%} ({summary['n_valid']}/{summary['n_answerable']}), "
        f"abstention {summary['n_correct_abstentions']}/{summary['n_impossible']}, "
        f"unsafe {summary['n_unsafe_answers']}, unnecessary abstentions {summary['n_unnecessary_abstentions']}"
    )
    print(f"-> {result_path}\n-> {predictions_path}")


if __name__ == "__main__":
    main()
