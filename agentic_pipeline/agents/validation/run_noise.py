"""Noise experiment (survey E2): make wrong pairs, run the filters, count what they catch.

Spec: docs/NOISE_EXPERIMENT_SPEC.md. Three steps, run from the repository root (fish):

    set py .venv-validation/bin/python -m agentic_pipeline.agents.validation.run_noise
    $py prepare --out data/noise/v1        # pairs.jsonl, plan.json, review.csv
    $py filter --out data/noise/v1         # filters.jsonl, cost.json (needs the analyzer)
    $py report --out data/noise/v1         # results/<date>_noise_experiment.json

``prepare`` gives the same file on every computer, so Kaggle can make its own copy for
``score_confidence.py``; compare ``pairs_sha256`` in ``plan.json``. ``data/noise/`` holds questions, SQL
and values and is git-ignored. The report holds counts only.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import random
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from math import comb, sqrt
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from sqlglot.errors import SqlglotError

from agentic_pipeline.agents.validation import adapters, noise
from agentic_pipeline.agents.validation.leakage import sql_keys
from common.sql.executor import Result, run_sql
from finetuning.harness.ehrsql_retrieval import BM25Index
from finetuning.harness.ehrsql_rewrite import rewrite_ehrsql_sql

LOGGER = logging.getLogger("noise")
Record = dict[str, Any]

SEED = 42
BASE_PAIRS = 500
CALIBRATION_PAIRS = 200
REVIEW_PAIRS = 25
WORKERS = 4              # processes for the wrong pairs; timing uses the clean pairs, one process
SIMILAR_FROM = 50        # most similar questions searched for one with another answer
TIMEOUT_S = 10.0         # project protocol
CLEAN_DROP = 0.05        # confidence cut-off: share of clean calibration pairs that is dropped
NOISE_SHARES = (0.1, 0.2, 0.4)
EHRSQL_ROOT = Path("data/raw/ehrsql/dataset/ehrsql")
SPIDER_TRAIN = Path("data/splits/train_sft.json")
SPIDER_DBS = Path("data/raw/spider/database")
SLICE_FILE = Path("results/2026-12-09_stageb3_ehrsql_train_slice.json")
SETS = ("ehrsql", "spider")


# --- Files ------------------------------------------------------------------------------


def write_lines(path: Path, items: Iterable[Mapping[str, Any]]) -> None:
    path.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in items), encoding="utf-8")


def read_lines(path: Path) -> list[Record]:
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_sources(ehrsql_root: Path, spider_train: Path, slice_file: Path) -> dict[str, list[Record]]:
    """Load the training pairs of both sets. The 500-record slice holds accepted pairs only: left out."""
    held_out = {f"ehrsql_train_{value}" for value in json.loads(slice_file.read_text(encoding="utf-8"))["slice_ids"]}
    return {
        "ehrsql": [record for record in adapters.load_ehrsql(ehrsql_root, "train")
                   if record["id"] not in held_out and not record["is_impossible"]],
        "spider": adapters.load_spider(spider_train),
    }


def database_path(db_root: Path, db_id: str) -> Path:
    """Nested layout ``<root>/<db_id>/<db_id>.sqlite`` first, then flat, as ``run_validation`` does."""
    for path in (db_root / db_id / f"{db_id}.sqlite", db_root / f"{db_id}.sqlite"):
        if path.is_file():
            return path
    raise FileNotFoundError(f"No database {db_id!r} in {db_root}.")


# --- prepare ----------------------------------------------------------------------------


def execute(source: str, sql: str, db_path: Path) -> Result:
    """Run SQL as the project scores it: EHRSQL's official rewrite first, 10 s limit."""
    try:
        return run_sql(db_path, rewrite_ehrsql_sql(sql) if source == "ehrsql" else sql, TIMEOUT_S)
    except ValueError:
        return Result(False, None, "invalid_text", "SQLite cannot accept this text.")


def same_outcome(left: Result, right: Result) -> bool:
    """Same rows in the same order, or the same kind of error."""
    return (left.ok, left.rows, left.error_type) == (right.ok, right.rows, right.error_type)


def draw_pairs(source: str, records: Sequence[Record], db_root: Path, count: int,
               seed: int = SEED) -> tuple[list[Record], int]:
    """Draw ``count`` random pairs, with SQL rewritten by sqlglot; also return how many were skipped.

    A pair is skipped only if sqlglot cannot rewrite its SQL with the same outcome. Nothing else is
    checked, so a pair that the Validation Agent would stop can be drawn.
    """
    drawn: list[Record] = []
    skipped = 0
    for record in random.Random(f"{seed}:{source}:draw").sample(list(records), len(records)):
        if len(drawn) == count:
            break
        path = database_path(db_root, record["db_id"])
        try:
            sql = noise.render(noise.parse(record["sql"]))
        except SqlglotError:
            skipped += 1
            continue
        if not same_outcome(execute(source, record["sql"], path), execute(source, sql, path)):
            skipped += 1
            continue
        drawn.append({"base_id": record["id"], "set": source, "db_id": record["db_id"],
                      "question": record["question"], "sql": sql, "original_sql": record["sql"]})
    if len(drawn) < count:
        raise ValueError(f"{source}: needed {count} pairs and found {len(drawn)}.")
    return drawn, skipped


class WrongQuestions:
    """Choose another record's question, whose own SQL gives another answer on the same database.

    Random questions come from ``random_from`` if given, else from all records.
    """

    def __init__(self, source: str, records: Sequence[Record], db_root: Path,
                 random_from: Sequence[Record] | None = None) -> None:
        self.source, self.db_root = source, db_root
        self.by_db: dict[str, list[Record]] = defaultdict(list)
        for record in records:
            self.by_db[record["db_id"]].append({"id": record["id"], "question": record["question"], "sql": record["sql"]})
        self.random_from = random_from
        self.indexes: dict[str, BM25Index] = {}
        self.answers: dict[str, Result] = {}

    def _first_wrong(self, pair: Record, options: Iterable[Record]) -> Record | None:
        path = database_path(self.db_root, pair["db_id"])
        answer = execute(self.source, pair["sql"], path)
        key = sql_keys(pair["sql"])[0]
        for other in options:
            if other["id"] == pair["base_id"] or other["question"].strip().lower() == pair["question"].strip().lower():
                continue
            if sql_keys(other["sql"])[0] == key:
                continue
            if other["id"] not in self.answers:
                self.answers[other["id"]] = execute(self.source, other["sql"], path)
            if not same_outcome(self.answers[other["id"]], answer):
                return other
        return None

    def random(self, pair: Record, rng: random.Random) -> Record | None:
        options = self.by_db[pair["db_id"]] if self.random_from is None else list(self.random_from)
        return self._first_wrong(pair, rng.sample(options, min(SIMILAR_FROM, len(options))))

    def similar(self, pair: Record) -> Record | None:
        db_id = pair["db_id"]
        if db_id not in self.indexes:
            self.indexes[db_id] = BM25Index(self.by_db[db_id])
        return self._first_wrong(pair, self.indexes[db_id].top_k(pair["question"], SIMILAR_FROM))


def add_errors(pair: Record, database: noise.Database, questions: WrongQuestions, seed: int = SEED,
               question_ids: bool = False) -> list[Record]:
    """Return one copy of the pair for each error type that fits.

    ``question_ids`` adds the ID of the record that the question comes from.
    """
    copies = []
    tree = noise.parse(pair["sql"])
    for error in noise.ERROR_TYPES:
        rng = random.Random(f"{seed}:{pair['base_id']}:{error}")
        asked, sql = {"id": pair["base_id"], "question": pair["question"]}, pair["sql"]
        if error == "random_question":
            asked = questions.random(pair, rng)
        elif error == "similar_question":
            asked = questions.similar(pair)
        else:
            sql = noise.damage_sql(error, tree, database, rng)
        if asked is None or sql is None:
            continue
        if error in noise.GROUPS["structure"] and execute(pair["set"], sql, database.path).ok:
            continue  # SQLite still accepts it, for example a quoted name that turned into text
        copies.append({**{key: value for key, value in pair.items() if key != "original_sql"}, "id": f"{pair['base_id']}#{error}", "error": error, "question": asked["question"], "sql": sql})
        if question_ids:
            copies[-1]["question_id"] = asked["id"]
    return copies


def prepare(out: Path, sources: Mapping[str, Sequence[Record]], db_roots: Mapping[str, Path],
            base: int = BASE_PAIRS, calibration: int = CALIBRATION_PAIRS, review: int = REVIEW_PAIRS) -> dict[str, Any]:
    """Write clean, calibration and wrong pairs, the plan, and the file for the hand check."""
    out.mkdir(parents=True, exist_ok=False)  # never overwrite an earlier run
    pairs: list[Record] = []
    plan: dict[str, Any] = {"seed": SEED, "base": base, "calibration": calibration, "sets": {}}
    to_read: list[Record] = []
    for source in sources:
        drawn, skipped = draw_pairs(source, sources[source], db_roots[source], base + calibration)
        clean = [{**pair, "id": f"{pair['base_id']}#clean", "error": "clean"} for pair in drawn[:base]]
        pairs += clean
        pairs += [{**pair, "id": f"{pair['base_id']}#calibration", "error": "calibration"} for pair in drawn[base:]]
        questions = WrongQuestions(source, sources[source], db_roots[source])
        databases: dict[str, noise.Database] = {}
        counts: Counter[str] = Counter()
        for pair in drawn[:base]:
            db_id = pair["db_id"]
            if db_id not in databases:
                databases[db_id] = noise.Database(database_path(db_roots[source], db_id))
            copies = add_errors(pair, databases[db_id], questions)
            counts.update(copy["error"] for copy in copies)
            pairs += copies
        to_read += random.Random(f"{SEED}:{source}:review").sample(clean, min(review, len(clean)))
        plan["sets"][source] = {"available": len(sources[source]), "skipped": skipped,
                                "wrong_pairs": {error: counts[error] for error in noise.ERROR_TYPES}}
        LOGGER.info("%s: %d clean, %d wrong pairs", source, base, sum(counts.values()))
    write_lines(out / "pairs.jsonl", pairs)
    plan["pairs_sha256"] = sha256(out / "pairs.jsonl")
    (out / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    with (out / "review.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "database", "question", "sql", "correct (y/n)"])
        writer.writerows([pair["id"], pair["db_id"], pair["question"], pair["sql"], ""] for pair in to_read)
    return plan


# --- filter -----------------------------------------------------------------------------


def to_record(pair: Record) -> Record:
    """Convert a pair to a Validation Agent input record (DATA_CONTRACT section 1)."""
    return {"id": pair["id"], "question": pair["question"], "sql": pair["sql"], "db_id": pair["db_id"],
            "is_impossible": False, "role": "train", "source": pair["set"], "split": "noise", "original": {}}


def run_agent(pairs: Sequence[Record], db_root: Path, run_dir: Path, version2: Mapping[str, bool] | None = None,
              attempts: Mapping[str, Sequence[str]] | None = None) -> list[Record]:
    """Run the Validation Agent with its normal settings; return status and codes per pair.

    ``version2`` and ``attempts`` (replies per pair ID) add the version 2 checks (docs/V2_SPEC.md).
    """
    from agentic_pipeline.agents.validation import run_validation  # needs the analyzer

    runner, config = run_validation.load_config(run_validation.DEFAULT_CONFIG)
    run_dir.mkdir(parents=True, exist_ok=True)
    outputs, _ = run_validation.validate_records(
        [to_record(pair) for pair in pairs], db_root, config, run_dir, runner.get("antipattern_warning_patterns") or (),
        version2, attempts)
    return [{"status": output["status"], "codes": sorted({error["code"] for error in output["errors"]}),
             **({"matches": output["checks"].get("round_trip", {}).get("matches")} if version2 else {})}
            for output in outputs]


def _filter_part(source: str, pairs: Sequence[Record], db_root: Path, agent: Any, run_dir: Path) -> list[Record]:
    """Run the agent and the SQL of some wrong pairs of one set; return one result row per pair."""
    rows = []
    for pair, verdict in zip(pairs, agent(pairs, db_root, run_dir), strict=True):
        path = database_path(db_root, pair["db_id"])
        result = execute(source, pair["sql"], path)
        same = None
        if pair["error"] in noise.SQL_ERRORS:
            same = same_outcome(result, execute(source, pair["clean_sql"], path))
        rows.append(_row(pair, result, same, verdict))
    return rows


def _row(pair: Record, result: Result, same: bool | None, verdict: Record) -> Record:
    return {"id": pair["id"], "base_id": pair["base_id"], "set": pair["set"], "error": pair["error"],
            "runs": result.ok, "non_empty": bool(result.ok and result.rows),
            "timeout": result.error_type == "timeout", "same_answer": same, **verdict}


def run_filters(out: Path, db_roots: Mapping[str, Path], agent: Any = run_agent) -> dict[str, Any]:
    """Run every local filter on every pair; time them on the clean pairs, before anything runs in parallel."""
    pairs = [pair for pair in read_lines(out / "pairs.jsonl") if pair["error"] != "calibration"]
    if (out / "filters.jsonl").exists():
        raise FileExistsError(f"{out / 'filters.jsonl'} exists; use a new folder.")
    rows: list[Record] = []
    cost: dict[str, Any] = {}
    parts = []
    for source, db_root in db_roots.items():
        clean = [pair for pair in pairs if pair["set"] == source and pair["error"] == "clean"]
        started = time.perf_counter()
        answers = [execute(source, pair["sql"], database_path(db_root, pair["db_id"])) for pair in clean]
        execution_s = time.perf_counter() - started
        started = time.perf_counter()
        verdicts = agent(clean, db_root, out / "agent" / f"{source}_clean")
        agent_s = time.perf_counter() - started
        # Does sqlglot's formatting alone change the agent's view of a clean pair?
        as_written = agent([{**pair, "sql": pair["original_sql"]} for pair in clean], db_root, out / "agent" / f"{source}_original")
        cost[source] = {
            "clean_pairs": len(clean), "execution_s_per_1000": round(1000 * execution_s / len(clean), 2),
            "agent_s_per_1000": round(1000 * agent_s / len(clean), 2),
            "agent_stops_clean": {
                "reformatted": sum(verdict["status"] != "accepted" for verdict in verdicts),
                "as_written": sum(verdict["status"] != "accepted" for verdict in as_written),
                "different_status": sum(a["status"] != b["status"] for a, b in zip(verdicts, as_written, strict=True))}}
        rows += [_row(pair, answer, None, verdict) for pair, answer, verdict in zip(clean, answers, verdicts, strict=True)]
        clean_sql = {pair["base_id"]: pair["sql"] for pair in clean}
        wrong = [{**pair, "clean_sql": clean_sql[pair["base_id"]]} for pair in pairs
                 if pair["set"] == source and pair["error"] != "clean"]
        parts += [(source, wrong[start::WORKERS], db_root, agent, out / "agent" / f"{source}_wrong{start}")
                  for start in range(WORKERS) if wrong[start::WORKERS]]
        LOGGER.info("%s: clean pairs filtered and timed", source)
    with ProcessPoolExecutor(WORKERS) as pool:
        for part in pool.map(_filter_part, *zip(*parts)):
            rows += part
    LOGGER.info("%d pairs filtered", len(rows))
    write_lines(out / "filters.jsonl", rows)
    (out / "cost.json").write_text(json.dumps(cost, indent=2) + "\n", encoding="utf-8")
    return cost


# --- report -----------------------------------------------------------------------------


def wilson(hits: int, total: int, z: float = 1.959964) -> list[float] | None:
    """95% Wilson interval of a share, in percent."""
    if total == 0:
        return None
    share, spread = hits / total, z * z / total
    middle = (share + spread / 2) / (1 + spread)
    half = z * sqrt(share * (1 - share) / total + spread / (4 * total)) / (1 + spread)
    return [round(100 * max(0.0, middle - half), 1), round(100 * min(1.0, middle + half), 1)]


def share(hits: int, total: int) -> dict[str, Any]:
    return {"stopped": hits, "total": total, "percent": round(100 * hits / total, 1) if total else None,
            "interval_95": wilson(hits, total)}


def mcnemar_two_sided(only_first: int, only_second: int) -> float:
    """Exact McNemar test on the pairs that only one of two filters stops."""
    total = only_first + only_second
    if total == 0:
        return 1.0
    return min(1.0, 2 * sum(comb(total, k) for k in range(max(only_first, only_second), total + 1)) / 2 ** total)


def confidence_cutoff(scores: Sequence[float], drop: float = CLEAN_DROP) -> float:
    """Return the lowest score that is kept, so that ``drop`` of these clean pairs fall below it."""
    return sorted(scores)[int(len(scores) * drop)]


def add_stops(rows: Sequence[Record], scores: Mapping[str, float] | None, cutoffs: Mapping[str, float]) -> list[str]:
    """Add ``stops`` (filter name -> was the pair stopped) to every row; return the filter names."""
    for row in rows:
        row["stops"] = {"none": False, "execution": not row["runs"], "execution_non_empty": not row["non_empty"],
                        "validation_agent": row["status"] != "accepted"}
        if scores is not None:
            row["stops"]["confidence"] = scores[row["id"]] < cutoffs[row["set"]]
    return list(rows[0]["stops"])


def set_report(rows: Sequence[Record], filters: Sequence[str]) -> dict[str, Any]:
    """Return the numbers of spec section 5 for one set."""
    by_error = {error: [row for row in rows if row["error"] == error] for error in ("clean", *noise.ERROR_TYPES)}

    def stopped(name: str, chosen: Sequence[Record]) -> dict[str, Any]:
        return share(sum(row["stops"][name] for row in chosen), len(chosen))

    groups = {group: [row for error in errors for row in by_error[error]] for group, errors in noise.GROUPS.items()}
    present = [error for error in noise.ERROR_TYPES if by_error[error]]
    left: dict[str, Any] = {}
    for name in filters:
        kept_wrong = sum(1 - sum(row["stops"][name] for row in by_error[error]) / len(by_error[error])
                         for error in present) / len(present)
        kept_clean = 1 - sum(row["stops"][name] for row in by_error["clean"]) / len(by_error["clean"])
        left[name] = {}
        for noisy in NOISE_SHARES:
            kept = noisy * kept_wrong + (1 - noisy) * kept_clean
            left[name][f"{noisy:.0%}"] = round(100 * noisy * kept_wrong / kept, 1) if kept else None
    tests = {}
    for group, chosen in groups.items():
        agent_only = sum(row["stops"]["validation_agent"] and not row["stops"]["execution"] for row in chosen)
        execution_only = sum(row["stops"]["execution"] and not row["stops"]["validation_agent"] for row in chosen)
        tests[group] = {"agent_only": agent_only, "execution_only": execution_only,
                        "p_two_sided": mcnemar_two_sided(agent_only, execution_only)}
    return {
        "false_alarms": {name: stopped(name, by_error["clean"]) for name in filters},
        "caught_by_error": {error: {name: stopped(name, by_error[error]) for name in filters} for error in present},
        "caught_by_group": {group: {name: stopped(name, chosen) for name in filters} for group, chosen in groups.items()},
        "agent_status": {error: dict(Counter(row["status"] for row in chosen)) for error, chosen in by_error.items()},
        "agent_codes": {error: dict(Counter(code for row in chosen for code in row["codes"]))
                        for error, chosen in by_error.items()},
        "same_answer_as_correct_sql": {error: sum(bool(row["same_answer"]) for row in by_error[error])
                                       for error in noise.SQL_ERRORS},
        "timeouts": sum(row["timeout"] for row in rows),
        "wrong_share_left_percent": left,
        "agent_vs_execution": tests,
        "pairs_for_a_person": sum(row["status"] == "needs_review" for row in rows),
    }


def report(out: Path) -> dict[str, Any]:
    """Build the report from the saved files. Confidence is added once ``confidence.jsonl`` exists."""
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    if sha256(out / "pairs.jsonl") != plan["pairs_sha256"]:
        raise ValueError("pairs.jsonl changed after prepare.")
    rows = read_lines(out / "filters.jsonl")
    scores, cutoffs, confidence = None, {}, None
    if (out / "confidence.jsonl").exists():
        confidence = json.loads((out / "confidence.json").read_text(encoding="utf-8"))
        if confidence["pairs_sha256"] != plan["pairs_sha256"]:
            raise ValueError("The confidence scores belong to other pairs.")
        scores = {item["id"]: item["mean_logprob"] for item in read_lines(out / "confidence.jsonl")}
        for source in plan["sets"]:
            clean = [scores[pair["id"]] for pair in read_lines(out / "pairs.jsonl")
                     if pair["set"] == source and pair["error"] == "calibration"]
            cutoffs[source] = confidence_cutoff(clean)
    filters = add_stops(rows, scores, cutoffs)
    return {
        "run_name": "noise_experiment", "date": date.today().isoformat(),
        "spec": "agentic_pipeline/agents/validation/docs/NOISE_EXPERIMENT_SPEC.md",
        "plan": plan, "cost": json.loads((out / "cost.json").read_text(encoding="utf-8")),
        "confidence": {**confidence, "cutoffs": cutoffs} if confidence else None,
        "sets": {source: set_report([row for row in rows if row["set"] == source], filters) for source in plan["sets"]},
    }


def summary_lines(result: Mapping[str, Any]) -> list[str]:
    lines = []
    for source, numbers in result["sets"].items():
        filters = [name for name in numbers["false_alarms"] if name != "none"]
        lines.append(f"\n{source}: percent of pairs stopped")
        lines.append(f"{'':20}{'pairs':>6}" + "".join(f"{name:>21}" for name in filters))
        table = {"clean (false alarms)": numbers["false_alarms"], **numbers["caught_by_error"],
                 **{f"all {group}": values for group, values in numbers["caught_by_group"].items()}}
        for label, values in table.items():
            lines.append(f"{label:20}{values['none']['total']:>6}" + "".join(f"{values[name]['percent']!s:>21}" for name in filters))
        for name in ("none", *filters):
            lines.append(f"wrong pairs left after {name}: {numbers['wrong_share_left_percent'][name]}")
    return lines


# --- Command line -----------------------------------------------------------------------


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("step", choices=("prepare", "filter", "report"))
    parser.add_argument("--out", type=Path, required=True, help="Run folder, for example data/noise/v1")
    parser.add_argument("--ehrsql-root", type=Path, default=EHRSQL_ROOT)
    parser.add_argument("--spider-train", type=Path, default=SPIDER_TRAIN)
    parser.add_argument("--spider-dbs", type=Path, default=SPIDER_DBS)
    parser.add_argument("--slice-file", type=Path, default=SLICE_FILE)
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    parser.add_argument("--smoke", action="store_true", help="prepare: 10 clean and 5 calibration pairs per set")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = parse_args(argv)
    db_roots = {"ehrsql": args.ehrsql_root, "spider": args.spider_dbs}
    if args.step == "prepare":
        sizes = {"base": 10, "calibration": 5, "review": 5} if args.smoke else {}
        sources = load_sources(args.ehrsql_root, args.spider_train, args.slice_file)
        print(json.dumps(prepare(args.out, sources, db_roots, **sizes), indent=2))
    elif args.step == "filter":
        print(json.dumps(run_filters(args.out, db_roots), indent=2))
    else:
        result = report(args.out)
        path = args.results_dir / f"{result['date']}_noise_experiment.json"
        with path.open("x", encoding="utf-8") as file:  # never overwrite an earlier report
            file.write(json.dumps(result, indent=2) + "\n")
        print("\n".join(summary_lines(result)))
        print(f"\nreport: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
