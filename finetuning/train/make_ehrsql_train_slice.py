"""Pick the Stage B3 held-out EHRSQL train slice (500 records, seed 42).

The slice is drawn from SFT records that the Validation Agent accepted. It is
kept out of the adapter's training data and out of the Phase 4 retrieval store,
and is used for all tuning (see docs/STAGE_B3_SPEC.md section 1).

Run locally (no model, tokenizer, GPU or download needed):
    python finetuning/train/make_ehrsql_train_slice.py \
      --data-root data/raw/ehrsql/dataset/ehrsql \
      --sft-report results/2026-11-10_stageb3_ehrsql_mimic_iii_sft_prep.json \
      --validation-results validation_reports/2026-12-08_ehrsql_train_full/results.jsonl
"""

from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys
from typing import Iterable

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from common.datasets.ehrsql import _split_path, load_ehrsql_split


VALIDATION_ID_PREFIX = "ehrsql_train_"


def sft_ids(answerable_ids: Iterable[str], dropped_ids: Iterable[str]) -> set[str]:
    """Return the SFT record IDs: answerable train IDs minus the length-dropped ones."""
    answerable = [str(value) for value in answerable_ids]
    if len(set(answerable)) != len(answerable):
        raise ValueError("Duplicate IDs in the answerable train records.")
    dropped = {str(value) for value in dropped_ids}
    missing = dropped - set(answerable)
    if missing:
        raise ValueError(f"{len(missing)} dropped IDs are not train IDs.")
    return set(answerable) - dropped


def accepted_ids(validation_lines: Iterable[str]) -> set[str]:
    """Return raw EHRSQL IDs whose Validation Agent status is ``accepted``."""
    accepted: set[str] = set()
    for line in validation_lines:
        if not line.strip():
            continue
        record = json.loads(line)
        record_id = str(record["id"])
        if not record_id.startswith(VALIDATION_ID_PREFIX):
            raise ValueError(f"Not an EHRSQL train validation ID: {record_id}")
        if record["status"] == "accepted":
            accepted.add(record_id.removeprefix(VALIDATION_ID_PREFIX))
    return accepted


def select_slice(pool: set[str], size: int, seed: int) -> list[str]:
    """Draw ``size`` IDs from the sorted pool with a seeded generator; return them sorted."""
    if size > len(pool):
        raise ValueError(f"Slice size {size} exceeds pool size {len(pool)}.")
    return sorted(random.Random(seed).sample(sorted(pool), size))


def check_count(name: str, actual: int, expected: int) -> None:
    """Stop when a count differs from the recorded value."""
    if actual != expected:
        raise ValueError(f"{name}: expected {expected}, found {actual}.")


def sha256(path: Path) -> str:
    """Return the SHA-256 hex digest of one file."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_commit() -> str | None:
    """Return the short Git revision if available."""
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=PROJECT_ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--sft-report", type=Path, required=True)
    parser.add_argument("--validation-results", type=Path, required=True)
    parser.add_argument("--size", type=int, default=500)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--expect-sft", type=int, default=8959)
    parser.add_argument("--expect-pool", type=int, default=8731)
    parser.add_argument("--output", type=Path, default=None)
    return parser


def main() -> None:
    """Select the slice, check every count, and write the slice JSON."""
    args = build_parser().parse_args()
    examples = load_ehrsql_split(args.data_root, "train")
    answerable = [str(example["id"]) for example in examples if not example["is_impossible"]]
    report = json.loads(args.sft_report.read_text(encoding="utf-8"))
    sft = sft_ids(answerable, report["dropped_ids"])
    check_count("SFT records", len(sft), args.expect_sft)
    check_count("SFT records vs report n_kept", len(sft), int(report["n_kept"]))
    with args.validation_results.open(encoding="utf-8") as file:
        accepted = accepted_ids(file)
    pool = sft & accepted
    check_count("pool (SFT and accepted)", len(pool), args.expect_pool)
    slice_ids = select_slice(pool, args.size, args.seed)
    check_count("slice", len(slice_ids), args.size)

    today = date.today().isoformat()
    output = args.output or Path("results") / f"{today}_stageb3_ehrsql_train_slice.json"
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite {output}.")
    train_file = _split_path(args.data_root, "train")
    result = {
        "run_name": "stageb3_ehrsql_train_slice",
        "date": today,
        "stage": "B",
        "step": "B3",
        "dataset": "EHRSQL v1.5.0 MIMIC-III",
        "split": "train",
        "purpose": "Held-out tuning slice: excluded from adapter training and the retrieval store.",
        "method": "random.Random(seed).sample(sorted(pool), size), result sorted",
        "seed": args.seed,
        "n_answerable": len(answerable),
        "n_sft": len(sft),
        "n_accepted": len(accepted),
        "n_pool": len(pool),
        "n_slice": len(slice_ids),
        "n_training_after_slice": len(sft) - len(slice_ids),
        "inputs": {
            "train_file": {"path": str(train_file), "sha256": sha256(train_file)},
            "sft_report": {"path": str(args.sft_report), "sha256": sha256(args.sft_report)},
            "validation_results": {
                "path": str(args.validation_results),
                "sha256": sha256(args.validation_results),
            },
        },
        "git_commit": git_commit(),
        "slice_ids": slice_ids,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"sft={len(sft)} accepted={len(accepted)} pool={len(pool)} slice={len(slice_ids)} "
        f"training_after_slice={len(sft) - len(slice_ids)} -> {output}"
    )


if __name__ == "__main__":
    main()
