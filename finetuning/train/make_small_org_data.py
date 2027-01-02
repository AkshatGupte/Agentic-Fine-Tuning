"""Training files for the small-organization test (docs/SMALL_ORG_SPEC.md, sections 2 and 3).

For each draw: A = 100 real pairs, B = A + the approved generated pairs, C = A + as many other real
pairs. Every file has 960 lines, so every model trains for 60 steps of 16.

Step 1, local: collect the pairs the user marked correct (holds MIMIC-III values: never in git):
    .venv-validation/bin/python -m finetuning.train.make_small_org_data approved \
        --out data/generated/approved_pairs.jsonl \
        --review data/generated/pilot/review.csv --review data/generated/pilot2/review_marked.csv
Step 2, Kaggle:
    python -m finetuning.train.make_small_org_data prepare --data-root <EHRSQL> \
        --pairs approved_pairs.jsonl --out /kaggle/working/small_org/data
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import random
from typing import Any, Callable, Mapping, Sequence

from common.datasets.ehrsql import database_path
from common.sql.schema import get_schema
from finetuning.harness.ehrsql_retrieval import load_store
from finetuning.train.make_ehrsql_sft_data import build_record, load_config, token_length

REAL_PAIRS = 100
DRAWS = (1, 2, 3)
LINES = 960
CONFIG = Path("finetuning/configs/train_small_org.yaml")
SFT_REPORT = Path("results/2026-11-10_stageb3_ehrsql_mimic_iii_sft_prep.json")
SLICE_FILE = Path("results/2026-12-09_stageb3_ehrsql_train_slice.json")
Record = dict[str, Any]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collect_approved(reviews: Sequence[Path]) -> list[Record]:
    """Return the pairs marked ``y`` or ``yes`` in each review file; their SQL comes from ``pairs.jsonl`` beside it.

    Columns are found by content, because a review may have an extra column for the reason.
    """
    approved: list[Record] = []
    for review in reviews:
        with (review.parent / "pairs.jsonl").open(encoding="utf-8") as file:
            pairs = {pair["id"]: pair for pair in map(json.loads, file)}
        with review.open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.reader(file))[1:]
        for number, row in enumerate(rows, start=2):
            ids = [cell for cell in row if cell in pairs]
            mark = row[0].strip().lower() if row else ""
            if len(ids) != 1 or mark not in {"y", "yes", "n", "no"}:
                raise ValueError(f"{review}, row {number}: needs one known ID and a y/n mark in the first column.")
            if mark in {"y", "yes"}:
                pair = pairs[ids[0]]
                approved.append({"id": pair["id"], "question": pair["question"], "query": pair["sql"]})
    if len({pair["id"] for pair in approved}) != len(approved):
        raise ValueError("A pair is approved twice.")
    return approved


def fill(records: Sequence[Record], lines: int, rng: random.Random) -> list[Record]:
    """Repeat the records evenly, in a new random order each time, until there are ``lines`` of them."""
    output: list[Record] = []
    while len(output) < lines:
        output += rng.sample(list(records), len(records))
    return output[:lines]


def build_sets(store: Sequence[Record], generated: Sequence[Record], draw: int, real: int = REAL_PAIRS) -> dict[str, list[Record]]:
    """Return the records of A, B and C for one draw."""
    ordered = sorted(store, key=lambda record: record["id"])
    chosen = random.Random(f"small-org:{draw}").sample(ordered, real + len(generated))
    return {"A": chosen[:real], "B": chosen[:real] + list(generated), "C": chosen}


def prepare(out: Path, store: Sequence[Record], generated: Sequence[Record], schema: str,
            length: Callable[[dict[str, str]], int], max_length: int,
            real: int = REAL_PAIRS, lines: int = LINES, draws: Sequence[int] = DRAWS) -> dict[str, Any]:
    """Write one training file per model and ``plan.json`` (IDs and checksums only)."""
    out.mkdir(parents=True, exist_ok=False)

    def sft(record: Mapping[str, Any]) -> dict[str, str]:
        return build_record({**record, "is_impossible": False}, schema)

    fitting = [record for record in generated if length(sft(record)) <= max_length]
    plan: dict[str, Any] = {"real_pairs": real, "lines": lines, "generated_ids": [record["id"] for record in fitting],
                            "too_long_generated": len(generated) - len(fitting), "models": {}}
    for draw in draws:
        for name, records in build_sets(store, fitting, draw, real).items():
            rng = random.Random(f"small-org:{draw}:{name}")
            path = out / f"draw{draw}_{name}.jsonl"
            path.write_text("".join(json.dumps(sft(record), ensure_ascii=False) + "\n"
                                    for record in fill(records, lines, rng)), encoding="utf-8")
            plan["models"][path.stem] = {"ids": [record["id"] for record in records], "sha256": sha256(path)}
    (out / "plan.json").write_text(json.dumps(plan, indent=1) + "\n", encoding="utf-8")
    return plan


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    approved = steps.add_parser("approved")
    approved.add_argument("--review", type=Path, action="append", required=True)
    approved.add_argument("--out", type=Path, required=True)
    files = steps.add_parser("prepare")
    files.add_argument("--data-root", type=Path, required=True)
    files.add_argument("--pairs", type=Path, required=True)
    files.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.step == "approved":
        pairs = collect_approved(args.review)
        with args.out.open("x", encoding="utf-8") as file:
            file.writelines(json.dumps(pair, ensure_ascii=False) + "\n" for pair in pairs)
        print(f"{len(pairs)} approved pairs, sha256 {sha256(args.out)}")
        return

    from transformers import AutoTokenizer

    config = load_config(CONFIG)
    tokenizer = AutoTokenizer.from_pretrained(config["model_name"])
    with args.pairs.open(encoding="utf-8") as file:
        generated = [json.loads(line) for line in file]
    plan = prepare(args.out, load_store(args.data_root, SFT_REPORT, SLICE_FILE), generated,
                   get_schema(database_path(args.data_root)), lambda record: token_length(record, tokenizer),
                   int(config["max_seq_length"]))
    print(json.dumps({"models": list(plan["models"]), "generated": len(plan["generated_ids"]),
                      "too_long_generated": plan["too_long_generated"], "pairs_sha256": sha256(args.pairs)}, indent=1))


if __name__ == "__main__":
    main()
