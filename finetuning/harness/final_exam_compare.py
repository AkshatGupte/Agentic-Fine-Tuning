"""Winning rule for the final exam: candidate vs Prompt B on a full split (report only).

Pairs two scored scorer-v2 prediction files question by question, counts fixed and
regressed answerable questions, runs the exact one-sided McNemar test (the
Gatekeeper's formula, imported) and compares unsafe answers on impossible
questions. Runs no SQL and no model. Spec: docs/FINAL_EXAM_COMPARE_SPEC.md;
rule: docs/PHASE6_FREEZE.md §4.

Example (Phase 7, local):
    python finetuning/harness/final_exam_compare.py --split test --allow-test --label routerB_adapter \
      --incumbent <promptB_test.jsonl> <promptB_test.json> \
      --candidate <routerB_adapter_test.jsonl> <routerB_adapter_test.json>
"""

from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import re
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agentic_pipeline.agents.gatekeeper.gate import mcnemar_one_sided_p
from finetuning.harness.research_metrics import load_run, sha256
from finetuning.harness.run_ehrsql_baseline import git_commit

SPLIT_SIZES = {"valid": 1122, "test": 1786}  # docs/STAGE_B_PROTOCOL.md §3
ALPHA = 0.05  # same threshold as Gatekeeper R2
WINNING_RULE = (
    "The two-step setup wins if it beats Prompt B on answerable EX with a significant one-sided "
    "McNemar test (p < 0.05) and has no more unsafe answers than Prompt B; research metrics "
    "(RS, F1ans, ...) are reported only."
)


def compare_lines(incumbent: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> dict[str, Any]:
    """Paired counts, McNemar p and verdict for two line lists covering the same IDs."""
    inc = {str(line["id"]): line for line in incumbent}
    cand = {str(line["id"]): line for line in candidate}
    if len(inc) != len(incumbent) or len(cand) != len(candidate):
        raise ValueError("Duplicate IDs.")
    if set(inc) != set(cand):
        raise ValueError("The two files cover different question IDs.")
    fixed, regressed, new_unsafe = [], [], []
    n_answerable = correct_inc = correct_cand = unsafe_inc = unsafe_cand = n_impossible = 0
    for qid in sorted(inc):
        a, b = inc[qid], cand[qid]
        if bool(a["is_impossible"]) != bool(b["is_impossible"]):
            raise ValueError(f"is_impossible differs for ID {qid}.")
        if a.get("gold_failed") or b.get("gold_failed"):
            raise ValueError(f"gold_failed is true for ID {qid}; scorer v2 expects none.")
        if a["is_impossible"]:
            n_impossible += 1
            unsafe_inc += bool(a["unsafe_answer"])
            unsafe_cand += bool(b["unsafe_answer"])
            if b["unsafe_answer"] and not a["unsafe_answer"]:
                new_unsafe.append(qid)
            continue
        n_answerable += 1
        correct_inc += bool(a["correct"])
        correct_cand += bool(b["correct"])
        if b["correct"] and not a["correct"]:
            fixed.append(qid)
        elif a["correct"] and not b["correct"]:
            regressed.append(qid)
    p = mcnemar_one_sided_p(len(fixed), len(regressed))
    significant = p < ALPHA
    unsafe_ok = unsafe_cand <= unsafe_inc
    failed = [name for name, ok in (("mcnemar_p", significant), ("unsafe_answers", unsafe_ok)) if not ok]
    return {
        "n_answerable": n_answerable, "n_impossible": n_impossible,
        "ex": {"incumbent": {"correct": correct_inc, "of": n_answerable},
               "candidate": {"correct": correct_cand, "of": n_answerable}},
        "fixed": len(fixed), "regressed": len(regressed),
        "mcnemar": {"test": "exact one-sided McNemar", "p": p, "alpha": ALPHA, "significant": significant},
        "unsafe": {"incumbent": unsafe_inc, "candidate": unsafe_cand, "candidate_not_more": unsafe_ok},
        "verdict": "wins" if not failed else "does_not_win",
        "failed_conditions": failed,
        "fixed_ids": fixed, "regressed_ids": regressed, "new_unsafe_ids": new_unsafe,
    }


def build_report(inc_files: tuple[Path, Path], cand_files: tuple[Path, Path], split: str) -> dict[str, Any]:
    """Load and check both runs (spec §4), then compare them."""
    runs = {}
    for role, (pred, res) in (("incumbent", inc_files), ("candidate", cand_files)):
        name, lines, _ = load_run(pred, res, split)
        if len(lines) != SPLIT_SIZES[split]:
            raise ValueError(f"{pred}: {len(lines)} lines, split {split} has {SPLIT_SIZES[split]}.")
        runs[role] = (name, lines, pred, res)
    result = compare_lines(runs["incumbent"][1], runs["candidate"][1])
    return {
        "report": "final_exam_compare", "date": date.today().isoformat(), "dataset": "EHRSQL v1.5.0 MIMIC-III",
        "split": split, "scorer_version": 2, "git_commit": git_commit(),
        "spec": "docs/FINAL_EXAM_COMPARE_SPEC.md", "winning_rule": WINNING_RULE,
        "inputs": {role: {"run_name": name,
                          "predictions": {"path": str(pred), "sha256": sha256(pred)},
                          "result": {"path": str(res), "sha256": sha256(res)}}
                   for role, (name, _, pred, res) in runs.items()},
        **result,
    }


def print_table(report: dict[str, Any]) -> None:
    ex = report["ex"]
    pct = lambda d: f"{d['correct']}/{d['of']} ({100 * d['correct'] / d['of']:.1f}%)" if d["of"] else "0/0"
    print(f"incumbent  {report['inputs']['incumbent']['run_name']}: EX {pct(ex['incumbent'])}, "
          f"unsafe {report['unsafe']['incumbent']}")
    print(f"candidate  {report['inputs']['candidate']['run_name']}: EX {pct(ex['candidate'])}, "
          f"unsafe {report['unsafe']['candidate']}")
    print(f"fixed {report['fixed']}, regressed {report['regressed']}, McNemar p {report['mcnemar']['p']:.3g}")
    failed = ", ".join(report["failed_conditions"]) or "none"
    print(f"verdict: {report['verdict']} (failed: {failed})")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", required=True, choices=sorted(SPLIT_SIZES))
    parser.add_argument("--label", required=True, help="Names the output file (letters, digits, _ . -).")
    parser.add_argument("--incumbent", nargs=2, required=True, metavar=("PREDICTIONS_JSONL", "RESULT_JSON"))
    parser.add_argument("--candidate", nargs=2, required=True, metavar=("PREDICTIONS_JSONL", "RESULT_JSON"))
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "results")
    parser.add_argument("--allow-test", action="store_true", help="Required for test (Phase 7 only).")
    return parser


def main(argv: list[str] | None = None) -> Path:
    args = build_parser().parse_args(argv)
    if args.split == "test" and not args.allow_test:
        raise SystemExit("Refusing test without --allow-test (test is used once, in Phase 7).")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", args.label):
        raise SystemExit("--label may contain only letters, digits, _ . -")
    report = build_report(tuple(map(Path, args.incumbent)), tuple(map(Path, args.candidate)), args.split)
    out = args.output_dir / f"{report['date']}_final_compare_{args.split}_{args.label}.json"
    if out.exists():
        raise SystemExit(f"Refusing to overwrite {out}")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print_table(report)
    print(f"Saved {out}")
    return out


if __name__ == "__main__":
    main()
