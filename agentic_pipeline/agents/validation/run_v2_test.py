"""Test of Validation Agent version 2 on new pairs (docs/V2_SPEC.md, sections 4 and 5).

Steps, run from the repository root (fish):

    set py .venv-validation/bin/python -m agentic_pipeline.agents.validation.run_v2_test
    $py prepare --out data/noise/v2       # pairs, and results/<date>_validation_v2_questions.json (IDs only)
    $py local --out data/noise/v2         # version 1 and the local part of version 2
    $py full --out data/noise/v2 --attempts <folder of run_round_trip.py>   # also writes review.csv
    $py api --out data/noise/v2 --attempts <folder>    # the same with an API model, as a comparison
    $py report --out data/noise/v2 [--marked review_marked.csv]             # results/<date>_validation_v2.json

Pairs and errors come from ``run_noise.py``. ``data/noise/`` holds questions, SQL and values and is
git-ignored. The report and the terminal show counts only.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import random
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from functools import partial
from pathlib import Path
from typing import Any, Callable, Collection, Iterable, Mapping, Sequence

from agentic_pipeline.agents.data_generation.round_trip import conditions
from agentic_pipeline.agents.validation import noise, run_noise
from agentic_pipeline.agents.validation.run_round_trip import PREFIX, load_attempts

LOGGER = logging.getLogger("v2_test")
Record = dict[str, Any]
SEED = 43
BASE_PAIRS = 200
REVIEW_PER_GROUP = 25
LOCAL = {"normal_ranges": True, "empty_result": True}
FULL = {**LOCAL, "round_trip": True}
VERSIONS = {"v2_local": LOCAL, "v2_api": FULL, "v2_full": FULL}  # v2_api: comparison with an API model
# Spec section 5: percent of pairs stopped by full version 2. Fixed before the run.
TARGETS = {"structure": ("min", 100.0), "meaning": ("min", 85.0), "pairing": ("min", 90.0), "clean": ("max", 40.0)}
USED_PAIRS = Path("data/noise/v1_mimic/pairs.jsonl")
CHECK_RECORDS = "e1_*/**/check_records.json"  # round-trip test pairs of earlier generation runs


# --- prepare ------------------------------------------------------------------------------


def used_ids(pairs_file: Path, artifacts: Path) -> set[str]:
    """IDs of the pairs that helped to design version 2."""
    used = {pair["base_id"] for pair in run_noise.read_lines(pairs_file)}
    files = sorted(artifacts.glob(CHECK_RECORDS))
    if not files:
        raise FileNotFoundError(f"No check_records.json under {artifacts}.")
    for file in files:
        used |= {PREFIX + record["id"] for record in json.loads(file.read_text(encoding="utf-8"))}
    return used


def prepare(out: Path, records: Sequence[Record], used: Collection[str], db_root: Path, base: int = BASE_PAIRS,
            source: str = "ehrsql") -> dict[str, Any]:
    """Write the clean pairs and their wrong copies; return the plan, which holds IDs and counts only."""
    out.mkdir(parents=True, exist_ok=False)  # never overwrite an earlier run
    allowed = [record for record in records if record["id"] not in used]
    drawn, skipped = run_noise.draw_pairs(source, allowed, db_root, base, SEED)
    drawn_ids = {pair["base_id"] for pair in drawn}
    questions = run_noise.WrongQuestions(
        source, records, db_root, random_from=[record for record in records if record["id"] in drawn_ids])
    database = noise.Database(run_noise.database_path(db_root, drawn[0]["db_id"]))
    pairs: list[Record] = []
    for pair in drawn:
        pairs.append({**pair, "id": f"{pair['base_id']}#clean", "error": "clean", "question_id": pair["base_id"]})
        pairs += run_noise.add_errors(pair, database, questions, SEED, question_ids=True)
    run_noise.write_lines(out / "pairs.jsonl", pairs)
    counts = Counter(pair["error"] for pair in pairs)
    plan = {
        "spec": "agentic_pipeline/agents/validation/docs/V2_SPEC.md", "seed": SEED, "clean_pairs": base,
        "available": len(allowed), "left_out": len(records) - len(allowed), "skipped": skipped,
        "wrong_pairs": {error: counts[error] for error in noise.ERROR_TYPES},
        "pairs_sha256": run_noise.sha256(out / "pairs.jsonl"),
        "question_ids": list(dict.fromkeys(pair["question_id"] for pair in pairs)),
    }
    (out / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    return plan


# --- local and full -----------------------------------------------------------------------


def in_parts(agent: Callable[..., list[Record]], pairs: Sequence[Record], db_root: Path, run_dir: Path) -> list[Record]:
    """Run the agent on four parts at once; return the results in the order of ``pairs``."""
    parts = [pairs[start::run_noise.WORKERS] for start in range(run_noise.WORKERS)]
    parts = [part for part in parts if part]
    with ProcessPoolExecutor(run_noise.WORKERS) as pool:
        futures = [pool.submit(agent, part, db_root, run_dir / f"part{number}") for number, part in enumerate(parts)]
        verdicts = {pair["id"]: verdict for part, future in zip(parts, futures)
                    for pair, verdict in zip(part, future.result(), strict=True)}
    return [verdicts[pair["id"]] for pair in pairs]


def run_version(out: Path, name: str, db_root: Path, attempts: Mapping[str, Sequence[str]] | None = None) -> float:
    """Run one setting of version 2 on all pairs; return seconds per 1,000 clean pairs (one process)."""
    target = out / f"{name}.jsonl"
    if target.exists():
        raise FileExistsError(f"{target} exists; use a new folder.")
    pairs = run_noise.read_lines(out / "pairs.jsonl")
    replies = None
    if attempts is not None:
        missing = {pair["question_id"] for pair in pairs} - attempts.keys()
        if missing:
            raise ValueError(f"{len(missing)} questions have no attempts; finish the model run first.")
        replies = {pair["id"]: attempts[pair["question_id"]] for pair in pairs}
    agent = partial(run_noise.run_agent, version2=VERSIONS[name], attempts=replies)
    clean = [pair for pair in pairs if pair["error"] == "clean"]
    started = time.perf_counter()
    agent(clean, db_root, out / "agent" / f"{name}_clean")
    seconds = round(1000 * (time.perf_counter() - started) / len(clean), 2)
    verdicts = in_parts(agent, pairs, db_root, out / "agent" / name)
    run_noise.write_lines(target, [{"id": pair["id"], **verdict} for pair, verdict in zip(pairs, verdicts, strict=True)])
    cost_file = out / "cost_v2.json"
    cost = json.loads(cost_file.read_text(encoding="utf-8")) if cost_file.exists() else {}
    cost_file.write_text(json.dumps({**cost, f"{name}_s_per_1000": seconds}, indent=2) + "\n", encoding="utf-8")
    return seconds


def write_review(out: Path, per_group: int = REVIEW_PER_GROUP) -> dict[str, int]:
    """Write ``review.csv`` with stopped and accepted clean pairs, mixed and without labels."""
    status = {line["id"]: line["status"] for line in run_noise.read_lines(out / "v2_full.jsonl")}
    groups: dict[str, list[Record]] = {"stopped": [], "accepted": []}
    for pair in run_noise.read_lines(out / "pairs.jsonl"):
        if pair["error"] == "clean":
            groups["accepted" if status[pair["id"]] == "accepted" else "stopped"].append(pair)
    rng = random.Random(f"{SEED}:review")
    chosen = [pair for pairs in groups.values() for pair in rng.sample(pairs, min(per_group, len(pairs)))]
    rng.shuffle(chosen)
    with (out / "review.csv").open("x", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "question", "sql", "correct (y/n)"])
        writer.writerows([pair["id"], pair["question"], pair["sql"], ""] for pair in chosen)
    return {name: min(per_group, len(pairs)) for name, pairs in groups.items()}


# --- report -------------------------------------------------------------------------------


def target_results(numbers: Mapping[str, Any], version: str = "v2_full") -> dict[str, Any]:
    """Compare a version with the targets of spec section 5."""
    found = {**{group: values[version] for group, values in numbers["caught_by_group"].items()},
             "clean": numbers["false_alarms"][version]}
    results: dict[str, Any] = {}
    for name, (kind, limit) in TARGETS.items():
        percent = 100 * found[name]["stopped"] / found[name]["total"]
        results[name] = {"target": f"{'at least' if kind == 'min' else 'at most'} {limit:g}%",
                         "met": percent >= limit if kind == "min" else percent <= limit}
    return {**results, "all_met": all(value["met"] for value in results.values())}


def hand_check(marked: Path, status: Mapping[str, str]) -> dict[str, Any]:
    """Count the pairs that the user marked wrong, for stopped and for accepted clean pairs."""
    counts = {name: Counter() for name in ("stopped", "accepted")}
    with marked.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            mark = row["correct (y/n)"].strip().lower()
            if mark not in ("y", "n"):
                raise ValueError("Every row of the hand check needs y or n.")
            counts["accepted" if status[row["id"]] == "accepted" else "stopped"][mark] += 1
    return {name: {"correct": count["y"], "wrong": count["n"]} for name, count in counts.items()}


def by_conditions(clean: Iterable[Record], status: Mapping[str, str]) -> dict[str, Any]:
    """Share of clean pairs stopped, by number of conditions in the SQL."""
    groups: dict[str, list[bool]] = {}
    for pair in clean:
        found = conditions(pair["sql"])
        name = "unreadable" if found is None else str(len(found)) if len(found) < 4 else "4 or more"
        groups.setdefault(name, []).append(status[pair["id"]] != "accepted")
    return {name: run_noise.share(sum(values), len(values)) for name, values in sorted(groups.items())}


def report(out: Path, marked: Path | None = None) -> dict[str, Any]:
    """Build the report; without the Kaggle run it covers the local filters only."""
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    if run_noise.sha256(out / "pairs.jsonl") != plan["pairs_sha256"]:
        raise ValueError("pairs.jsonl changed after prepare.")
    rows = run_noise.read_lines(out / "filters.jsonl")
    filters = run_noise.add_stops(rows, None, {})
    versions: dict[str, Any] = {}
    for name in VERSIONS:
        if not (out / f"{name}.jsonl").exists():
            continue
        lines = {line["id"]: line for line in run_noise.read_lines(out / f"{name}.jsonl")}
        filters.append(name)
        for row in rows:
            row["stops"][name] = lines[row["id"]]["status"] != "accepted"
        tests = {}
        for group, errors in {**noise.GROUPS, "clean": ("clean",)}.items():
            chosen = [row["stops"] for row in rows if row["error"] in errors]
            only_new = sum(stops[name] and not stops["validation_agent"] for stops in chosen)
            only_old = sum(stops["validation_agent"] and not stops[name] for stops in chosen)
            tests[group] = {"v2_only": only_new, "v1_only": only_old,
                            "p_two_sided": run_noise.mcnemar_two_sided(only_new, only_old)}
        errors = ("clean", *noise.ERROR_TYPES)
        versions[name] = {
            "against_version_1": tests,
            "status": {error: dict(Counter(lines[row["id"]]["status"] for row in rows if row["error"] == error)) for error in errors},
            "codes": {error: dict(Counter(code for row in rows if row["error"] == error for code in lines[row["id"]]["codes"]))
                      for error in errors},
            "matching_attempts": {error: {str(key): value for key, value in Counter(
                lines[row["id"]]["matches"] for row in rows if row["error"] == error).items()} for error in errors},
            "pairs_for_a_person": sum(line["status"] == "needs_review" for line in lines.values()),
        }
    numbers = run_noise.set_report(rows, filters)
    result: dict[str, Any] = {
        "run_name": "validation_v2", "date": date.today().isoformat(),
        "plan": {key: value for key, value in plan.items() if key != "question_ids"}, "questions": len(plan["question_ids"]),
        "cost": {"version_1": json.loads((out / "cost.json").read_text(encoding="utf-8")),
                 **json.loads((out / "cost_v2.json").read_text(encoding="utf-8"))},
        "numbers": numbers, "versions": versions, "targets": None, "clean_stopped_by_conditions": None, "hand_check": None,
    }
    clean = [pair for pair in run_noise.read_lines(out / "pairs.jsonl") if pair["error"] == "clean"]
    for name in ("v2_api", "v2_full"):
        if name not in versions:
            continue
        status = {line["id"]: line["status"] for line in run_noise.read_lines(out / f"{name}.jsonl")}
        result["targets"] = {**(result["targets"] or {}), name: target_results(numbers, name)}
        result["clean_stopped_by_conditions"] = {**(result["clean_stopped_by_conditions"] or {}), name: by_conditions(clean, status)}
        if name == "v2_full" and marked:
            result["hand_check"] = hand_check(marked, status)
    return result


# --- Command line -------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("step", choices=("prepare", "local", "api", "full", "report"))
    parser.add_argument("--out", type=Path, required=True, help="Run folder, for example data/noise/v2")
    parser.add_argument("--ehrsql-root", type=Path, default=run_noise.EHRSQL_ROOT)
    parser.add_argument("--artifacts", type=Path, default=Path.home() / "AFT_artifacts", help="prepare: earlier generation runs")
    parser.add_argument("--attempts", type=Path, help="api and full: output folder of run_round_trip.py")
    parser.add_argument("--marked", type=Path, help="report: review.csv with your marks")
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    args = parser.parse_args(argv)
    if args.step in ("api", "full") and args.attempts is None:
        parser.error(f"{args.step} needs --attempts")
    today = date.today().isoformat()
    if args.step == "prepare":
        records = run_noise.load_sources(args.ehrsql_root, run_noise.SPIDER_TRAIN, run_noise.SLICE_FILE)["ehrsql"]
        plan = prepare(args.out, records, used_ids(USED_PAIRS, args.artifacts), args.ehrsql_root)
        with (args.results_dir / f"{today}_validation_v2_questions.json").open("x", encoding="utf-8") as file:
            file.write(json.dumps(plan, indent=2) + "\n")
        print(json.dumps({**plan, "question_ids": len(plan["question_ids"])}, indent=2))
    elif args.step == "local":
        cost = run_noise.run_filters(args.out, {"ehrsql": args.ehrsql_root})
        print(json.dumps({"version_1": cost, "v2_local_s_per_1000": run_version(args.out, "v2_local", args.ehrsql_root)}, indent=2))
    elif args.step == "api":
        print("v2_api, seconds per 1,000 pairs:", run_version(args.out, "v2_api", args.ehrsql_root, load_attempts(args.attempts)))
    elif args.step == "full":
        print("v2_full, seconds per 1,000 pairs:", run_version(args.out, "v2_full", args.ehrsql_root, load_attempts(args.attempts)))
        print("pairs to read:", write_review(args.out))
    else:
        result = report(args.out, args.marked)
        print("\n".join(run_noise.summary_lines({"sets": {"ehrsql": result["numbers"]}})))
        print("targets:", json.dumps(result["targets"]), "\nhand check:", json.dumps(result["hand_check"]))
        if result["targets"] is not None:
            with (args.results_dir / f"{today}_validation_v2{'' if 'v2_full' in result['targets'] else '_api'}.json").open("x", encoding="utf-8") as file:
                file.write(json.dumps(result, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
