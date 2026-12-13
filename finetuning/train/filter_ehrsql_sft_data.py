"""Remove the Stage B3 held-out slice from the EHRSQL SFT JSONL (8,959 -> 8,459).

Lines are copied byte-for-byte; only lines whose ``id`` is in the slice are
left out. Every count is checked; on any mismatch nothing is written
(see docs/STAGE_B3_SPEC.md section 2).

Run on Kaggle (CPU is enough):
    python finetuning/train/filter_ehrsql_sft_data.py \
      --data-file /kaggle/input/datasets/akshatgupte/dataset-json/ehrsql_mimic_iii_prompt_b.jsonl \
      --slice results/2026-12-09_stageb3_ehrsql_train_slice.json \
      --output /kaggle/working/sft/ehrsql_mimic_iii_prompt_b_minus_slice.jsonl
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def sha256(path: Path) -> str:
    """Return the SHA-256 hex digest of one file."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def filter_lines(
    lines: list[bytes], slice_ids: set[str], expect_input: int, expect_output: int
) -> list[bytes]:
    """Return the lines whose ``id`` is not in the slice, after checking every count."""
    ids: list[str] = []
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            raise ValueError(f"Empty line {number} in the SFT file.")
        ids.append(str(json.loads(line)["id"]))
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate IDs in the SFT file.")
    if len(ids) != expect_input:
        raise ValueError(f"SFT file: expected {expect_input} records, found {len(ids)}.")
    missing = slice_ids - set(ids)
    if missing:
        raise ValueError(f"{len(missing)} slice IDs are not in the SFT file.")
    kept = [line for line, record_id in zip(lines, ids, strict=True) if record_id not in slice_ids]
    if len(kept) != expect_output:
        raise ValueError(f"Output: expected {expect_output} records, found {len(kept)}.")
    return kept


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-file", type=Path, required=True)
    parser.add_argument("--slice", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expect-input", type=int, default=8959)
    parser.add_argument("--expect-output", type=int, default=8459)
    return parser


def main() -> None:
    """Filter the SFT file and print counts and checksums."""
    args = build_parser().parse_args()
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite {args.output}.")
    slice_ids = {str(value) for value in json.loads(args.slice.read_text(encoding="utf-8"))["slice_ids"]}
    lines = args.data_file.read_bytes().splitlines(keepends=True)
    kept = filter_lines(lines, slice_ids, args.expect_input, args.expect_output)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(b"".join(kept))
    print(f"input={len(lines)} slice={len(slice_ids)} output={len(kept)}")
    print(f"input  sha256 {sha256(args.data_file)}  {args.data_file}")
    print(f"slice  sha256 {sha256(args.slice)}  {args.slice}")
    print(f"output sha256 {sha256(args.output)}  {args.output}")


if __name__ == "__main__":
    main()
