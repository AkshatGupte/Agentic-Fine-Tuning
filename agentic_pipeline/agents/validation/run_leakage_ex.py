"""Compare EX on evaluation questions with and without training overlap (docs/M2B_LEAKAGE_SPEC.md section 5).

Reads the EHRSQL report of ``run_leakage.py`` (comparisons with ``train_used``) and
existing prediction files. It runs no model and no SQL. The result is descriptive:
it cannot prove that overlap caused a difference, and ``test`` numbers are for
reporting only (never for the gate, a threshold or a model choice).

Example (run from the repository root):
    .venv-validation/bin/python -m agentic_pipeline.agents.validation.run_leakage_ex \
        --leakage-report results/2026-12-25_leakage_ehrsql.json
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Any

from agentic_pipeline.agents.validation.leakage import PAIR_LEVELS
from agentic_pipeline.agents.validation.run_leakage import REPO_ROOT, git_commit, sha256, write_report

MIN_GROUP = 30  # Smaller groups are marked too small to interpret.
_PREFIX = "ehrsql_mimic_iii_"
_MODEL = "qwen2.5-coder-1.5b"
# All scored with scorer v2.
PREDICTIONS: dict[str, dict[str, str]] = {
    "valid": {
        "prompt_b": f"stageb2_{_PREFIX}promptB_{_MODEL}_valid_rerun_2026-12-13.jsonl",
        "adapter": f"stageb3_{_PREFIX}promptB_{_MODEL}_adapter_valid.jsonl",
        "prompt_c": f"phase4_{_PREFIX}promptC_k5_{_MODEL}_valid.jsonl",
        "adapter_confidence": f"phase3b_{_PREFIX}adapter_confidence_{_MODEL}_valid.jsonl",
    },
    "test": {
        "prompt_b": f"stageb2_{_PREFIX}promptB_{_MODEL}_test_rerun_2026-12-20.jsonl",
        "adapter": f"stageb3_{_PREFIX}promptB_{_MODEL}_adapter_test.jsonl",
        "prompt_c": f"phase4_{_PREFIX}promptC_k5_{_MODEL}_test.jsonl",
        "adapter_confidence": f"phase3b_{_PREFIX}adapter_confidence_{_MODEL}_test.jsonl",
    },
}


def matched_ids(report: dict[str, Any], split: str) -> tuple[dict[str, set[str]], int]:
    """Return the ``train_used``-matched IDs per level, and the split's answerable count."""
    for comparison in report["comparisons"]:
        if (comparison["left"], comparison["right"]) == ("train_used", split):
            levels = comparison["levels"]
            ids = {level: {right for _, right in levels[level]["pairs"]} for level in PAIR_LEVELS}
            return ids, levels["question"]["right"]["answerable"]["total"]
    raise ValueError(f"The leakage report has no train_used <-> {split} comparison.")


def read_correct(path: Path, split: str, expected: int) -> dict[str, bool]:
    """Read ``{contract ID: correct}`` for the answerable lines of a prediction file."""
    correct: dict[str, bool] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record["is_impossible"]:
            continue
        if record.get("gold_failed"):
            raise ValueError(f"{path.name}: gold SQL failed for {record['id']}; use scorer v2 files.")
        record_id = f"ehrsql_{split}_{record['id']}"
        if record_id in correct:
            raise ValueError(f"{path.name}: duplicate ID {record_id}")
        correct[record_id] = bool(record["correct"])
    if len(correct) != expected:
        raise ValueError(f"{path.name}: {len(correct)} answerable lines, expected {expected}.")
    return correct


def _group(values: list[bool]) -> dict[str, Any]:
    n = len(values)
    return {
        "correct": sum(values),
        "n": n,
        "ex_percent": round(100 * sum(values) / n, 1) if n else None,
        "too_small": n < MIN_GROUP,
    }


def ex_split(correct: dict[str, bool], matched: set[str]) -> dict[str, dict[str, Any]]:
    """Return EX for answerable questions with a match, without one, and overall."""
    return {
        "matched": _group([value for key, value in correct.items() if key in matched]),
        "other": _group([value for key, value in correct.items() if key not in matched]),
        "all": _group(list(correct.values())),
    }


def build_report(leakage_report: Path, predictions_dir: Path, today: date) -> dict[str, Any]:
    """Compute the EX split for every split, level and setup."""
    report = json.loads(leakage_report.read_text(encoding="utf-8"))
    results: dict[str, Any] = {}
    inputs = {"leakage_report": {"path": leakage_report.name, "sha256": sha256(leakage_report)}}
    for split, files in PREDICTIONS.items():
        matched, answerable = matched_ids(report, split)
        results[split] = {level: {} for level in PAIR_LEVELS}
        for setup, name in files.items():
            path = predictions_dir / name
            correct = read_correct(path, split, answerable)
            inputs[f"{split}_{setup}"] = {"path": name, "sha256": sha256(path)}
            for level in PAIR_LEVELS:
                results[split][level][setup] = ex_split(correct, matched[level])
    return {
        "check": "validation_m2b_leakage_ex_split",
        "source": "ehrsql_ex_split",
        "created_at": today.isoformat(),
        "git_commit": git_commit(),
        "note": "Descriptive only. test numbers are for reporting, never for decisions.",
        "min_group": MIN_GROUP,
        "inputs": inputs,
        "results": results,
    }


def summary_lines(report: dict[str, Any]) -> list[str]:
    """Return one line per split, level and setup."""
    lines = []
    for split, levels in report["results"].items():
        for level, setups in levels.items():
            lines.append(f"{split}, level {level}")
            for setup, groups in setups.items():
                cells = [
                    f"{name} {g['correct']}/{g['n']} = {g['ex_percent']}%{' (too small)' if g['too_small'] else ''}"
                    for name, g in groups.items()
                ]
                lines.append(f"  {setup:<20}" + " | ".join(cells))
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--leakage-report", type=Path, required=True, help="EHRSQL report of run_leakage.py")
    parser.add_argument("--predictions-dir", type=Path, default=REPO_ROOT / "results/predictions")
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "results", help="Report folder")
    args = parser.parse_args(argv)
    report = build_report(args.leakage_report, args.predictions_dir, date.today())
    path = write_report(report, args.output_dir)
    print("\n".join(summary_lines(report)))
    print(f"Report: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
