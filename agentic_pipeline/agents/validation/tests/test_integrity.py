"""Tests for integrity.py: each code, duplicate IDs, and the analyzer plugin end to end."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from agentic_pipeline.agents.validation import integrity
from agentic_pipeline.agents.validation.integrity import check_record, find_duplicate_ids

from .conftest import TOY_DB_ID


def make_record(**overrides: Any) -> dict[str, Any]:
    """A valid input record (DATA_CONTRACT section 1), with overrides."""
    record: dict[str, Any] = {
        "id": "spider_dev_0",
        "question": "List all names.",
        "sql": "SELECT name FROM people",
        "db_id": TOY_DB_ID,
        "is_impossible": False,
        "role": "test",
        "source": "spider",
        "split": "dev",
        "original": {},
    }
    record.update(overrides)
    return record


def codes(record: Any) -> list[str]:
    return [issue.code for issue in check_record(record)]


# --- check_record ---------------------------------------------------------------------


def test_valid_record_has_no_issues() -> None:
    assert check_record(make_record()) == []


def test_valid_with_cte_and_trailing_semicolon() -> None:
    assert codes(make_record(sql="WITH t AS (SELECT 1) SELECT * FROM t;")) == []


def test_semicolon_inside_string_is_one_statement() -> None:
    assert codes(make_record(sql="SELECT name FROM people WHERE name = 'a;b'")) == []


def test_missing_field() -> None:
    record = make_record()
    del record["db_id"]
    issues = check_record(record)
    assert [i.code for i in issues] == ["MISSING_FIELD"]
    assert "'db_id'" in issues[0].message
    assert issues[0].severity == "error"


def test_non_dict_record() -> None:
    assert codes(["not", "a", "dict"]) == ["INVALID_FIELD_TYPE"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"question": None},
        {"question": 5},
        {"sql": 12},
        {"id": 3},
        {"db_id": None},
        {"is_impossible": "false"},
        {"is_impossible": 0},
        {"role": "validation"},
        {"source": "bird"},
        {"split": True},
    ],
)
def test_invalid_field_type(overrides: dict[str, Any]) -> None:
    assert codes(make_record(**overrides)) == ["INVALID_FIELD_TYPE"]


def test_generated_source_is_allowed() -> None:
    assert codes(make_record(source="generated", split="generated", role="train")) == []


@pytest.mark.parametrize("question", ["", "   \n"])
def test_empty_question(question: str) -> None:
    assert codes(make_record(question=question)) == ["EMPTY_QUESTION"]


@pytest.mark.parametrize("sql", [None, "", "  "])
def test_answerable_missing_sql(sql: str | None) -> None:
    assert codes(make_record(sql=sql)) == ["ANSWERABLE_MISSING_SQL"]


def test_impossible_without_sql_is_fine() -> None:
    assert codes(make_record(is_impossible=True, sql=None)) == []


def test_impossible_has_sql_is_review() -> None:
    issues = check_record(make_record(is_impossible=True, sql="SELECT 1"))
    assert [i.code for i in issues] == ["IMPOSSIBLE_HAS_SQL"]
    assert issues[0].severity == "review"
    assert not integrity.has_errors(issues)


def test_impossible_sql_skips_statement_checks() -> None:
    assert codes(make_record(is_impossible=True, sql="DELETE FROM people")) == ["IMPOSSIBLE_HAS_SQL"]


def test_multiple_statements() -> None:
    assert codes(make_record(sql="SELECT 1; SELECT 2")) == ["MULTIPLE_STATEMENTS"]


def test_multiple_statements_with_write() -> None:
    assert codes(make_record(sql="SELECT 1; DROP TABLE people")) == [
        "MULTIPLE_STATEMENTS",
        "UNSUPPORTED_SQL_STATEMENT",
    ]


@pytest.mark.parametrize("sql", ["DELETE FROM people", "UPDATE people SET age = 1", "PRAGMA table_info(people)"])
def test_unsupported_sql_statement(sql: str) -> None:
    assert codes(make_record(sql=sql)) == ["UNSUPPORTED_SQL_STATEMENT"]


def test_custom_required_fields_skip_original() -> None:
    record = make_record()
    del record["original"]
    assert codes(record) == ["MISSING_FIELD"]
    assert check_record(record, required=integrity.ANALYZER_REQUIRED_FIELDS) == []


def test_issue_to_dict() -> None:
    issue = check_record(make_record(question=""))[0]
    assert issue.to_dict() == {"code": "EMPTY_QUESTION", "message": "Question is empty.", "severity": "error"}


def test_check_record_does_not_mutate() -> None:
    record = make_record(sql="SELECT 1; SELECT 2")
    before = json.dumps(record, sort_keys=True)
    check_record(record)
    assert json.dumps(record, sort_keys=True) == before


# --- find_duplicate_ids ---------------------------------------------------------------


def test_find_duplicate_ids() -> None:
    records = [
        make_record(id="a"),
        make_record(id="b"),
        make_record(id="a"),
        make_record(id="c"),
        make_record(id="c"),
        make_record(id="c"),
        {"no_id": True},
        "not a dict",
        make_record(id=None),
    ]
    assert find_duplicate_ids(records) == {"a", "c"}


def test_find_duplicate_ids_none() -> None:
    assert find_duplicate_ids([make_record(id="a"), make_record(id="b")]) == set()


# --- Analyzer plugin, end to end ------------------------------------------------------


def _run_analyzer(tmp_path: Path, db_root: Path, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Run the analyzer with our plugin first; return annotated items in input order."""
    from text2sql_pipeline.pipeline.engine import run_pipeline

    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps(rows), encoding="utf-8")
    config = {
        "sourceDb": {"dialect": "sqlite", "kind": "file", "endpoint": str(db_root)},
        "load": {"name": "json", "params": {"path": str(input_path)}},
        "progress": {"show_progress": False},
        "normalize": [
            {
                "name": "alias_mapper",
                "params": {"mapping": {"question": "question", "sql": "query", "dbId": "db_id", "id": "id"}},
            }
        ],
        "analyze": [
            {"name": "record_integrity", "params": {"enabled": True}},
            {"name": "query_syntax_analyzer", "params": {"enabled": True}},
            {
                "name": "query_execution_analyzer",
                "params": {"enabled": True, "mode": "select_only", "timeout_seconds": 10, "safety_limit": None},
            },
        ],
        "output": {
            "dataset_name": "integrity_test",
            "base_dir": str(tmp_path / "out"),
            "jsonl_enabled": True,
            "reports": {"enabled": False},
        },
    }
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    out_dir = Path(run_pipeline(str(config_path)))
    lines = (out_dir / "annotatedOutputDataset.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def _analyzer_row(index: int, **overrides: Any) -> dict[str, Any]:
    """An analyzer input row: row index as ``id``, contract fields in metadata."""
    row: dict[str, Any] = {
        "id": str(index),
        "question": "List all names.",
        "query": "SELECT name FROM people",
        "db_id": TOY_DB_ID,
        "record_id": f"spider_dev_{index}",
        "role": "test",
        "source": "spider",
        "split": "dev",
        "is_impossible": False,
    }
    row.update(overrides)
    return row


def _steps(item: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {step["name"]: step for step in item["metadata"]["analysisSteps"]}


def test_plugin_is_registered() -> None:
    from text2sql_pipeline.pipeline.registry import get_class

    assert get_class("analyzer", "record_integrity") is integrity.RecordIntegrityAnalyzer


def test_plugin_end_to_end(tmp_path: Path, db_root: Path) -> None:
    rows = [
        _analyzer_row(0),
        _analyzer_row(1, query="SELECT 1; SELECT 2"),
        _analyzer_row(2, question="  "),
        _analyzer_row(3, query="DELETE FROM people"),
    ]
    items = _run_analyzer(tmp_path, db_root, rows)
    assert [item["id"] for item in items] == ["0", "1", "2", "3"]

    # Valid record: integrity ok, later checks run.
    ok = _steps(items[0])
    assert list(ok)[0] == "record_integrity"
    assert ok["record_integrity"]["status"] == "ok"
    assert ok["record_integrity"]["issues"] == []
    assert "duration_ms" in ok["record_integrity"]
    assert ok["query_syntax"]["status"] == "ok"
    assert ok["query_execution"]["status"] == "ok"

    # Integrity errors: step failed, later analyzers skipped.
    expected = {1: "MULTIPLE_STATEMENTS", 2: "EMPTY_QUESTION", 3: "UNSUPPORTED_SQL_STATEMENT"}
    for index, code in expected.items():
        steps = _steps(items[index])
        assert steps["record_integrity"]["status"] == "failed"
        assert [i["code"] for i in steps["record_integrity"]["issues"]] == [code]
        assert steps["query_syntax"]["status"] == "skipped"
        assert steps["query_execution"]["status"] == "skipped"


def test_plugin_review_issue_does_not_fail(tmp_path: Path, db_root: Path) -> None:
    # Normally impossible questions are not sent to the analyzer; this checks the
    # plugin marks a review-only issue as "warns", not "failed".
    items = _run_analyzer(tmp_path, db_root, [_analyzer_row(0, is_impossible=True)])
    steps = _steps(items[0])
    assert steps["record_integrity"]["status"] == "warns"
    assert [i["code"] for i in steps["record_integrity"]["issues"]] == ["IMPOSSIBLE_HAS_SQL"]
    assert steps["query_syntax"]["status"] == "ok"


def test_plugin_missing_metadata_fails(tmp_path: Path, db_root: Path) -> None:
    row = _analyzer_row(0)
    del row["role"]
    steps = _steps(_run_analyzer(tmp_path, db_root, [row])[0])
    assert steps["record_integrity"]["status"] == "failed"
    assert [i["code"] for i in steps["record_integrity"]["issues"]] == ["MISSING_FIELD"]
    assert steps["query_execution"]["status"] == "skipped"
