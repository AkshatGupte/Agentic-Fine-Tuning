"""End-to-end tests for run_validation.py on fixture databases (real analyzer, no real data)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from agentic_pipeline.agents.validation import run_validation
from agentic_pipeline.agents.validation.run_validation import check_database

from .conftest import EMPTY_DB_ID, TOY_DB_ID, make_toy_db


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rec(index: int, **overrides: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "id": f"t_{index}",
        "question": "List all names.",
        "sql": "SELECT name FROM people",
        "db_id": TOY_DB_ID,
        "is_impossible": False,
        "role": "train",
        "source": "spider",
        "split": "dev",
        "original": {"row": index},
    }
    record.update(overrides)
    return record


def read_results(run_dir: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in (run_dir / "results.jsonl").read_text(encoding="utf-8").splitlines()]


# --- Database check -------------------------------------------------------------------


def test_check_database(db_root: Path, tmp_path: Path) -> None:
    ok, path = check_database(db_root, TOY_DB_ID)
    assert ok.ok and path == db_root / TOY_DB_ID / f"{TOY_DB_ID}.sqlite"
    assert check_database(db_root, EMPTY_DB_ID)[0].code == "DB_EMPTY"
    assert check_database(db_root, "nope")[0].code == "DB_MISSING"
    assert check_database(db_root, "../toy")[0].code == "DB_MISSING"  # unsafe id
    (db_root / "junk").mkdir()
    (db_root / "junk" / "junk.sqlite").write_text("not a database")
    junk = check_database(db_root, "junk")[0]
    assert junk.code == "DB_MISSING" and "cannot be opened" in (junk.message or "")
    assert not (db_root / "nope").exists()  # nothing created


def test_check_database_flat_layout(tmp_path: Path) -> None:
    make_toy_db(tmp_path / "flat.sqlite")
    ok, path = check_database(tmp_path, "flat")
    assert ok.ok and path == tmp_path / "flat.sqlite"


# --- Full run -------------------------------------------------------------------------


CASES: list[tuple[dict[str, Any], str, list[str], list[str]]] = [
    # (overrides, expected status, error codes, warning codes)
    ({}, "accepted", [], []),
    ({"sql": "SELECT nme FROM people"}, "rejected", ["UNKNOWN_COLUMN"], []),
    ({"sql": "SELECT * FROM nope"}, "rejected", ["UNKNOWN_TABLE"], ["ANTIPATTERN_REMARK"]),
    ({"sql": "SELECT 1; SELECT 2"}, "rejected", ["MULTIPLE_STATEMENTS"], []),
    ({"sql": "DELETE FROM people"}, "rejected", ["UNSUPPORTED_SQL_STATEMENT"], []),
    ({"question": "  "}, "rejected", ["EMPTY_QUESTION"], []),
    ({"db_id": "missing_db"}, "rejected", ["DB_MISSING"], []),
    ({"db_id": EMPTY_DB_ID}, "rejected", ["DB_EMPTY"], []),
    ({"sql": "SELECT name FROM people WHERE age = NULL"}, "needs_review", ["ANTIPATTERN_DEFECT"], ["EMPTY_RESULT"]),
    ({"question": "Who is older than 100?", "sql": "SELECT name FROM people WHERE age > 100"},
     "accepted", [], ["CONSISTENCY_UNRESOLVED", "EMPTY_RESULT"]),  # analyzer cannot bind "older than" to age
    ({"sql": "SELECT name FROM people ORDER BY age DESC LIMIT 1"}, "accepted", [], ["NONDETERMINISTIC_RESULT"]),
    ({"is_impossible": True, "sql": None}, "accepted", [], []),
    ({"is_impossible": True}, "needs_review", ["IMPOSSIBLE_HAS_SQL"], []),
    ({"source": "analyst_correction", "sql": "SELECT nme FROM people"}, "needs_review", ["UNKNOWN_COLUMN"], []),
    # scalar_subquery_cardinality is in runner.antipattern_warning_patterns (validation.yaml)
    ({"question": "Who has the same age as Ben?",
      "sql": "SELECT name FROM people WHERE age = (SELECT age FROM people WHERE name = 'Ben')"},
     "accepted", [], ["ANTIPATTERN_REMARK"]),
]


@pytest.fixture
def run_dir(tmp_path: Path, db_root: Path) -> Path:
    records = [rec(i, **overrides) for i, (overrides, *_rest) in enumerate(CASES)]
    records.append(rec(0))  # duplicate of t_0
    return run_validation.run(
        records, db_root, run_validation.DEFAULT_CONFIG, tmp_path / "reports", "test_run", {"source": "test"}
    )


def test_run_statuses_and_codes(run_dir: Path) -> None:
    results = read_results(run_dir)
    assert len(results) == len(CASES) + 1
    for index, (overrides, status, errors, warnings) in enumerate(CASES[1:], start=1):
        output = results[index]
        assert output["id"] == f"t_{index}"
        assert output["status"] == status, (overrides, output["errors"], output["warnings"])
        assert sorted(e["code"] for e in output["errors"]) == sorted(errors), overrides
        assert sorted(w["code"] for w in output["warnings"]) == sorted(warnings), overrides
    # t_0 appears twice: both rejected as duplicates.
    for output in (results[0], results[-1]):
        assert output["status"] == "rejected"
        assert [e["code"] for e in output["errors"]] == ["DUPLICATE_ID"]


def test_run_check_statuses(run_dir: Path) -> None:
    results = {r["record"]["original"]["row"]: r for r in read_results(run_dir)[:-1]}
    passed = results[1]["checks"]  # unknown column: only execution fails
    assert passed["sql_parse"]["status"] == "passed"
    assert passed["execution"]["status"] == "failed"
    multi = results[3]["checks"]  # integrity failure: analyzer skips SQL checks
    assert multi["integrity"]["status"] == "failed"
    assert {multi[n]["status"] for n in ("sql_parse", "antipattern", "consistency", "execution")} == {"skipped"}
    impossible = results[11]["checks"]
    assert {impossible[n]["status"] for n in ("database", "sql_parse", "execution")} == {"not_applicable"}
    missing_db = results[6]["checks"]
    assert missing_db["database"]["status"] == "failed"
    assert missing_db["execution"]["status"] == "skipped"
    for output in results.values():
        assert isinstance(output["checks"]["integrity"]["duration_ms"], float)


def test_run_keeps_records_unchanged(run_dir: Path) -> None:
    results = read_results(run_dir)
    assert results[2]["record"] == rec(2, sql="SELECT * FROM nope")


def test_run_summary(run_dir: Path) -> None:
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["records"] == len(CASES) + 1
    assert sum(summary["by_status"].values()) == summary["records"]
    assert summary["by_status"]["accepted"] == 4
    assert summary["by_role"]["train"] == summary["by_status"]
    assert summary["error_codes"]["DUPLICATE_ID"] == 2
    assert summary["warning_codes"]["EMPTY_RESULT"] == 2
    assert summary["databases"]["missing_db"]["code"] == "DB_MISSING"
    assert summary["databases"][TOY_DB_ID]["ok"] is True
    assert set(summary["time_ms"]["per_check"]) == {
        "integrity", "database", "sql_parse", "antipattern", "consistency", "execution"
    }
    assert summary["time_ms"]["total"] > 0
    assert (run_dir / "analyzer").is_dir()


def test_run_without_warning_patterns_keeps_defect(tmp_path: Path, db_root: Path) -> None:
    config = yaml.safe_load(run_validation.DEFAULT_CONFIG.read_text(encoding="utf-8"))
    assert config["runner"].pop("antipattern_warning_patterns") == ["scalar_subquery_cardinality"]
    config_path = tmp_path / "no_patterns.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    sql = "SELECT name FROM people WHERE age = (SELECT age FROM people WHERE name = 'Ben')"
    record = rec(0, question="Who has the same age as Ben?", sql=sql)
    run_dir = run_validation.run([record], db_root, config_path, tmp_path / "reports", "no_patterns", {})
    [output] = read_results(run_dir)
    assert output["status"] == "needs_review"
    assert [e["code"] for e in output["errors"]] == ["ANTIPATTERN_DEFECT"]


def test_run_refuses_to_overwrite(tmp_path: Path, db_root: Path, run_dir: Path) -> None:
    with pytest.raises(FileExistsError):
        run_validation.run([rec(0)], db_root, run_validation.DEFAULT_CONFIG, tmp_path / "reports", "test_run", {})


def test_run_without_analyzer_records(tmp_path: Path, db_root: Path) -> None:
    records = [rec(0, is_impossible=True, sql=None), rec(1, db_id="missing_db")]
    run_dir = run_validation.run(records, db_root, run_validation.DEFAULT_CONFIG, tmp_path, "no_analyzer", {})
    assert [r["status"] for r in read_results(run_dir)] == ["accepted", "rejected"]
    assert not (run_dir / "analyzer").exists()


# --- Command line ---------------------------------------------------------------------


def test_cli_spider_does_not_change_inputs(tmp_path: Path, db_root: Path) -> None:
    source = [
        {"db_id": TOY_DB_ID, "query": "SELECT name FROM people", "question": "List all names."},
        {"db_id": TOY_DB_ID, "query": "SELECT nme FROM people", "question": "List all names."},
    ] * 8
    input_path = tmp_path / "dev.json"
    input_path.write_text(json.dumps(source), encoding="utf-8")
    db_file = db_root / TOY_DB_ID / f"{TOY_DB_ID}.sqlite"
    before = (sha256(input_path), sha256(db_file))

    code = run_validation.main([
        "--source", "spider", "--input", str(input_path), "--db-root", str(db_root),
        "--output-dir", str(tmp_path / "reports"), "--run-name", "cli", "--smoke",
    ])

    assert code == 0
    assert (sha256(input_path), sha256(db_file)) == before
    results = read_results(tmp_path / "reports" / "cli")
    assert len(results) == 10  # runner.smoke_limit
    assert results[0]["id"] == "spider_dev_0" and results[0]["role"] == "test"
    assert [r["status"] for r in results[:2]] == ["accepted", "rejected"]
    summary = json.loads((tmp_path / "reports" / "cli" / "summary.json").read_text())
    assert summary["records_in_file"] == 16 and summary["smoke"] is True


def test_cli_ehrsql_flat_layout_with_impossible(tmp_path: Path) -> None:
    data_root = tmp_path / "ehrsql"
    make_toy_db(data_root / "mimic_iii.sqlite")
    split = [
        {"id": "a1", "db_id": "mimic_iii", "question": "List all names.", "query": "SELECT name FROM people",
         "split": "valid", "is_impossible": False},
        {"id": "a2", "db_id": "mimic_iii", "question": "What is the weather?", "query": "null",
         "split": "valid", "is_impossible": True},
        {"id": "a3", "db_id": "mimic_iii", "question": "Names?", "query": None,
         "split": "valid", "is_impossible": False},
    ]
    (data_root / "valid.json").write_text(json.dumps(split), encoding="utf-8")

    code = run_validation.main([
        "--source", "ehrsql", "--data-root", str(data_root), "--split", "valid",
        "--output-dir", str(tmp_path / "reports"), "--run-name", "ehr", "--limit", "3",
    ])

    assert code == 0
    results = read_results(tmp_path / "reports" / "ehr")
    assert [r["id"] for r in results] == ["ehrsql_valid_a1", "ehrsql_valid_a2", "ehrsql_valid_a3"]
    assert [r["status"] for r in results] == ["accepted", "accepted", "rejected"]
    assert results[1]["checks"]["execution"]["status"] == "not_applicable"
    assert [e["code"] for e in results[2]["errors"]] == ["ANSWERABLE_MISSING_SQL"]
    assert all(r["role"] == "test" for r in results)


@pytest.mark.parametrize(
    "argv",
    [
        ["--source", "spider", "--input", "x.json"],
        ["--source", "ehrsql", "--data-root", "x"],
        ["--source", "spider", "--input", "x.json", "--db-root", "d", "--limit", "0"],
    ],
)
def test_cli_argument_errors(argv: list[str]) -> None:
    with pytest.raises(SystemExit):
        run_validation.parse_args(argv)
