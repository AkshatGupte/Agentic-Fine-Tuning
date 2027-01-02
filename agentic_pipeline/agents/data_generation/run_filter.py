"""Run E1 steps 6-7: Validation Agent, then the leakage and duplicate filter (docs/SPEC.md §3).

Reads ``generated.jsonl`` of a finished generation run and writes into the same folder:

- ``pairs.jsonl``: the final pairs, as Validation Agent input records;
- ``dropped_filter.jsonl``: every pair dropped here, with the reason;
- ``review.csv``: a random sample for a person to read (SPEC §5);
- ``summary_filter.json``: counts only;
- ``validation/``: the Validation Agent's own report.

The folder holds MIMIC-III values and stays git-ignored; the terminal shows counts only. The
closed ``test`` split is never read. No model is needed.

Example (from the repository root):
    .venv-validation/bin/python -m agentic_pipeline.agents.data_generation.run_filter \
        --run-dir data/generated/pilot --data-root data/raw/ehrsql/dataset/ehrsql
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
from collections import Counter
from pathlib import Path
from typing import Any, Mapping, Sequence

from agentic_pipeline.agents.data_generation.prompts import load_settings, rng_for
from agentic_pipeline.agents.validation import adapters
from agentic_pipeline.agents.validation.leakage import PreparedSet, prepare
from agentic_pipeline.agents.validation.run_leakage import SLICE_FILE, git_commit, sha256
from agentic_pipeline.agents.validation.run_validation import DEFAULT_CONFIG
from agentic_pipeline.agents.validation.run_validation import run as run_validation
from common.datasets.ehrsql import MIMIC_III_DB_ID

Record = dict[str, Any]


def to_records(pairs: Sequence[Mapping[str, Any]], run_name: str) -> list[Record]:
    """Convert generated pairs to Validation Agent input records (DATA_CONTRACT section 1)."""
    return [{
        "id": f"generated_{run_name}_{pair['index']}",
        "question": pair["question"],
        "sql": pair["sql"],
        "db_id": MIMIC_III_DB_ID,
        "is_impossible": False,
        "role": "train",
        "source": "generated",
        "split": "generated",
        "original": dict(pair),
    } for pair in pairs]


def load_references(data_root: Path, slice_file: Path = SLICE_FILE) -> dict[str, list[Record]]:
    """Load the records that no generated pair may repeat: ``valid``, the held-out slice, ``train``."""
    held_out = {f"ehrsql_train_{value}" for value in json.loads(slice_file.read_text(encoding="utf-8"))["slice_ids"]}
    train = adapters.load_ehrsql(data_root, "train")
    references = {
        "valid": adapters.load_ehrsql(data_root, "valid"),
        "slice": [record for record in train if record["id"] in held_out],
        "train": [record for record in train if record["id"] not in held_out],
    }
    if len(references["slice"]) != len(held_out):
        raise ValueError(f"Found {len(references['slice'])} of {len(held_out)} slice records.")
    return references


def split_by_status(outputs: Sequence[Mapping[str, Any]]) -> tuple[list[Record], list[Record]]:
    """Step 6: return the ``accepted`` records and the dropped ones with their codes."""
    accepted, dropped = [], []
    for output in outputs:
        record = output["record"]
        if output["status"] == "accepted":
            accepted.append(record)
        else:
            codes = sorted({issue["code"] for issue in output["errors"] + output["warnings"]})
            dropped.append({"id": record["id"], "step": "validation", "reason": output["status"], "codes": codes,
                            "question": record["question"], "sql": record["sql"]})
    return accepted, dropped


def remove_repeats(
    records: Sequence[Record], references: Mapping[str, PreparedSet]
) -> tuple[list[Record], list[Record]]:
    """Step 7: drop records whose question or SQL (values kept) is in a reference set or an earlier record."""
    known = {
        name: ({r.question for r in reference.records if r.question is not None},
               {r.sql for r in reference.records if r.sql is not None})
        for name, reference in references.items()
    }
    known["generated"] = (set(), set())
    kept, dropped = [], []
    for record, keys in zip(records, prepare(records).records, strict=True):
        reason = next((f"{name}_{level}" for name, (questions, queries) in known.items()
                       for level, found in (("question", keys.question in questions), ("sql", keys.sql in queries))
                       if found), None)
        if reason is not None:
            dropped.append({"id": record["id"], "step": "leakage", "reason": reason,
                            "question": record["question"], "sql": record["sql"]})
            continue
        known["generated"][0].add(keys.question)
        known["generated"][1].add(keys.sql)
        kept.append(record)
    return kept, dropped


def shared_patterns(records: Sequence[Record], reference: PreparedSet) -> int:
    """Count records whose masked SQL pattern also appears in the reference set (reported only)."""
    patterns = {r.template for r in reference.records if r.template is not None}
    return sum(keys.template in patterns for keys in prepare(records).records)


def write_review(path: Path, records: Sequence[Record], count: int, seed: int) -> int:
    """Write a random sample with an empty yes/no column; return its size."""
    sample = rng_for(seed, "review", 0).sample(list(records), min(count, len(records)))
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["question matches SQL (yes/no)", "question", "sql", "id"])
        writer.writerows(["", record["question"], record["sql"], record["id"]] for record in sample)
    return len(sample)


def _write_lines(path: Path, items: Sequence[Mapping[str, Any]]) -> None:
    path.write_text("".join(json.dumps(item) + "\n" for item in items), encoding="utf-8")


def run(
    run_dir: Path, db_root: Path, references: Mapping[str, Sequence[Record]], settings: Mapping[str, Any],
    config_path: Path = DEFAULT_CONFIG,
) -> dict[str, Any]:
    """Filter one generation run and return the summary. Refuses to overwrite an earlier result."""
    source = run_dir / "generated.jsonl"
    if (run_dir / "validation").exists():
        raise FileExistsError(f"{run_dir / 'validation'} exists: this run was already filtered.")
    pairs = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines()]
    records = to_records(pairs, run_dir.name)

    if records:
        report = run_validation(records, db_root, config_path, run_dir, "validation",
                                {"source": "generated", "split": "generated"})
        outputs = [json.loads(line) for line in (report / "results.jsonl").open(encoding="utf-8")]
    else:
        outputs = []
    accepted, not_accepted = split_by_status(outputs)
    prepared = {name: prepare(items) for name, items in references.items()}
    kept, repeats = remove_repeats(accepted, prepared)

    _write_lines(run_dir / "pairs.jsonl", kept)
    _write_lines(run_dir / "dropped_filter.jsonl", not_accepted + repeats)
    reviewed = write_review(run_dir / "review.csv", kept, settings["pilot"]["review_pairs"], settings["seed"])
    summary = {
        "component": "data_generation_e1_filter",
        "git_commit": git_commit(),
        "generated_sha256": sha256(source),
        "reference_sizes": {name: len(items) for name, items in references.items()},
        "counts": {"generated": len(records), "after_validation": len(accepted), "final_pairs": len(kept)},
        "validation_status": dict(Counter(output["status"] for output in outputs)),
        "validation_codes_of_dropped": dict(Counter(code for item in not_accepted for code in item["codes"])),
        "leakage_reasons": dict(Counter(item["reason"] for item in repeats)),
        "final_with_new_pattern": sum(record["original"]["new_pattern"] for record in kept),
        "final_sharing_a_pattern_with_valid": shared_patterns(kept, prepared["valid"]),
        "review_sample": reviewed,
    }
    (run_dir / "summary_filter.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--run-dir", type=Path, required=True, help="Folder of a finished generation run")
    parser.add_argument("--data-root", type=Path, required=True, help="EHRSQL folder with the database and splits")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)
    summary = run(args.run_dir, args.data_root, load_references(args.data_root), load_settings())
    print(json.dumps(summary, indent=2))
    print(f"Pairs to read: {args.run_dir / 'review.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
