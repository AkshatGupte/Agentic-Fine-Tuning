"""Validate Text-to-SQL examples and write a report (Validation Agent, survey component E2).

Every record gets ``accepted``, ``rejected`` or ``needs_review``
(docs/DATA_CONTRACT.md). Inputs and databases are only read, never changed.

Steps:
 1. Load records through ``adapters.py`` (Spider JSON list or EHRSQL split).
 2. Integrity check every record (``integrity.check_record`` + duplicate IDs).
 3. Check each database: a missing or unopenable file gives ``DB_MISSING``, a
    file with no tables gives ``DB_EMPTY``.
 4. Copy the good databases into a temporary folder (the analyzer opens
    databases read-write) and run the Text2SQL Dataset Analyzer on records that
    are not impossible questions and whose database passed.
 5. Build output records with ``verdict.py``.
 6. Write ``results.jsonl`` and ``summary.json`` to
    ``<output_dir>/<run_name>/``; the analyzer's raw output goes in its
    ``analyzer/`` subfolder.

Run from the repository root (fish):
    # Spider, 10 records
    .venv-validation/bin/python -m agentic_pipeline.agents.validation.run_validation \\
        --source spider --input data/splits/dev_eval.json \\
        --db-root data/raw/spider/database --smoke

    # EHRSQL valid split (database found under --data-root, nested or flat layout)
    .venv-validation/bin/python -m agentic_pipeline.agents.validation.run_validation \\
        --source ehrsql --data-root data/raw/ehrsql/dataset/ehrsql --split valid --limit 200

Version 2 (docs/V2_SPEC.md): add ``--config <this folder>/validation_v2.yaml`` and, for the round-trip
check, ``--attempts <folder of run_round_trip.py>``.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import shutil
import sqlite3
import tempfile
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import yaml

from agentic_pipeline.agents.validation import adapters, integrity, meaning, verdict
from agentic_pipeline.agents.validation.verdict import DbCheck
from common.sql.schema import get_schema

LOGGER = logging.getLogger("validation")
DEFAULT_CONFIG = Path(__file__).with_name("validation.yaml")
# db_id becomes a path component: allow only plain names.
SAFE_DB_ID = re.compile(r"^[A-Za-z0-9_-]+$")


# --- Databases ------------------------------------------------------------------------


def database_candidates(db_root: Path, db_id: str) -> tuple[Path, Path]:
    """Nested layout ``<root>/<db_id>/<db_id>.sqlite`` first, then flat ``<root>/<db_id>.sqlite``."""
    return db_root / db_id / f"{db_id}.sqlite", db_root / f"{db_id}.sqlite"


def check_database(db_root: Path, db_id: str) -> tuple[DbCheck, Path | None]:
    """Check that a database exists, opens read-only, and has tables."""
    started = time.perf_counter()

    def done(ok: bool, code: str | None, message: str | None, path: Path | None) -> tuple[DbCheck, Path | None]:
        return DbCheck(ok, code, message, round((time.perf_counter() - started) * 1000, 3)), path

    if not SAFE_DB_ID.match(db_id):
        return done(False, "DB_MISSING", f"Unsafe database id {db_id!r}; expected letters, digits, '_' or '-'.", None)
    path = next((p for p in database_candidates(db_root, db_id) if p.is_file()), None)
    if path is None:
        tried = ", ".join(str(p) for p in database_candidates(db_root, db_id))
        return done(False, "DB_MISSING", f"Database file not found. Tried: {tried}", None)
    try:
        schema = get_schema(path)
    except sqlite3.Error as error:
        return done(False, "DB_MISSING", f"Database cannot be opened: {error}", None)
    if not schema.strip():
        return done(False, "DB_EMPTY", f"Database has no tables: {path}", None)
    return done(True, None, None, path)


# --- Analyzer -------------------------------------------------------------------------


def analyzer_row(index: int, record: dict[str, Any]) -> dict[str, Any]:
    """Analyzer input row: row index as join key, contract fields in metadata, no ``original``."""
    row: dict[str, Any] = {"id": str(index)}
    for source_key, row_key in (("question", "question"), ("sql", "query"), ("db_id", "db_id"), ("id", "record_id")):
        if source_key in record:
            row[row_key] = record[source_key]
    for key in ("role", "source", "split", "is_impossible"):
        if key in record:
            row[key] = record[key]
    return row


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def run_analyzer(
    rows: list[dict[str, Any]],
    databases: dict[str, Path],
    config: dict[str, Any],
    analyzer_dir: Path,
) -> tuple[dict[str, dict[str, dict[str, Any]]], dict[str, dict[str, dict[str, Any]]]]:
    """Run the analyzer on ``rows`` against temporary database copies.

    Returns ``(steps, metrics)``, both keyed by row id: ``steps[row_id][step_name]``
    is the annotation, ``metrics[row_id][metrics_file_stem]`` the metric line
    (``schema_validation`` is matched by ``db_id``).
    """
    from text2sql_pipeline.pipeline.engine import run_pipeline

    analyzer_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="validation_db_") as tmp:
        db_root = Path(tmp)
        for db_id, source_path in databases.items():
            target = db_root / db_id / f"{db_id}.sqlite"
            target.parent.mkdir(parents=True)
            shutil.copy2(source_path, target)

        input_path = analyzer_dir / "analyzer_input.json"
        input_path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        run_config = json.loads(json.dumps(config))  # deep copy
        run_config["sourceDb"]["endpoint"] = str(db_root)
        run_config["load"]["params"] = {"path": str(input_path)}
        run_config["output"]["base_dir"] = str(analyzer_dir)
        run_config.setdefault("progress", {})["expected_items"] = len(rows)
        config_path = analyzer_dir / "analyzer_config.yaml"
        config_path.write_text(yaml.safe_dump(run_config, sort_keys=False), encoding="utf-8")
        output_dir = Path(run_pipeline(str(config_path)))

    steps: dict[str, dict[str, dict[str, Any]]] = {}
    for item in _read_jsonl(output_dir / "annotatedOutputDataset.jsonl"):
        steps[str(item["id"])] = {step["name"]: step for step in (item.get("metadata") or {}).get("analysisSteps", [])}

    metrics: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    schema_by_db = {m.get("db_id"): m for m in _read_jsonl(output_dir / "schema_validation_metrics.jsonl")}
    for stem in verdict.METRIC_FILES.values():
        if stem == "schema_validation":
            continue
        for line in _read_jsonl(output_dir / f"{stem}_metrics.jsonl"):
            metrics[str(line.get("item_id"))][stem] = line
    for row in rows:
        if row.get("db_id") in schema_by_db:
            metrics[row["id"]]["schema_validation"] = schema_by_db[row["db_id"]]
    return steps, dict(metrics)


# --- Validation -----------------------------------------------------------------------


def load_config(config_path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return ``(runner_settings, analyzer_config)``; a file with ``base`` adds to that file's settings."""
    with config_path.open(encoding="utf-8") as file:
        config = yaml.safe_load(file)
    runner = config.pop("runner", {}) or {}
    if base := config.pop("base", None):
        base_runner, base_config = load_config(config_path.with_name(base))
        runner, config = {**base_runner, **runner}, {**base_config, **config}
    return runner, config


def validate_records(
    records: list[Any],
    db_root: Path,
    analyzer_config: dict[str, Any],
    run_dir: Path,
    antipattern_warning_patterns: Iterable[str] = (),
    version2: Mapping[str, bool] | None = None,
    attempts: Mapping[str, Sequence[str]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, DbCheck]]:
    """Validate input records; return output records (same order) and database checks.

    ``version2`` switches on the checks of ``meaning.py``; ``attempts`` holds the round-trip replies
    per record ID.
    """
    version2 = version2 or {}
    round_trip = meaning.RoundTrip(attempts or {}) if version2.get("round_trip") else None
    duplicates = integrity.find_duplicate_ids(records)
    issues: list[list[integrity.Issue]] = []
    integrity_ms: list[float] = []
    for record in records:
        started = time.perf_counter()
        issues.append(integrity.check_record(record))
        integrity_ms.append(round((time.perf_counter() - started) * 1000, 3))

    def is_impossible(record: Any) -> bool:
        return isinstance(record, dict) and record.get("is_impossible") is True

    def usable_db_id(record: Any) -> str | None:
        db_id = record.get("db_id") if isinstance(record, dict) else None
        return db_id if isinstance(db_id, str) else None

    db_checks: dict[str, DbCheck] = {}
    db_paths: dict[str, Path] = {}
    for record in records:
        db_id = usable_db_id(record)
        if db_id is None or is_impossible(record) or db_id in db_checks:
            continue
        db_checks[db_id], path = check_database(db_root, db_id)
        if path is not None:
            db_paths[db_id] = path
            LOGGER.info("database %s: ok", db_id)
        else:
            LOGGER.warning("database %s: %s", db_id, db_checks[db_id].code)

    def checked_sql(record: dict[str, Any]) -> dict[str, str]:
        """The SQL that the checks read, if it differs from the record's SQL."""
        sql = record.get("sql")
        if not version2.get("normal_ranges") or not isinstance(sql, str) or not meaning.uses_ehrsql_sql(record):
            return {}
        replaced = meaning.replace_ranges(sql)
        return {} if replaced == sql else {"sql": replaced}

    def meaning_checks(record: dict[str, Any], output: dict[str, Any]) -> dict[str, dict[str, Any]]:
        """Version 2 checks of one answerable record; skipped when its SQL failed a check or timed out."""
        names = [name for name in ("empty_result", "round_trip") if version2.get(name)]
        if output["status"] == "rejected" or output["checks"]["execution"]["status"] == "review":
            return {name: verdict.make_check(duration_ms=None, status="skipped") for name in names}
        changed = checked_sql(record)
        sql, path = changed.get("sql", record["sql"]), db_paths[record["db_id"]]
        checks = {}
        if "empty_result" in names:
            checks["empty_result"] = meaning.result_check(sql, path, meaning.uses_ehrsql_sql(record), bool(changed))
        if round_trip is not None:
            checks["round_trip"] = round_trip.check(record["id"], sql, path)
        return checks

    to_analyze = [
        index
        for index, record in enumerate(records)
        if not is_impossible(record) and (db_id := usable_db_id(record)) is not None and db_checks[db_id].ok
    ]
    steps: dict[str, dict[str, dict[str, Any]]] = {}
    metrics: dict[str, dict[str, dict[str, Any]]] = {}
    if to_analyze:
        rows = [analyzer_row(index, {**records[index], **checked_sql(records[index])}) for index in to_analyze]
        needed = {row["db_id"] for row in rows}
        LOGGER.info("running analyzer on %d of %d records", len(rows), len(records))
        steps, metrics = run_analyzer(
            rows, {db_id: db_paths[db_id] for db_id in needed}, analyzer_config, run_dir / "analyzer"
        )

    outputs = []
    for index, record in enumerate(records):
        db_id = usable_db_id(record)
        record_id = record.get("id") if isinstance(record, dict) else None
        build = partial(
            verdict.build_output,
            record,
            integrity_issues=issues[index],
            integrity_ms=integrity_ms[index],
            duplicate=isinstance(record_id, str) and record_id in duplicates,
            db_check=db_checks.get(db_id) if db_id is not None else None,
            steps=steps.get(str(index)),
            metrics=metrics.get(str(index)),
            antipattern_warning_patterns=antipattern_warning_patterns,
        )
        output = build()
        if version2 and isinstance(record, dict) and not is_impossible(record):
            output = build(extra_checks=meaning_checks(record, output))
        outputs.append(output)
    return outputs, db_checks


def summarize(outputs: list[dict[str, Any]], db_checks: dict[str, DbCheck], wall_ms: float) -> dict[str, Any]:
    """Counts by status, role, source, check, and code; total and per-check time."""
    by_role: dict[str, Counter[str]] = defaultdict(Counter)
    by_source: dict[str, Counter[str]] = defaultdict(Counter)
    check_status: dict[str, Counter[str]] = defaultdict(Counter)
    check_ms: Counter[str] = Counter()
    seen_db: set[Any] = set()
    for output in outputs:
        by_role[str(output["role"])][output["status"]] += 1
        by_source[str(output["source"])][output["status"]] += 1
        for name, check in output["checks"].items():
            check_status[name][check["status"]] += 1
            duration = check.get("duration_ms") or 0.0
            if name == "database":  # database-level time: count once per database
                db_id = output["record"].get("db_id") if isinstance(output["record"], dict) else None
                if db_id in seen_db:
                    continue
                seen_db.add(db_id)
            check_ms[name] += duration
    return {
        "records": len(outputs),
        "by_status": dict(Counter(output["status"] for output in outputs)),
        "by_role": {role: dict(counts) for role, counts in by_role.items()},
        "by_source": {source: dict(counts) for source, counts in by_source.items()},
        "by_check": {name: dict(counts) for name, counts in check_status.items()},
        "error_codes": dict(Counter(e["code"] for output in outputs for e in output["errors"])),
        "warning_codes": dict(Counter(w["code"] for output in outputs for w in output["warnings"])),
        "databases": {db_id: {"ok": c.ok, "code": c.code, "message": c.message} for db_id, c in db_checks.items()},
        "time_ms": {"total": round(wall_ms, 3), "per_check": {k: round(v, 3) for k, v in check_ms.items()}},
    }


def write_report(run_dir: Path, outputs: list[dict[str, Any]], summary: dict[str, Any]) -> None:
    """Write ``results.jsonl`` (one output record per line) and ``summary.json``."""
    with (run_dir / "results.jsonl").open("w", encoding="utf-8") as file:
        for output in outputs:
            file.write(json.dumps(output, ensure_ascii=False, default=str) + "\n")
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run(
    records: list[Any],
    db_root: Path,
    config_path: Path,
    output_dir: Path | None,
    run_name: str,
    run_info: dict[str, Any],
    attempts: Mapping[str, Sequence[str]] | None = None,
) -> Path:
    """Validate ``records`` and write the report; return the run folder."""
    started = time.perf_counter()
    runner_settings, analyzer_config = load_config(config_path)
    output_dir = output_dir or Path(runner_settings.get("output_dir", "validation_reports"))
    run_dir = output_dir / run_name
    run_dir.mkdir(parents=True, exist_ok=False)  # never overwrite an earlier run

    outputs, db_checks = validate_records(
        records, db_root, analyzer_config, run_dir, runner_settings.get("antipattern_warning_patterns") or (),
        runner_settings.get("version2"), attempts,
    )
    summary = {
        "run_name": run_name,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "config": str(config_path),
        "db_root": str(db_root),
        **run_info,
        **summarize(outputs, db_checks, (time.perf_counter() - started) * 1000),
    }
    write_report(run_dir, outputs, summary)
    return run_dir


# --- Command line ---------------------------------------------------------------------


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", choices=("spider", "ehrsql"), required=True)
    parser.add_argument("--input", type=Path, help="Spider JSON list file (spider)")
    parser.add_argument("--role", choices=adapters.ROLES, help="Spider role, if the file name is not known")
    parser.add_argument("--data-root", type=Path, help="EHRSQL folder with the split files (ehrsql)")
    parser.add_argument("--split", choices=tuple(adapters.EHRSQL_SPLIT_ROLES), help="EHRSQL split (ehrsql)")
    parser.add_argument("--db-root", type=Path, help="Database folder; ehrsql default: --data-root")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="validation.yaml")
    parser.add_argument("--attempts", type=Path, help="Version 2: output folder of run_round_trip.py")
    parser.add_argument("--output-dir", type=Path, help="Report folder (default: runner.output_dir in the yaml)")
    parser.add_argument("--run-name", help="Run subfolder name (default: <source>_<split>_<time>)")
    parser.add_argument("--limit", type=int, help="Validate only the first N records")
    parser.add_argument("--smoke", action="store_true", help="Validate only runner.smoke_limit records")
    args = parser.parse_args(argv)
    if args.source == "spider" and (args.input is None or args.db_root is None):
        parser.error("--source spider needs --input and --db-root")
    if args.source == "ehrsql" and (args.data_root is None or args.split is None):
        parser.error("--source ehrsql needs --data-root and --split")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")
    return args


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = parse_args(argv)

    if args.source == "spider":
        records = adapters.load_spider(args.input, role=args.role)
        split = args.input.stem
        db_root = args.db_root
        run_info: dict[str, Any] = {"source": "spider", "input": str(args.input), "split": split}
    else:
        records = adapters.load_ehrsql(args.data_root, args.split)
        split = args.split
        db_root = args.db_root or args.data_root
        run_info = {"source": "ehrsql", "data_root": str(args.data_root), "split": split}

    limit = args.limit
    if args.smoke:
        runner_settings, _ = load_config(args.config)
        limit = int(runner_settings.get("smoke_limit", 10))
    total = len(records)
    if limit is not None:
        records = records[:limit]
    run_info.update({"records_in_file": total, "limit": limit, "smoke": args.smoke})

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_name = args.run_name or f"{args.source}_{split}_{timestamp}{'_smoke' if args.smoke else ''}"
    LOGGER.info("validating %d of %d records (%s %s)", len(records), total, args.source, split)

    attempts = None
    if args.attempts is not None:
        from agentic_pipeline.agents.validation.run_round_trip import load_attempts

        attempts = load_attempts(args.attempts)
        run_info["attempts"] = str(args.attempts)
    run_dir = run(records, db_root, args.config, args.output_dir, run_name, run_info, attempts)
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    print(f"\n{summary['records']} records: " + ", ".join(f"{n} {s}" for s, n in sorted(summary["by_status"].items())))
    for kind in ("error_codes", "warning_codes"):
        if summary[kind]:
            print(f"{kind}: " + ", ".join(f"{c} {n}" for c, n in sorted(summary[kind].items())))
    print(f"report: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
