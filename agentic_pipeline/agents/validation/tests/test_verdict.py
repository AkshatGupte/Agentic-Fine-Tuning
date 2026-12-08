"""Tests for verdict.py: check mapping, status precedence, analyst-correction rule.

Step and metric dicts mirror what the analyzer wrote in a probe run on 2026-12-07.
"""

from __future__ import annotations

from typing import Any

import pytest

from agentic_pipeline.agents.validation import verdict
from agentic_pipeline.agents.validation.integrity import Issue
from agentic_pipeline.agents.validation.verdict import DbCheck

DB_OK = DbCheck(True, None, None, 1.0)


def record(**overrides: Any) -> dict[str, Any]:
    base = {
        "id": "spider_dev_0",
        "question": "List all names.",
        "sql": "SELECT name FROM people",
        "db_id": "toy",
        "is_impossible": False,
        "role": "test",
        "source": "spider",
        "split": "dev",
        "original": {},
    }
    base.update(overrides)
    return base


def ok_steps(**overrides: dict[str, Any]) -> dict[str, dict[str, Any]]:
    steps = {
        "record_integrity": {"name": "record_integrity", "status": "ok", "issues": []},
        "schema_analysis": {"name": "schema_analysis", "status": "ok"},
        "query_syntax": {"name": "query_syntax", "status": "ok"},
        "question_sql_consistency": {"name": "question_sql_consistency", "status": "ok",
                                     "contradicted_count": 0, "unresolved_count": 0},
        "query_antipattern": {"name": "query_antipattern", "status": "ok", "antipattern_count": 0, "defect_count": 0},
        "query_execution": {"name": "query_execution", "status": "ok", "row_count": 3, "determinism": "DETERMINISTIC"},
    }
    steps.update(overrides)
    return steps


def metric(status: str = "ok", duration_ms: float = 1.0, **extra: Any) -> dict[str, Any]:
    return {"status": status, "duration_ms": duration_ms, "err": None, "features": {}, "stats": {}, **extra}


def build(rec: dict[str, Any] | None = None, **kwargs: Any) -> dict[str, Any]:
    kwargs.setdefault("integrity_issues", [])
    kwargs.setdefault("integrity_ms", 0.1)
    kwargs.setdefault("duplicate", False)
    kwargs.setdefault("db_check", DB_OK)
    kwargs.setdefault("steps", ok_steps())
    kwargs.setdefault("metrics", {})
    return verdict.build_output(rec or record(), **kwargs)


def check(output: dict[str, Any], name: str) -> dict[str, Any]:
    return output["checks"][name]


def codes(output: dict[str, Any], key: str = "errors") -> list[str]:
    return [item["code"] for item in output[key]]


# --- Overall shape and accepted -------------------------------------------------------


def test_accepted_record_shape() -> None:
    rec = record()
    out = build(rec)
    assert out["status"] == "accepted"
    assert out["id"] == "spider_dev_0"
    assert out["role"] == "test" and out["source"] == "spider"
    assert list(out["checks"]) == list(verdict.CHECK_NAMES)
    assert all(c["status"] == "passed" for c in out["checks"].values())
    assert out["errors"] == [] and out["warnings"] == []
    assert out["record"] is rec
    for c in out["checks"].values():
        assert set(c) == {"status", "errors", "warnings", "duration_ms"}


def test_every_contract_code_has_an_effect() -> None:
    assert set(verdict.CODE_EFFECTS.values()) == {"rejected", "needs_review", "warning"}
    assert len(verdict.CODE_EFFECTS) == 24  # DATA_CONTRACT section 5


# --- Integrity ------------------------------------------------------------------------


def test_integrity_error_rejects() -> None:
    out = build(integrity_issues=[Issue("EMPTY_QUESTION", "Question is empty.", "error")])
    assert out["status"] == "rejected"
    assert check(out, "integrity")["status"] == "failed"
    assert codes(out) == ["EMPTY_QUESTION"]


def test_duplicate_id_rejects() -> None:
    out = build(duplicate=True)
    assert out["status"] == "rejected"
    assert codes(out) == ["DUPLICATE_ID"]


def test_integrity_failure_with_skipped_steps() -> None:
    skipped = {"status": "skipped"}
    steps = ok_steps(
        record_integrity={"name": "record_integrity", "status": "failed"},
        schema_analysis=skipped, query_syntax=skipped, question_sql_consistency=skipped,
        query_antipattern=skipped, query_execution=skipped,
    )
    out = build(integrity_issues=[Issue("MULTIPLE_STATEMENTS", "x", "error")], steps=steps)
    assert out["status"] == "rejected"
    assert check(out, "database")["status"] == "passed"  # our own database check ran
    for name in verdict.SQL_CHECKS:
        assert check(out, name)["status"] == "skipped"


# --- Impossible questions and databases -----------------------------------------------


def test_impossible_question_accepted_with_not_applicable_checks() -> None:
    out = build(record(is_impossible=True, sql=None), db_check=None, steps=None)
    assert out["status"] == "accepted"
    assert check(out, "integrity")["status"] == "passed"
    for name in verdict.CHECK_NAMES[1:]:
        assert check(out, name)["status"] == "not_applicable"


def test_impossible_has_sql_needs_review() -> None:
    issues = [Issue("IMPOSSIBLE_HAS_SQL", "x", "review")]
    out = build(record(is_impossible=True), integrity_issues=issues, db_check=None, steps=None)
    assert out["status"] == "needs_review"
    assert check(out, "integrity")["status"] == "review"
    assert codes(out) == ["IMPOSSIBLE_HAS_SQL"]


@pytest.mark.parametrize("code", ["DB_MISSING", "DB_EMPTY"])
def test_database_failure_rejects_and_skips(code: str) -> None:
    out = build(db_check=DbCheck(False, code, "msg", 0.5), steps=None)
    assert out["status"] == "rejected"
    assert check(out, "database")["status"] == "failed"
    assert codes(out) == [code]
    for name in verdict.SQL_CHECKS:
        assert check(out, name)["status"] == "skipped"


def test_no_usable_db_id_skips_everything_after_integrity() -> None:
    out = build(integrity_issues=[Issue("MISSING_FIELD", "x", "error")], db_check=None, steps=None)
    assert out["status"] == "rejected"
    assert {check(out, n)["status"] for n in verdict.CHECK_NAMES[1:]} == {"skipped"}


@pytest.mark.parametrize("status", ["warns", "errors"])
def test_schema_issue_is_warning(status: str) -> None:
    out = build(steps=ok_steps(schema_analysis={"status": status}), metrics={"schema_validation": metric(status)})
    assert out["status"] == "accepted"
    assert check(out, "database")["status"] == "warning"
    assert codes(out, "warnings") == ["SCHEMA_DATABASE_ISSUE"]


def test_database_duration_adds_schema_time() -> None:
    out = build(metrics={"schema_validation": metric(duration_ms=4.0)})
    assert check(out, "database")["duration_ms"] == 5.0


# --- SQL parse ------------------------------------------------------------------------


def test_sql_parse_error_rejects() -> None:
    steps = ok_steps(query_syntax={"status": "failed"}, query_execution={"status": "skipped"})
    out = build(steps=steps, metrics={"query_syntax": metric("failed", err="Invalid expression")})
    assert out["status"] == "rejected"
    assert out["errors"] == [{"code": "SQL_PARSE_ERROR", "message": "Invalid expression"}]
    assert check(out, "execution")["status"] == "skipped"


# --- Execution ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "code", "expected"),
    [
        ("missing_table", "UNKNOWN_TABLE", "rejected"),
        ("missing_column", "UNKNOWN_COLUMN", "rejected"),
        ("ambiguous_column", "AMBIGUOUS_COLUMN", "rejected"),
        ("syntax_error", "SQL_PARSE_ERROR", "rejected"),
        ("mode_rejected", "UNSUPPORTED_SQL_STATEMENT", "rejected"),
        ("blocked", "UNSUPPORTED_SQL_STATEMENT", "rejected"),
        ("db_unavailable", "DB_MISSING", "rejected"),
        ("type_error", "EXECUTION_ERROR", "rejected"),
        ("timeout", "EXECUTION_TIMEOUT", "needs_review"),
    ],
)
def test_execution_failure_kinds(kind: str, code: str, expected: str) -> None:
    raw = "Execution error: (sqlite3.OperationalError) no such column: nme\n[SQL: SELECT nme FROM people]"
    out = build(
        steps=ok_steps(query_execution={"status": "failed"}),
        metrics={"query_execution": metric("failed", stats={"errors": [{"kind": kind, "message": raw}]})},
    )
    assert out["status"] == expected
    assert codes(out) == [code]
    message = out["errors"][0]["message"]
    assert "no such column: nme" in message
    assert "[SQL" not in message and "OperationalError" not in message


def test_empty_result_is_warning() -> None:
    out = build(steps=ok_steps(query_execution={"status": "ok", "row_count": 0, "determinism": "DETERMINISTIC"}))
    assert out["status"] == "accepted"
    assert check(out, "execution")["status"] == "warning"
    assert codes(out, "warnings") == ["EMPTY_RESULT"]


def test_nondeterministic_result_is_warning() -> None:
    out = build(steps=ok_steps(query_execution={"status": "ok", "row_count": 1, "determinism": "SET_AMBIGUOUS"}))
    assert out["status"] == "accepted"
    assert codes(out, "warnings") == ["NONDETERMINISTIC_RESULT"]


# --- Antipattern ----------------------------------------------------------------------


def test_antipattern_defect_needs_review() -> None:
    patterns = [
        {"pattern": "null_comparison_equals", "severity": "critical", "status": "defect", "message": "Use IS NULL."},
        {"pattern": "select_star", "severity": "low", "status": "remark", "message": "SELECT * found."},
    ]
    out = build(
        steps=ok_steps(query_antipattern={"status": "warns", "defect_count": 1, "antipattern_count": 2}),
        metrics={"query_antipattern": metric("warns", features={"antipatterns": patterns})},
    )
    assert out["status"] == "needs_review"
    assert check(out, "antipattern")["status"] == "review"
    assert codes(out) == ["ANTIPATTERN_DEFECT"]
    assert codes(out, "warnings") == ["ANTIPATTERN_REMARK"]
    assert out["errors"][0]["message"].startswith("null_comparison_equals (critical)")


def test_antipattern_remark_only_is_warning() -> None:
    patterns = [{"pattern": "select_star", "severity": "low", "status": "remark", "message": "SELECT *"}]
    out = build(
        steps=ok_steps(query_antipattern={"status": "warns", "defect_count": 0, "antipattern_count": 1}),
        metrics={"query_antipattern": metric("warns", features={"antipatterns": patterns})},
    )
    assert out["status"] == "accepted"
    assert codes(out, "warnings") == ["ANTIPATTERN_REMARK"]


def test_antipattern_counts_used_without_metrics() -> None:
    out = build(steps=ok_steps(query_antipattern={"status": "warns", "defect_count": 2}))
    assert codes(out) == ["ANTIPATTERN_DEFECT"]


SCALAR = {"pattern": "scalar_subquery_cardinality", "severity": "high", "status": "defect", "message": "2 rows?"}
NULL_EQ = {"pattern": "null_comparison_equals", "severity": "critical", "status": "defect", "message": "Use IS NULL."}


def antipattern_build(patterns: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
    return build(
        steps=ok_steps(query_antipattern={"status": "warns", "defect_count": len(patterns)}),
        metrics={"query_antipattern": metric("warns", features={"antipatterns": patterns})},
        **kwargs,
    )


def test_antipattern_listed_defect_becomes_warning() -> None:
    out = antipattern_build([SCALAR], antipattern_warning_patterns=["scalar_subquery_cardinality"])
    assert out["status"] == "accepted"
    assert check(out, "antipattern")["status"] == "warning"
    assert codes(out) == []
    assert codes(out, "warnings") == ["ANTIPATTERN_REMARK"]
    assert out["warnings"][0]["message"].startswith("scalar_subquery_cardinality (high)")
    assert "lowered to warning" in out["warnings"][0]["message"]


def test_antipattern_unlisted_defect_still_needs_review() -> None:
    out = antipattern_build([SCALAR, NULL_EQ], antipattern_warning_patterns=["scalar_subquery_cardinality"])
    assert out["status"] == "needs_review"
    assert codes(out) == ["ANTIPATTERN_DEFECT"]
    assert out["errors"][0]["message"].startswith("null_comparison_equals")
    assert codes(out, "warnings") == ["ANTIPATTERN_REMARK"]


def test_antipattern_defect_without_list_needs_review() -> None:
    out = antipattern_build([SCALAR])
    assert out["status"] == "needs_review"
    assert codes(out) == ["ANTIPATTERN_DEFECT"]


def test_antipattern_count_fallback_ignores_list() -> None:
    out = build(
        steps=ok_steps(query_antipattern={"status": "warns", "defect_count": 1}),
        antipattern_warning_patterns=["scalar_subquery_cardinality"],
    )
    assert codes(out) == ["ANTIPATTERN_DEFECT"]  # pattern names unknown without metrics


def test_antipattern_unparseable_is_inconclusive() -> None:
    out = build(steps=ok_steps(query_antipattern={"status": "failed"}, query_execution={"status": "skipped"}))
    assert out["status"] == "needs_review"
    assert codes(out) == ["CHECK_INCONCLUSIVE"]


# --- Consistency ----------------------------------------------------------------------


def test_consistency_contradiction_needs_review() -> None:
    findings = [{"rule_id": "comparison_boundary_alignment", "status": "CONTRADICTED",
                 "reason_code": "BOUNDARY", "message": "question says more than 50, SQL uses 30"}]
    out = build(
        steps=ok_steps(question_sql_consistency={"status": "warns", "contradicted_count": 1, "unresolved_count": 0}),
        metrics={"question_sql_consistency": metric("warns", features={"findings": findings})},
    )
    assert out["status"] == "needs_review"
    assert check(out, "consistency")["status"] == "review"
    assert codes(out) == ["CONSISTENCY_CONTRADICTION"]


def test_consistency_unresolved_is_warning() -> None:
    findings = [{"rule_id": "literal_alignment", "status": "UNRESOLVED", "reason_code": "SQL_LITERAL_UNLICENSED",
                 "message": "SQL literal 'Spain' has no auditable source."}]
    out = build(
        steps=ok_steps(question_sql_consistency={"status": "ok", "contradicted_count": 0, "unresolved_count": 1}),
        metrics={"question_sql_consistency": metric(features={"findings": findings})},
    )
    assert out["status"] == "accepted"
    assert codes(out, "warnings") == ["CONSISTENCY_UNRESOLVED"]
    assert "Spain" in out["warnings"][0]["message"]


def test_consistency_errors_inconclusive() -> None:
    out = build(
        steps=ok_steps(question_sql_consistency={"status": "errors"}),
        metrics={"question_sql_consistency": metric("errors", err="Consistency detection error: boom")},
    )
    assert out["status"] == "needs_review"
    assert codes(out) == ["CHECK_INCONCLUSIVE"]
    assert "boom" in out["errors"][0]["message"]


def test_consistency_skipped_without_failure() -> None:
    out = build(steps=ok_steps(question_sql_consistency={"status": "skipped"}))
    assert out["status"] == "accepted"
    assert check(out, "consistency")["status"] == "skipped"


# --- Precedence and analyst corrections -----------------------------------------------


def test_rejected_beats_needs_review() -> None:
    out = build(
        integrity_issues=[Issue("EMPTY_QUESTION", "x", "error")],
        steps=ok_steps(question_sql_consistency={"status": "warns", "contradicted_count": 1}),
    )
    assert out["status"] == "rejected"
    assert set(codes(out)) == {"EMPTY_QUESTION", "CONSISTENCY_CONTRADICTION"}


def test_analyst_correction_rejected_becomes_needs_review() -> None:
    out = build(record(source="analyst_correction"), integrity_issues=[Issue("EMPTY_QUESTION", "x", "error")])
    assert out["status"] == "needs_review"
    assert check(out, "integrity")["status"] == "failed"  # check results stay as found


def test_analyst_correction_accepted_unchanged() -> None:
    assert build(record(source="analyst_correction"))["status"] == "accepted"


def test_non_dict_record() -> None:
    out = verdict.build_output(
        "garbage",
        integrity_issues=[Issue("INVALID_FIELD_TYPE", "Record must be an object", "error")],
        integrity_ms=0.0,
        duplicate=False,
    )
    assert out["status"] == "rejected"
    assert out["id"] is None and out["record"] == "garbage"
