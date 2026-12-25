"""Run the train/test leakage check and write its report (docs/M2B_LEAKAGE_SPEC.md).

Report only: splits, records and statuses stay as they are. The report holds IDs,
counts and file hashes, never question text or SQL. ``--show-samples`` prints a few
matching questions and queries to the terminal for a person to check.

Examples (run from the repository root):
    .venv-validation/bin/python -m agentic_pipeline.agents.validation.run_leakage \
        --source ehrsql --data-root data/raw/ehrsql/dataset/ehrsql --show-samples 5
    .venv-validation/bin/python -m agentic_pipeline.agents.validation.run_leakage \
        --source spider --train data/splits/train_sft.json --dev data/splits/dev_eval.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import subprocess
from datetime import date
from pathlib import Path
from typing import Any

from agentic_pipeline.agents.validation import adapters
from agentic_pipeline.agents.validation.leakage import LEVELS, PAIR_LEVELS, compare, prepare
from common.datasets.ehrsql import _split_path
from finetuning.harness.ehrsql_retrieval import STORE_SIZE, load_store

REPO_ROOT = Path(__file__).resolve().parents[3]
SFT_REPORT = REPO_ROOT / "results/2026-11-10_stageb3_ehrsql_mimic_iii_sft_prep.json"
SLICE_FILE = REPO_ROOT / "results/2026-12-09_stageb3_ehrsql_train_slice.json"
SAMPLE_SEED = 42

Records = list[dict[str, Any]]


def sha256(path: Path) -> str:
    """Return the SHA-256 of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_commit() -> str | None:
    """Return the short commit, with ``-dirty`` when the working tree has changes."""
    try:
        head = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
        changes = subprocess.run(
            ["git", "status", "--porcelain"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return f"{head}-dirty" if changes else head


def _input(path: Path, root: Path) -> dict[str, str]:
    """Describe an input file by its path under ``root``, so no local folder names are stored."""
    return {"path": path.resolve().relative_to(root.resolve()).as_posix(), "sha256": sha256(path)}


def load_ehrsql_sets(
    data_root: Path, sft_report: Path = SFT_REPORT, slice_file: Path = SLICE_FILE, expected: int | None = STORE_SIZE
) -> tuple[dict[str, Records], dict[str, Any]]:
    """Load train_full, train_used, valid and test, plus the description of their input files.

    ``train_used`` is the adapter's training set, which is also the Prompt C store;
    ``load_store`` rebuilds it from the recorded ID lists and checks its size.
    """
    sets = {
        "train_full": adapters.load_ehrsql(data_root, "train"),
        "valid": adapters.load_ehrsql(data_root, "valid"),
        "test": adapters.load_ehrsql(data_root, "test"),
    }
    used_ids = {f"ehrsql_train_{record['id']}" for record in load_store(data_root, sft_report, slice_file, expected)}
    sets["train_used"] = [record for record in sets["train_full"] if record.get("id") in used_ids]
    if len(sets["train_used"]) != len(used_ids):
        raise ValueError(f"train_used has {len(sets['train_used'])} records, expected {len(used_ids)}.")
    inputs = {split: _input(_split_path(data_root, split), data_root) for split in ("train", "valid", "test")}
    inputs["sft_report"] = {"path": sft_report.name, "sha256": sha256(sft_report)}
    inputs["slice_file"] = {"path": slice_file.name, "sha256": sha256(slice_file)}
    return sets, inputs


EHRSQL_COMPARISONS = (
    ("train_used", "valid"),
    ("train_full", "valid"),
    ("train_used", "test"),
    ("train_full", "test"),
    ("valid", "test"),
)
SPIDER_COMPARISONS = (("train", "dev"),)


def build_report(
    source: str, sets: dict[str, Records], comparisons: tuple[tuple[str, str], ...], inputs: dict[str, Any], today: date
) -> dict[str, Any]:
    """Run every comparison and collect the report."""
    prepared = {name: prepare(records) for name, records in sets.items()}
    return {
        "check": "validation_m2b_leakage",
        "source": source,
        "created_at": today.isoformat(),
        "git_commit": git_commit(),
        "inputs": inputs,
        "set_sizes": {name: len(records) for name, records in sets.items()},
        "comparisons": [
            {"left": left, "right": right, **compare(prepared[left], prepared[right])} for left, right in comparisons
        ],
    }


def write_report(report: dict[str, Any], output_dir: Path) -> Path:
    """Write ``<date>_leakage_<source>.json``; raise ``FileExistsError`` if it already exists."""
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{report['created_at']}_leakage_{report['source']}.json"
    with path.open("x", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False)
        file.write("\n")
    return path


def summary_lines(report: dict[str, Any]) -> list[str]:
    """Return one line per comparison, level, side and group."""
    lines = []
    for comparison in report["comparisons"]:
        lines.append(f"{comparison['left']} <-> {comparison['right']}")
        for level in LEVELS:
            result = comparison["levels"][level]
            for side in ("left", "right"):
                for group, counts in result[side].items():
                    if counts["total"]:
                        share = 100 * counts["matched"] / counts["total"]
                        lines.append(
                            f"  {result['label']:<16}{comparison[side]:<11}{group:<11}"
                            f"{counts['matched']:>5} / {counts['total']:<5} {share:5.1f}%"
                        )
        lines.append(f"  same question, different SQL: {comparison['levels']['question']['pairs_with_different_sql']} "
                     f"of {len(comparison['levels']['question']['pairs'])} pairs")
        lines.append(f"  SQL not tokenized: {({s: len(i) for s, i in comparison['untokenized_ids'].items()})}, "
                     f"skipped records: {comparison['skipped_records']}")
    return lines


def sample_lines(report: dict[str, Any], sets: dict[str, Records], count: int) -> list[str]:
    """Return up to ``count`` random matching pairs per comparison and level (terminal only)."""
    by_id = {record["id"]: record for records in sets.values() for record in records if "id" in record}
    rng = random.Random(SAMPLE_SEED)
    lines = []
    for comparison in report["comparisons"]:
        for level in PAIR_LEVELS:
            pairs = comparison["levels"][level]["pairs"]
            lines.append(f"== {comparison['left']} <-> {comparison['right']}, {level}: {len(pairs)} pairs")
            for pair in rng.sample(pairs, min(count, len(pairs))):
                for record in map(by_id.__getitem__, pair):
                    lines.append(f"  {record['question']}\n      {record.get('sql')}")
                lines.append("")
    return lines


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", choices=("ehrsql", "spider"), required=True)
    parser.add_argument("--data-root", type=Path, help="EHRSQL folder with the split files (ehrsql)")
    parser.add_argument("--train", type=Path, help="Spider training JSON (spider)")
    parser.add_argument("--dev", type=Path, help="Spider evaluation JSON (spider)")
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "results", help="Report folder")
    parser.add_argument("--show-samples", type=int, default=0, metavar="N", help="Print N matches per level")
    args = parser.parse_args(argv)
    if args.source == "ehrsql" and args.data_root is None:
        parser.error("--source ehrsql needs --data-root")
    if args.source == "spider" and (args.train is None or args.dev is None):
        parser.error("--source spider needs --train and --dev")
    if args.show_samples < 0:
        parser.error("--show-samples must be 0 or more")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.source == "ehrsql":
        sets, inputs = load_ehrsql_sets(args.data_root)
        comparisons = EHRSQL_COMPARISONS
    else:
        sets = {"train": adapters.load_spider(args.train, "train"), "dev": adapters.load_spider(args.dev, "test")}
        inputs = {"train": _input(args.train, args.train.parent), "dev": _input(args.dev, args.dev.parent)}
        comparisons = SPIDER_COMPARISONS
    report = build_report(args.source, sets, comparisons, inputs, date.today())
    path = write_report(report, args.output_dir)
    print("\n".join(summary_lines(report)))
    if args.show_samples:
        print("\n".join(sample_lines(report, sets, args.show_samples)))
    print(f"Report: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
