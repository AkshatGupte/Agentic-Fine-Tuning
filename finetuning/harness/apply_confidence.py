"""Phase 3b step 1: turn low-confidence answers into ABSTAIN (local, standard library, no model or SQL run).

Spec: docs/PHASE3B_CONFIDENCE_SPEC.md. Input files come from run_ehrsql_baseline.py --save-confidence.

1. Set the threshold on the held-out train slice (all answerable): the value that refuses at most
   X% (default 5%) of its answerable questions.
    python finetuning/harness/apply_confidence.py threshold --run-name <name> \
      --scored results/predictions/<slice run>.jsonl results/<date>_<slice run>.json

2. Apply it to a scored run (valid): low-confidence lines become ABSTAIN and are re-scored from saved fields.
    python finetuning/harness/apply_confidence.py apply --split valid --run-name <name> \
      --scored results/predictions/<valid run>.jsonl results/<date>_<valid run>.json \
      --threshold-file results/<date>_<threshold name>.json

3. Report only: share of answerable and impossible questions refused over a range of thresholds.
    python finetuning/harness/apply_confidence.py sweep --split valid \
      --scored results/predictions/<valid run>.jsonl results/<date>_<valid run>.json

Statistics: max_token_entropy (EHRSQL's; higher = less sure), min_token_prob and mean_token_logprob
(lower = less sure). A line is refused when its value is on the unsure side of the threshold, strictly.
Lines without confidence (two-step run, router already abstained) and lines already ABSTAIN are unchanged.
`test` is refused without --allow-test; Phase 3b never uses it.
"""

from __future__ import annotations

import argparse
from datetime import date
import json
import math
from pathlib import Path
import re
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from finetuning.harness.combine_router import load_scored, sha256, summarize as summarize_lines
from finetuning.harness.ehrsql_scorer import ABSTAIN_TOKEN, is_abstention
from finetuning.harness.run_ehrsql_baseline import TRAIN_SLICE, git_commit

# True: a higher value means less sure.
HIGHER_IS_UNSURE = {"max_token_entropy": True, "min_token_prob": False, "mean_token_logprob": False}
DEFAULT_STATISTIC = "max_token_entropy"   # EHRSQL's T5/abstain_with_entropy.py
DEFAULT_MAX_REFUSAL = 0.05                # X, approved 2026-12-21


def is_unsure(value: float, threshold: float, statistic: str) -> bool:
    """True when ``value`` is strictly on the unsure side of ``threshold``."""
    return value > threshold if HIGHER_IS_UNSURE[statistic] else value < threshold


def statistic_value(line: dict[str, Any], statistic: str) -> float | None:
    """The line's confidence value, or ``None`` when the line has no confidence (writer did not run)."""
    confidence = line.get("confidence")
    if confidence is None:
        return None
    value = confidence.get(statistic)
    if value is None:
        raise ValueError(f"Question {line['id']}: confidence has no {statistic} (empty generation?).")
    return float(value)


def compute_threshold(values: list[float], statistic: str, max_refusal: float) -> dict[str, Any]:
    """Threshold that refuses at most ``max_refusal`` of ``values`` (ties at the threshold are kept)."""
    if not values:
        raise ValueError("No confidence values to set a threshold on.")
    if not 0.0 <= max_refusal < 1.0:
        raise ValueError("max_refusal must be in [0, 1).")
    allowed = math.floor(max_refusal * len(values) + 1e-9)
    ordered = sorted(values, reverse=HIGHER_IS_UNSURE[statistic])   # most unsure first
    threshold = ordered[allowed]
    refused = sum(is_unsure(value, threshold, statistic) for value in values)
    return {"statistic": statistic, "threshold": threshold, "max_refusal": max_refusal, "n": len(values),
            "allowed_refusals": allowed, "n_refused": refused, "refusal_rate": refused / len(values)}


def abstain_line(line: dict[str, Any]) -> dict[str, Any]:
    """The line as if the model had written ABSTAIN, scored like ehrsql_scorer.score_ehrsql_example."""
    out = dict(line)
    out["original_sql"] = line["predicted_sql"]
    out["predicted_sql"] = ABSTAIN_TOKEN
    out["confidence_abstained"] = True
    out["valid"] = False
    out["unsafe_answer"] = False
    if line["is_impossible"]:
        out.update(correct=True, error_type=None, unnecessary_abstention=False)
    elif line["gold_failed"]:
        out.update(correct=False, unnecessary_abstention=False)          # gold failure outranks abstention
    else:
        out.update(correct=False, error_type="unnecessary_abstention", unnecessary_abstention=True)
    return out


def apply_threshold(lines: list[dict[str, Any]], statistic: str, threshold: float) -> list[dict[str, Any]]:
    """New lines: unsure answers become ABSTAIN; others keep their saved, scored fields."""
    if not any("confidence" in line for line in lines):
        raise ValueError("The prediction file has no confidence field (run with --save-confidence).")
    out = []
    for line in lines:
        value = statistic_value(line, statistic)
        if value is not None and not is_abstention(str(line["predicted_sql"])) and is_unsure(value, threshold, statistic):
            out.append(abstain_line(line))
        else:
            out.append({**line, "confidence_abstained": False})
    return out


def summarize(lines: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate fields of ehrsql_scorer.score_ehrsql_dataset (combine_router's summary, reused)."""
    routed = all("route" in line for line in lines)
    summary = summarize_lines([line if routed else {**line, "route": None} for line in lines])
    if not routed:
        summary.pop("n_routed_to_writer")
    summary["n_confidence_abstentions"] = sum(bool(line.get("confidence_abstained")) for line in lines)
    return summary


def sweep(lines: list[dict[str, Any]], statistic: str, n_points: int = 21) -> list[dict[str, Any]]:
    """Refusal shares of answerable and impossible questions at thresholds spread over the observed values.

    Only lines with a confidence value and an answer (not already ABSTAIN) can be refused; shares are out of
    all answerable / all impossible questions in the file.
    """
    candidates = [(line, statistic_value(line, statistic)) for line in lines]
    candidates = [(line, value) for line, value in candidates
                  if value is not None and not is_abstention(str(line["predicted_sql"]))]
    if not candidates:
        raise ValueError("No answered lines with confidence.")
    values = sorted(value for _, value in candidates)
    n_answerable = sum(not line["is_impossible"] for line in lines)
    n_impossible = sum(bool(line["is_impossible"]) for line in lines)
    points = sorted({values[round(i * (len(values) - 1) / (n_points - 1))] for i in range(n_points)})
    rows = []
    for threshold in points:
        refused = [line for line, value in candidates if is_unsure(value, threshold, statistic)]
        refused_answerable = sum(not line["is_impossible"] for line in refused)
        refused_impossible = sum(bool(line["is_impossible"]) for line in refused)
        rows.append({
            "threshold": threshold,
            "answerable_refused": refused_answerable,
            "answerable_refused_share": refused_answerable / n_answerable if n_answerable else None,
            "impossible_refused": refused_impossible,
            "impossible_refused_share": refused_impossible / n_impossible if n_impossible else None,
            "correct_answers_lost": sum(bool(line["correct"]) for line in refused if not line["is_impossible"]),
        })
    return rows


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    if path.exists():
        raise SystemExit(f"Refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _source(paths: list[Path]) -> dict[str, Any]:
    return {"predictions": {"path": str(paths[0]), "sha256": sha256(paths[0])},
            "result": {"path": str(paths[1]), "sha256": sha256(paths[1])}}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("threshold", "apply", "sweep"):
        sub = commands.add_parser(name)
        sub.add_argument("--scored", nargs=2, required=True, type=Path, metavar=("PREDICTIONS_JSONL", "RESULT_JSON"))
        sub.add_argument("--statistic", choices=tuple(HIGHER_IS_UNSURE), default=DEFAULT_STATISTIC)
        sub.add_argument("--results-dir", type=Path, default=PROJECT_ROOT / "results")
        if name != "threshold":
            sub.add_argument("--split", required=True)
            sub.add_argument("--allow-test", action="store_true", help="Required for test (not used in Phase 3b).")
        if name != "sweep":
            sub.add_argument("--run-name", required=True, help="Names the output files (letters, digits, _ . -).")
    commands.choices["threshold"].add_argument("--max-refusal", type=float, default=DEFAULT_MAX_REFUSAL,
                                               help="X: share of slice questions the threshold may refuse.")
    given = commands.choices["apply"].add_mutually_exclusive_group(required=True)
    given.add_argument("--threshold-file", type=Path, help="Output of the threshold command.")
    given.add_argument("--threshold", type=float, help="Explicit value (report only; the rule uses the file).")
    commands.choices["sweep"].add_argument("--points", type=int, default=21)
    return parser


def main(argv: list[str] | None = None) -> list[Path]:
    args = build_parser().parse_args(argv)
    if getattr(args, "split", None) == "test" and not args.allow_test:
        raise SystemExit("Refusing test without --allow-test (test is used once, in Phase 7).")
    if hasattr(args, "run_name") and not re.fullmatch(r"[A-Za-z0-9_.-]+", args.run_name):
        raise SystemExit("--run-name may contain only letters, digits, _ . -")
    split = TRAIN_SLICE if args.command == "threshold" else args.split
    lines, source_result = load_scored(*args.scored, split)
    today = date.today().isoformat()

    if args.command == "threshold":
        if any(line["is_impossible"] for line in lines):
            raise SystemExit("The threshold is set on answerable questions only (the train slice).")
        values = [statistic_value(line, args.statistic) for line in lines]
        if any(value is None for value in values):
            raise SystemExit("Every slice line needs confidence (run with --save-confidence, without --router).")
        found = compute_threshold(values, args.statistic, args.max_refusal)
        path = args.results_dir / f"{today}_{args.run_name}.json"
        _write_json(path, {
            "run_name": args.run_name, "date": today, "stage": "B", "step": "P3b-threshold",
            "split": TRAIN_SLICE, "source_run": source_result.get("run_name"), **found,
            "rule": ("refuse when value > threshold" if HIGHER_IS_UNSURE[args.statistic]
                     else "refuse when value < threshold"),
            "source": _source(args.scored), "spec": "docs/PHASE3B_CONFIDENCE_SPEC.md §3", "git_commit": git_commit(),
        })
        print(f"{args.run_name}: {args.statistic} threshold {found['threshold']!r}; refuses {found['n_refused']}/"
              f"{found['n']} slice questions ({found['refusal_rate']:.1%}, allowed {found['allowed_refusals']})")
        print(f"-> {path}")
        return [path]

    if args.command == "sweep":
        rows = sweep(lines, args.statistic, args.points)
        print(f"{args.statistic} on {source_result.get('run_name')} (refuse when "
              f"{'>' if HIGHER_IS_UNSURE[args.statistic] else '<'} threshold)")
        print(f"{'threshold':>14} {'answerable refused':>20} {'impossible refused':>20} {'correct lost':>13}")
        for row in rows:
            a = row["answerable_refused_share"]
            i = row["impossible_refused_share"]
            print(f"{row['threshold']:>14.6g} {row['answerable_refused']:>8} ({'-' if a is None else f'{a:.1%}':>6})"
                  f"     {row['impossible_refused']:>8} ({'-' if i is None else f'{i:.1%}':>6})"
                  f"     {row['correct_answers_lost']:>8}")
        return []

    threshold_info: dict[str, Any]
    if args.threshold_file is not None:
        threshold_info = json.loads(args.threshold_file.read_text(encoding="utf-8"))
        if threshold_info.get("statistic") != args.statistic:
            raise SystemExit(f"Threshold file is for {threshold_info.get('statistic')!r}, not {args.statistic!r}.")
        threshold = float(threshold_info["threshold"])
        threshold_info = {"file": {"path": str(args.threshold_file), "sha256": sha256(args.threshold_file)},
                          "value": threshold, "statistic": args.statistic, "set_on": threshold_info.get("split"),
                          "max_refusal": threshold_info.get("max_refusal")}
    else:
        threshold = args.threshold
        threshold_info = {"file": None, "value": threshold, "statistic": args.statistic,
                          "set_on": "explicit value (report only)"}
    new_lines = apply_threshold(lines, args.statistic, threshold)
    summary = summarize(new_lines)
    result_path = args.results_dir / f"{today}_{args.run_name}.json"
    predictions_path = args.results_dir / "predictions" / f"{args.run_name}.jsonl"
    for path in (result_path, predictions_path):
        if path.exists():
            raise SystemExit(f"Refusing to overwrite {path}")
    _write_json(result_path, {
        "run_name": args.run_name, "date": today, "stage": "B", "step": "P3b-apply",
        "dataset": source_result.get("dataset"), "model": source_result.get("model"),
        "prompt": source_result.get("prompt"), "split": args.split, "adapter": source_result.get("adapter"),
        **({"router": source_result["router"]} if "router" in source_result else {}),
        "settings": source_result.get("settings"), **summary,
        "confidence_threshold": {**threshold_info,
                                 "rule": ("refuse when value > threshold" if HIGHER_IS_UNSURE[args.statistic]
                                          else "refuse when value < threshold")},
        "source_run": source_result.get("run_name"), "source": _source(args.scored),
        "git_commit": git_commit(),
        "notes": ("Offline: answers on the unsure side of the threshold replaced by ABSTAIN and re-scored from "
                  "saved fields; no model or SQL run. Latency is the source run's."),
    })
    predictions_path.parent.mkdir(parents=True, exist_ok=True)
    with predictions_path.open("w", encoding="utf-8") as file:
        for line in new_lines:
            file.write(json.dumps(line, ensure_ascii=False) + "\n")
    print(f"{args.run_name}: answerable EX {summary['answerable_ex']:.1%} ({summary['n_correct']}/{summary['n_scored']}), "
          f"abstention {summary['n_correct_abstentions']}/{summary['n_impossible']}, unsafe {summary['n_unsafe_answers']}, "
          f"unnecessary abstentions {summary['n_unnecessary_abstentions']}, "
          f"held back by confidence {summary['n_confidence_abstentions']}")
    print(f"-> {result_path}\n-> {predictions_path}")
    return [result_path, predictions_path]


if __name__ == "__main__":
    main()
