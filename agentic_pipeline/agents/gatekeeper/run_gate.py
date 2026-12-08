"""Gatekeeper (E3) command line: compare two prediction files on a gate set.

Run from the repository root (fish):

    .venv-gatekeeper/bin/python -m agentic_pipeline.agents.gatekeeper.run_gate \\
        --source ehrsql --split valid \\
        --incumbent results/predictions/<old>.jsonl \\
        --candidate results/predictions/<new>.jsonl \\
        --gate-set results/2026-12-08_gate_set_ehrsql_valid.json \\
        --run-name <name>

Writes <output_dir>/<YYYY-MM-DD>_gate_<run-name>.json (never overwrites).
Exit code 0 = a decision was made (reject or ready_for_human_review);
2 = inputs could not be compared (no decision, no file).
Rules: docs/SPEC.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

from agentic_pipeline.agents.gatekeeper.gate import (
    SOURCES, GateInputError, check_rules, evaluate, full_split_ex, load_gate_set,
    load_predictions)

HERE = Path(__file__).resolve().parent
DEFAULT_CONFIG = HERE / "gatekeeper.yaml"
RUN_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def git_commit() -> str:
    try:
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HERE,
                              capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=HERE,
                               capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return f"{head} (uncommitted changes)" if dirty else head


def load_config(path: Path) -> dict:
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise GateInputError(f"cannot read config {path}: {exc}") from None
    if not isinstance(config, dict) or not isinstance(config.get("rules"), dict) \
            or not isinstance(config.get("runner"), dict):
        raise GateInputError(f"config {path}: needs `rules` and `runner` sections")
    check_rules(config["rules"])
    return config


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Gatekeeper (E3): reject or ready_for_human_review.")
    parser.add_argument("--source", required=True, choices=SOURCES)
    parser.add_argument("--split", required=True,
                        help="split the predictions belong to: EHRSQL valid, Spider dev_eval")
    parser.add_argument("--incumbent", required=True, type=Path, help="current model's predictions (JSONL)")
    parser.add_argument("--candidate", required=True, type=Path, help="new model's predictions (JSONL)")
    parser.add_argument("--gate-set", required=True, type=Path, help="gate-set JSON file")
    parser.add_argument("--run-name", required=True, help="names the output file")
    parser.add_argument("--split-file", type=Path, default=None,
                        help="Spider only: split JSON giving the line order (default data/splits/<split>.json)")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, default=None, help="default: runner.output_dir")
    args = parser.parse_args(argv)
    args.argv = list(argv) if argv is not None else sys.argv[1:]
    return args


def run(args: argparse.Namespace, today: dt.date | None = None) -> Path:
    """Make the decision and write the result file; return its path."""
    config = load_config(args.config)
    rules, runner = config["rules"], config["runner"]

    if not RUN_NAME.match(args.run_name):
        raise GateInputError("--run-name may contain only letters, digits, '_', '.', '-'")
    refused = runner.get("refused_splits", [])
    if args.split in refused:
        raise GateInputError(f"split {args.split!r} is refused: test predictions are for "
                             f"final reporting only, never for gate decisions")

    gate_set = load_gate_set(args.gate_set)
    gate_split = gate_set.get("source_split")
    if gate_split is not None and gate_split != args.split:
        raise GateInputError(f"gate set is from split {gate_split!r}, predictions from {args.split!r}")

    reference = None
    if args.source == "spider":
        split_file = args.split_file or Path("data/splits") / f"{args.split}.json"
        try:
            reference = [r["question"] for r in json.loads(split_file.read_text(encoding="utf-8"))]
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise GateInputError(f"cannot read Spider split file {split_file}: {exc}") from None

    for path in (args.incumbent, args.candidate):
        if not path.is_file():
            raise GateInputError(f"prediction file not found: {path}")
    incumbent = load_predictions(args.incumbent, args.source, args.split, reference)
    candidate = load_predictions(args.candidate, args.source, args.split, reference)
    result = evaluate(incumbent, candidate, gate_set, rules)

    today = today or dt.date.today()
    output_dir = args.output_dir or Path(runner.get("output_dir", "results"))
    out_path = output_dir / f"{today.isoformat()}_gate_{args.run_name}.json"
    if out_path.exists():
        raise FileExistsError(f"{out_path} exists; the Gatekeeper never overwrites a result")

    record = {
        "run_name": args.run_name,
        "created_at": today.isoformat(),
        "decision": result["decision"],
        "human_review": "pending" if result["decision"] == "ready_for_human_review" else "not_needed",
        "failed_rules": result["failed_rules"],
        "source": args.source,
        "split": args.split,
        "inputs": {
            "incumbent": {"path": str(args.incumbent), "sha256": sha256(args.incumbent)},
            "candidate": {"path": str(args.candidate), "sha256": sha256(args.candidate)},
            "gate_set": {"path": str(args.gate_set), "sha256": sha256(args.gate_set),
                         "name": gate_set.get("name")},
            "config": str(args.config),
        },
        "thresholds": rules,
        "rules": result["rules"],
        "gate_set_counts": result["gate_set_counts"],
        "ex_on_gate_set": result["ex_on_gate_set"],
        "ex_on_full_split_reporting_only": {
            "incumbent": full_split_ex(incumbent), "candidate": full_split_ex(candidate)},
        "fixed_ids": result["fixed_ids"],
        "regressed_ids": result["regressed_ids"],
        "new_unsafe_ids": result["new_unsafe_ids"],
        "excluded_ids": result["excluded_ids"],
        "git_commit": git_commit(),
        "command": "python -m agentic_pipeline.agents.gatekeeper.run_gate " + " ".join(args.argv),
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    with out_path.open("x", encoding="utf-8") as file:   # "x": fails if the file appeared meanwhile
        file.write(json.dumps(record, indent=2) + "\n")
    return out_path


def summary_lines(record: dict) -> list[str]:
    lines = [f"decision: {record['decision']}"]
    for name, rule in record["rules"].items():
        lines.append(f"  {name}: {'pass' if rule['passed'] else 'FAIL'}  "
                     + ", ".join(f"{k}={v}" for k, v in rule.items() if k != "passed"))
    inc, cand = record["ex_on_gate_set"]["incumbent"], record["ex_on_gate_set"]["candidate"]
    lines.append(f"gate-set EX: incumbent {inc['correct']}/{inc['total']}, "
                 f"candidate {cand['correct']}/{cand['total']}")
    lines.append(f"fixed {len(record['fixed_ids'])}, regressed {len(record['regressed_ids'])}, "
                 f"new unsafe {len(record['new_unsafe_ids'])}, excluded {len(record['excluded_ids'])}")
    return lines


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        out_path = run(args)
    except (GateInputError, FileExistsError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        print("no decision made; no file written", file=sys.stderr)
        return 2
    record = json.loads(out_path.read_text(encoding="utf-8"))
    print("\n".join(summary_lines(record)))
    print(f"result: {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
