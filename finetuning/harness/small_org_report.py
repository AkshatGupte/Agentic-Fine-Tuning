"""Numbers of the small-organization test (docs/SMALL_ORG_SPEC.md, sections 4 and 5). Counts only.

    .venv-validation/bin/python -m finetuning.harness.small_org_report \
        --plan <folder>/plan.json --answers <folder> --data-root data/raw/ehrsql/dataset/ehrsql
"""

from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from agentic_pipeline.agents.validation.leakage import sql_keys
from common.datasets.ehrsql import load_ehrsql_split

RESAMPLES = 10_000
SEED = 42
DIFFERENCES = (("B", "A"), ("C", "A"), ("B", "C"))


def compare(first: np.ndarray, second: np.ndarray, counted: np.ndarray, rng: np.random.Generator,
            resamples: int = RESAMPLES) -> dict[str, Any]:
    """Compare two sets; every array is draws x questions. The result is in percentage points.

    Each draw gives one difference over its counted questions; the result is their average. A resample
    draws questions, and a question brings its answers from all draws.
    """
    gap = (first.astype(float) - second) * counted
    per_draw = gap.sum(axis=1) / counted.sum(axis=1)
    questions = gap.shape[1]
    weights = rng.multinomial(questions, np.full(questions, 1 / questions), size=resamples).astype(float)
    means = ((weights @ gap.T) / (weights @ counted.T.astype(float))).mean(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return {"per_draw": [round(100 * float(value), 2) for value in per_draw],
            "average": round(100 * float(per_draw.mean()), 2), "interval_95": [round(100 * float(low), 2), round(100 * float(high), 2)]}


def conclusion(result: Mapping[str, Any]) -> str:
    """Apply the rules of spec section 5 to B minus A."""
    low, high = result["interval_95"]
    if all(value > 0 for value in result["per_draw"]) and low > 0:
        return "generated pairs help"
    if all(value < 0 for value in result["per_draw"]) and high < 0:
        return "generated pairs hurt"
    return "no clear effect"


def build_report(plan: Mapping[str, Any], answers: Mapping[str, Mapping[str, Mapping[str, Any]]],
                 valid_sql: Mapping[str, str], real_sql: Mapping[str, str], resamples: int = RESAMPLES) -> dict[str, Any]:
    """``answers`` maps model name -> question ID -> saved line. Only draws with A, B and C are used."""
    ids = sorted(valid_sql)
    draws = [draw for draw in sorted({name.split("_")[0] for name in plan["models"]})
             if all(f"{draw}_{letter}" in answers for letter in "ABC")]
    if not draws:
        raise ValueError("No draw has answers for A, B and C.")
    for draw in draws:
        for letter in "ABC":
            if set(answers[f"{draw}_{letter}"]) != set(ids):
                raise ValueError(f"{draw}_{letter} does not cover the {len(ids)} valid questions.")
    correct = {letter: np.array([[answers[f"{draw}_{letter}"][item]["correct"] for item in ids] for draw in draws]) for letter in "ABC"}
    runs = {letter: np.array([[answers[f"{draw}_{letter}"][item]["valid"] for item in ids] for draw in draws]) for letter in "ABC"}
    pattern = {item: sql_keys(valid_sql[item])[1] for item in ids}
    unseen = []
    for draw in draws:
        seen = {sql_keys(real_sql[item])[1] for item in plan["models"][f"{draw}_C"]["ids"]}  # C holds A's pairs too
        unseen.append([pattern[item] not in seen for item in ids])
    groups = {"all": np.ones_like(correct["A"]), "unseen_pattern": np.array(unseen)}
    report: dict[str, Any] = {"draws": draws, "questions": len(ids), "groups": {}}
    for group, counted in groups.items():
        rng = np.random.default_rng(SEED)
        report["groups"][group] = {
            "questions_per_draw": counted.sum(axis=1).tolist(),
            "correct_per_draw": {letter: (correct[letter] & counted).sum(axis=1).tolist() for letter in "ABC"},
            "runs_per_draw": {letter: (runs[letter] & counted).sum(axis=1).tolist() for letter in "ABC"},
            "differences": {f"{a} minus {b}": compare(correct[a], correct[b], counted, rng, resamples) for a, b in DIFFERENCES},
        }
    main_result = report["groups"]["all"]["differences"]["B minus A"]
    report["conclusion"] = conclusion(main_result) if len(draws) == 3 else f"open: {len(draws)} of 3 draws"
    return report


def load_answers(folder: Path, names: Sequence[str]) -> dict[str, dict[str, Any]]:
    output = {}
    for name in names:
        path = folder / f"{name}.jsonl"
        if path.is_file():
            with path.open(encoding="utf-8") as file:
                output[name] = {line["id"]: line for line in map(json.loads, file)}
    return output


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--answers", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, help="Result file (never overwritten)")
    args = parser.parse_args(argv)
    plan = json.loads(args.plan.read_text(encoding="utf-8"))

    def queries(split: str) -> dict[str, str]:
        return {str(item["id"]): item["query"] for item in load_ehrsql_split(args.data_root, split) if not item["is_impossible"]}

    report = {"run_name": "small_org_test", "date": date.today().isoformat(), "spec": "docs/SMALL_ORG_SPEC.md",
              "model_files": {name: value["sha256"] for name, value in plan["models"].items()},
              **build_report(plan, load_answers(args.answers, list(plan["models"])), queries("valid"), queries("train"))}
    text = json.dumps(report, indent=1)
    print(text)
    if args.output:
        with args.output.open("x", encoding="utf-8") as file:
            file.write(text + "\n")


if __name__ == "__main__":
    main()
