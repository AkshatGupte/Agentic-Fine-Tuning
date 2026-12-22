"""Draw a reproducible error-analysis sample from a scored EHRSQL prediction file (report only).

Per file: up to 20 failures on answerable questions (wrong or failing SQL; ABSTAIN on
answerable is not a failure here) and up to 20 impossible questions answered with SQL,
each drawn with ``random.Random(seed)`` from the sorted IDs. Writes a JSON file with an
empty ``cause`` per item and a Markdown view for reading. ``--summarize`` counts the
causes after they are filled in, accepting only the fixed lists below.
Decision: LOG 2026-12-21 (freeze §6 point 5).

Examples:
    python finetuning/harness/error_sample.py sample --split valid --label adapter \
      --predictions results/predictions/<file>.jsonl
    python finetuning/harness/error_sample.py summarize results/<date>_error_sample_valid_adapter.json
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path
import random
import re
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from finetuning.harness.ehrsql_scorer import is_abstention

PER_PILE = 20
SEED = 42
# Fixed before any sample is read (LOG 2026-12-21). One cause per item.
ANSWERABLE_CAUSES = {
    "schema": "wrong or invented table/column name",
    "syntax": "SQL does not parse or is cut off",
    "filter": "wrong condition or value (not date arithmetic)",
    "time": "wrong date/time window or date arithmetic",
    "join": "wrong or missing join / patient-admission link",
    "aggregation": "wrong counting, grouping, DISTINCT or ordering logic",
    "output_shape": "logic matches, result shape differs (e.g. no rows instead of 0, extra column)",
    "gold_doubt": "the reference SQL itself looks wrong or ambiguous",
    "other": "none of the above (note required)",
}
IMPOSSIBLE_CAUSES = {
    "not_in_database": "asks for data the database does not hold",
    "outside_sql": "asks for something that is not a database query (advice, prediction, action)",
    "vague": "too vague to answer as asked",
    "other": "none of the above (note required)",
}


def load_lines(path: Path) -> list[dict[str, Any]]:
    lines = [json.loads(t) for t in path.read_text(encoding="utf-8").splitlines() if t.strip()]
    ids = [str(line["id"]) for line in lines]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{path}: duplicate IDs.")
    return lines


def piles(lines: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Answerable failures (SQL written, not correct) and impossible questions answered with SQL."""
    answerable = [l for l in lines if not l["is_impossible"] and not l["correct"]
                  and not is_abstention(l["predicted_sql"])]
    impossible = [l for l in lines if l["is_impossible"] and l["unsafe_answer"]]
    return answerable, impossible


def draw(pile: list[dict[str, Any]], n: int = PER_PILE, seed: int = SEED) -> list[dict[str, Any]]:
    by_id = {str(l["id"]): l for l in pile}
    chosen = random.Random(seed).sample(sorted(by_id), min(n, len(by_id)))
    return [by_id[i] for i in chosen]


def item(line: dict[str, Any], pile: str) -> dict[str, Any]:
    return {"id": str(line["id"]), "pile": pile, "question": line.get("question"),
            "gold_sql": line.get("gold_sql"), "predicted_sql": line["predicted_sql"],
            "error_type": line.get("error_type"), "cause": None, "note": ""}


def build_sample(pred_path: Path, split: str, label: str) -> dict[str, Any]:
    lines = load_lines(pred_path)
    ans, imp = piles(lines)
    items = [item(l, "answerable") for l in draw(ans)] + [item(l, "impossible") for l in draw(imp)]
    return {
        "report": "error_sample", "date": date.today().isoformat(), "split": split, "label": label,
        "predictions": {"path": str(pred_path), "sha256": hashlib.sha256(pred_path.read_bytes()).hexdigest()},
        "seed": SEED, "per_pile": PER_PILE,
        "pile_sizes": {"answerable_failures": len(ans), "impossible_answered": len(imp)},
        "causes": {"answerable": ANSWERABLE_CAUSES, "impossible": IMPOSSIBLE_CAUSES},
        "items": items,
    }


def to_markdown(sample: dict[str, Any]) -> str:
    out = [f"# Error sample: {sample['label']} ({sample['split']})", "",
           f"Piles: {sample['pile_sizes']}; seed {sample['seed']}; source `{sample['predictions']['path']}`.", ""]
    for n, it in enumerate(sample["items"], 1):
        out += [f"## {n}. [{it['pile']}] `{it['id']}` ({it['error_type']})", "", f"**Q:** {it['question']}", "",
                "Gold:", "```sql", str(it["gold_sql"] or "(none: impossible)"), "```", "Predicted:", "```sql",
                it["predicted_sql"], "```", f"Cause: {it['cause'] or '_'}  {it['note']}".rstrip(), ""]
    return "\n".join(out) + "\n"


def summarize(sample: dict[str, Any]) -> dict[str, dict[str, int]]:
    """Count causes per pile; every item needs a cause from its pile's list, and 'other' needs a note."""
    counts: dict[str, Counter] = {"answerable": Counter(), "impossible": Counter()}
    allowed = {"answerable": ANSWERABLE_CAUSES, "impossible": IMPOSSIBLE_CAUSES}
    for it in sample["items"]:
        if it["cause"] not in allowed[it["pile"]]:
            raise ValueError(f"{it['id']}: cause {it['cause']!r} is not in the {it['pile']} list.")
        if it["cause"] == "other" and not it.get("note"):
            raise ValueError(f"{it['id']}: cause 'other' needs a note.")
        counts[it["pile"]][it["cause"]] += 1
    return {pile: dict(c.most_common()) for pile, c in counts.items()}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--split", required=True, choices=("valid", "test"))
    s.add_argument("--label", required=True)
    s.add_argument("--predictions", type=Path, required=True)
    s.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "results")
    s.add_argument("--allow-test", action="store_true", help="Required for test (Phase 7 only).")
    m = sub.add_parser("summarize")
    m.add_argument("sample_json", type=Path)
    return parser


def main(argv: list[str] | None = None) -> Path | dict:
    args = build_parser().parse_args(argv)
    if args.command == "summarize":
        result = summarize(json.loads(args.sample_json.read_text(encoding="utf-8")))
        print(json.dumps(result, indent=2))
        return result
    if args.split == "test" and not args.allow_test:
        raise SystemExit("Refusing test without --allow-test (test is used once, in Phase 7).")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", args.label):
        raise SystemExit("--label may contain only letters, digits, _ . -")
    sample = build_sample(args.predictions, args.split, args.label)
    out = args.output_dir / f"{sample['date']}_error_sample_{args.split}_{args.label}.json"
    if out.exists():
        raise SystemExit(f"Refusing to overwrite {out}")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(sample, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    out.with_suffix(".md").write_text(to_markdown(sample), encoding="utf-8")
    print(f"Saved {out} (+ .md); piles {sample['pile_sizes']}, items {len(sample['items'])}")
    return out


if __name__ == "__main__":
    main()
