"""Turn check results into Validation Agent output records (DATA_CONTRACT sections 2, 3, 5).

Pure functions, no analyzer imports. ``build_output`` takes one input record,
its integrity issues, its database check, and the analyzer's annotation steps
and metric lines for it, and returns the output record with six checks:
integrity, database, sql_parse, antipattern, consistency, execution.

Rules:
- A check is ``failed`` when it has a code whose effect is ``rejected``,
  ``review`` when it has a ``needs_review`` code, ``warning`` when it has only
  warnings, else ``passed``; or ``skipped`` / ``not_applicable``.
- Record status precedence: rejected > needs_review > accepted.
- ``source: analyst_correction``: a would-be ``rejected`` becomes ``needs_review``.
- Antipattern defects whose pattern is listed in ``antipattern_warning_patterns``
  (``runner`` section of validation.yaml) are reported as ``ANTIPATTERN_REMARK``
  warnings instead of ``ANTIPATTERN_DEFECT`` (decision 2026-12-08, docs/LOG.md).
- Review codes are listed under ``errors`` (they are problems a person must
  look at); only warning codes go under ``warnings``.

Example:
    output = build_output(record, integrity_issues=[], integrity_ms=0.1,
                          duplicate=False, db_check=DbCheck(True, None, None, 2.0),
                          steps={...}, metrics={...})
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Literal

from agentic_pipeline.agents.validation.integrity import Issue

Effect = Literal["rejected", "needs_review", "warning"]

CHECK_NAMES: tuple[str, ...] = ("integrity", "database", "sql_parse", "antipattern", "consistency", "execution")
SQL_CHECKS: tuple[str, ...] = ("sql_parse", "antipattern", "consistency", "execution")

# DATA_CONTRACT section 5.
CODE_EFFECTS: dict[str, Effect] = {
    "MISSING_FIELD": "rejected",
    "INVALID_FIELD_TYPE": "rejected",
    "EMPTY_QUESTION": "rejected",
    "DUPLICATE_ID": "rejected",
    "ANSWERABLE_MISSING_SQL": "rejected",
    "IMPOSSIBLE_HAS_SQL": "needs_review",
    "MULTIPLE_STATEMENTS": "rejected",
    "UNSUPPORTED_SQL_STATEMENT": "rejected",
    "DB_MISSING": "rejected",
    "DB_EMPTY": "rejected",
    "SQL_PARSE_ERROR": "rejected",
    "UNKNOWN_TABLE": "rejected",
    "UNKNOWN_COLUMN": "rejected",
    "AMBIGUOUS_COLUMN": "rejected",
    "EXECUTION_ERROR": "rejected",
    "EXECUTION_TIMEOUT": "needs_review",
    "ANTIPATTERN_DEFECT": "needs_review",
    "CONSISTENCY_CONTRADICTION": "needs_review",
    "CHECK_INCONCLUSIVE": "needs_review",
    "EMPTY_RESULT_REVIEW": "needs_review",   # version 2
    "ROUND_TRIP_NO_MATCH": "needs_review",   # version 2
    "NORMAL_RANGES_REPLACED": "warning",     # version 2
    "EMPTY_RESULT": "warning",
    "NONDETERMINISTIC_RESULT": "warning",
    "ANTIPATTERN_REMARK": "warning",
    "CONSISTENCY_UNRESOLVED": "warning",
    "SCHEMA_DATABASE_ISSUE": "warning",
}

# Analyzer execution error kind -> contract code (VALIDATION_HANDOFF section 6).
EXECUTION_KIND_CODES: dict[str, str] = {
    "missing_table": "UNKNOWN_TABLE",
    "missing_column": "UNKNOWN_COLUMN",
    "ambiguous_column": "AMBIGUOUS_COLUMN",
    "syntax_error": "SQL_PARSE_ERROR",
    "timeout": "EXECUTION_TIMEOUT",
    "mode_rejected": "UNSUPPORTED_SQL_STATEMENT",
    "blocked": "UNSUPPORTED_SQL_STATEMENT",
    "db_unavailable": "DB_MISSING",
}

# Analyzer step name and metrics file stem per contract check.
ANALYZER_STEPS: dict[str, str] = {
    "database": "schema_analysis",
    "sql_parse": "query_syntax",
    "antipattern": "query_antipattern",
    "consistency": "question_sql_consistency",
    "execution": "query_execution",
}
METRIC_FILES: dict[str, str] = {
    "database": "schema_validation",
    "sql_parse": "query_syntax",
    "antipattern": "query_antipattern",
    "consistency": "question_sql_consistency",
    "execution": "query_execution",
}


@dataclass(frozen=True)
class DbCheck:
    """Result of the runner's own database check for one ``db_id``.

    ``duration_ms`` is database-level: every record of that database shows it.
    """

    ok: bool
    code: str | None
    message: str | None
    duration_ms: float


def finding(code: str, message: str) -> dict[str, str]:
    """Return one error or warning entry."""
    return {"code": code, "message": message}


def make_check(
    findings: Iterable[dict[str, str]] = (),
    duration_ms: float | None = 0.0,
    status: str | None = None,
) -> dict[str, Any]:
    """Build one check: split findings into errors/warnings and derive its status."""
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    for item in findings:
        (warnings if CODE_EFFECTS[item["code"]] == "warning" else errors).append(item)
    if status is None:
        effects = {CODE_EFFECTS[item["code"]] for item in errors}
        if "rejected" in effects:
            status = "failed"
        elif "needs_review" in effects:
            status = "review"
        elif warnings:
            status = "warning"
        else:
            status = "passed"
    return {"status": status, "errors": errors, "warnings": warnings, "duration_ms": duration_ms}


def clean_message(message: str | None) -> str:
    """Shorten analyzer error text to its first line, without SQLAlchemy wrappers."""
    if not message:
        return ""
    text = message.split("\n", 1)[0]
    for prefix in ("Execution error: ", "(sqlite3.OperationalError) ", "(sqlite3.DatabaseError) "):
        text = text.removeprefix(prefix)
    return text.strip()


def _duration(metric: dict[str, Any] | None) -> float | None:
    return None if metric is None else metric.get("duration_ms")


def _inconclusive(name: str, step: dict[str, Any], metric: dict[str, Any] | None) -> dict[str, Any]:
    detail = clean_message((metric or {}).get("err")) or f"analyzer step status {step.get('status')!r}"
    return make_check([finding("CHECK_INCONCLUSIVE", f"{name} check did not complete: {detail}")], _duration(metric))


# --- Per-check mapping ----------------------------------------------------------------


def integrity_check(issues: Iterable[Issue], duplicate: bool, duration_ms: float) -> dict[str, Any]:
    """Integrity check from ``check_record`` issues plus the batch-level duplicate flag."""
    findings = [finding(issue.code, issue.message) for issue in issues]
    if duplicate:
        findings.append(finding("DUPLICATE_ID", "Record ID occurs more than once in this run."))
    return make_check(findings, duration_ms)


def database_check(db_check: DbCheck, step: dict[str, Any] | None, metric: dict[str, Any] | None) -> dict[str, Any]:
    """Database check: our existence/emptiness check, then the analyzer's schema analysis."""
    if not db_check.ok:
        return make_check([finding(db_check.code or "DB_MISSING", db_check.message or "")], db_check.duration_ms)
    duration = db_check.duration_ms + (_duration(metric) or 0.0)
    status = (step or {}).get("status")
    if status in ("warns", "errors"):
        warnings = (metric or {}).get("stats", {}).get("warnings") or []
        detail = clean_message((metric or {}).get("err")) or "; ".join(str(w) for w in warnings[:3])
        return make_check(
            [finding("SCHEMA_DATABASE_ISSUE", f"Schema analysis {status}: {detail}".rstrip(": "))], duration
        )
    if status == "failed":
        return _inconclusive("database", step or {}, metric)
    return make_check([], duration)  # ok, skipped by an earlier failure, or analyzer step disabled


def sql_parse_check(step: dict[str, Any] | None, metric: dict[str, Any] | None) -> dict[str, Any]:
    """SQL parse check from the analyzer's ``query_syntax`` step."""
    status = (step or {}).get("status")
    if status is None or status == "skipped":
        return make_check(duration_ms=_duration(metric), status="skipped")
    if status == "failed":
        message = clean_message((metric or {}).get("err")) or "SQL could not be parsed."
        return make_check([finding("SQL_PARSE_ERROR", message)], _duration(metric))
    if status == "ok":
        return make_check([], _duration(metric))
    return _inconclusive("sql_parse", step or {}, metric)


def antipattern_check(
    step: dict[str, Any] | None,
    metric: dict[str, Any] | None,
    warning_patterns: Iterable[str] = (),
) -> dict[str, Any]:
    """Antipattern check: defects need review, remarks are warnings.

    A defect whose pattern name is in ``warning_patterns`` becomes a remark
    (warning); its message says so. Without metrics the pattern names are
    unknown, so the step-count fallback still reports a defect.
    """
    lowered = set(warning_patterns)
    status = (step or {}).get("status")
    if status is None or status == "skipped":
        return make_check(duration_ms=_duration(metric), status="skipped")
    if status == "ok":
        return make_check([], _duration(metric))
    if status != "warns":  # "failed" (unparseable for the antipattern parser) or "errors"
        return _inconclusive("antipattern", step or {}, metric)
    patterns = ((metric or {}).get("features") or {}).get("antipatterns") or []
    findings = []
    for pattern in patterns:
        message = f"{pattern.get('pattern')} ({pattern.get('severity')}): {pattern.get('message', '')}"
        if pattern.get("status") != "defect":
            code = "ANTIPATTERN_REMARK"
        elif pattern.get("pattern") in lowered:
            code = "ANTIPATTERN_REMARK"
            message += " [defect lowered to warning by antipattern_warning_patterns]"
        else:
            code = "ANTIPATTERN_DEFECT"
        findings.append(finding(code, message))
    if not findings:  # Metrics unavailable: fall back to the step counts.
        if (step or {}).get("defect_count"):
            findings.append(finding("ANTIPATTERN_DEFECT", f"{step['defect_count']} antipattern defect(s)."))
        else:
            findings.append(finding("ANTIPATTERN_REMARK", "Antipattern remark(s) found."))
    return make_check(findings, _duration(metric))


def consistency_check(step: dict[str, Any] | None, metric: dict[str, Any] | None) -> dict[str, Any]:
    """Question-SQL consistency: contradictions need review, unresolved findings are warnings."""
    status = (step or {}).get("status")
    if status is None or status == "skipped":
        return make_check(duration_ms=_duration(metric), status="skipped")
    if status == "errors":
        return _inconclusive("consistency", step or {}, metric)
    findings_raw = ((metric or {}).get("features") or {}).get("findings") or []
    findings = []
    for item in findings_raw:
        label = f"{item.get('rule_id')}/{item.get('reason_code')}: {item.get('message', '')}"
        if item.get("status") == "CONTRADICTED":
            findings.append(finding("CONSISTENCY_CONTRADICTION", label))
        elif item.get("status") == "UNRESOLVED":
            findings.append(finding("CONSISTENCY_UNRESOLVED", label))
    codes = {f["code"] for f in findings}
    step = step or {}
    if step.get("contradicted_count") and "CONSISTENCY_CONTRADICTION" not in codes:
        findings.append(finding("CONSISTENCY_CONTRADICTION", f"{step['contradicted_count']} contradiction(s)."))
    if step.get("unresolved_count") and "CONSISTENCY_UNRESOLVED" not in codes:
        findings.append(finding("CONSISTENCY_UNRESOLVED", f"{step['unresolved_count']} unresolved finding(s)."))
    return make_check(findings, _duration(metric))


def execution_check(step: dict[str, Any] | None, metric: dict[str, Any] | None) -> dict[str, Any]:
    """Execution check: failure kinds map to codes; empty or tied results are warnings."""
    status = (step or {}).get("status")
    if status is None or status == "skipped":
        return make_check(duration_ms=_duration(metric), status="skipped")
    step = step or {}
    if status == "failed":
        errors = ((metric or {}).get("stats") or {}).get("errors") or [{}]
        kind = errors[0].get("kind")
        code = EXECUTION_KIND_CODES.get(kind or "", "EXECUTION_ERROR")
        message = clean_message(errors[0].get("message") or (metric or {}).get("err")) or "Execution failed."
        if code == "EXECUTION_ERROR" and kind:
            message = f"{kind}: {message}"
        return make_check([finding(code, message)], _duration(metric))
    if status != "ok":
        return _inconclusive("execution", step, metric)
    findings = []
    if step.get("row_count") == 0:
        findings.append(finding("EMPTY_RESULT", "Query returned no rows."))
    if step.get("determinism") == "SET_AMBIGUOUS":
        findings.append(finding("NONDETERMINISTIC_RESULT", "Ties at the LIMIT cut: the returned rows are not unique."))
    return make_check(findings, _duration(metric))


# --- Record level ---------------------------------------------------------------------


def record_status(checks: dict[str, dict[str, Any]], source: Any) -> str:
    """Overall status: rejected > needs_review > accepted, then the analyst-correction rule."""
    statuses = {check["status"] for check in checks.values()}
    if "failed" in statuses:
        status = "rejected"
    elif "review" in statuses:
        status = "needs_review"
    else:
        status = "accepted"
    if status == "rejected" and source == "analyst_correction":
        status = "needs_review"
    return status


def build_output(
    record: Any,
    *,
    integrity_issues: Iterable[Issue],
    integrity_ms: float,
    duplicate: bool,
    db_check: DbCheck | None = None,
    steps: dict[str, dict[str, Any]] | None = None,
    metrics: dict[str, dict[str, Any]] | None = None,
    antipattern_warning_patterns: Iterable[str] = (),
    extra_checks: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build one output record (DATA_CONTRACT section 2).

    - Impossible question (``is_impossible`` is True): integrity only; the other
      checks are ``not_applicable``.
    - ``db_check`` None (no usable ``db_id``) or failed: later checks ``skipped``.
    - Otherwise ``steps`` (analyzer step name -> annotation) and ``metrics``
      (metrics file stem -> metric line; ``schema_validation`` is per database)
      give the database and SQL checks.
    - ``antipattern_warning_patterns``: antipattern defects reported as warnings.
    - ``extra_checks``: the version 2 checks (``meaning.py``); None in version 1.
    """
    fields = record if isinstance(record, dict) else {}
    checks: dict[str, dict[str, Any]] = {"integrity": integrity_check(integrity_issues, duplicate, integrity_ms)}

    if fields.get("is_impossible") is True:
        for name in CHECK_NAMES[1:]:
            checks[name] = make_check(duration_ms=None, status="not_applicable")
    elif db_check is None:
        for name in CHECK_NAMES[1:]:
            checks[name] = make_check(duration_ms=None, status="skipped")
    else:
        steps = steps or {}
        metrics = metrics or {}
        checks["database"] = database_check(
            db_check, steps.get(ANALYZER_STEPS["database"]), metrics.get(METRIC_FILES["database"])
        )
        if not db_check.ok:
            for name in SQL_CHECKS:
                checks[name] = make_check(duration_ms=None, status="skipped")
        else:
            mapper = {
                "sql_parse": sql_parse_check,
                "antipattern": lambda step, metric: antipattern_check(
                    step, metric, antipattern_warning_patterns
                ),
                "consistency": consistency_check,
                "execution": execution_check,
            }
            for name in SQL_CHECKS:
                checks[name] = mapper[name](steps.get(ANALYZER_STEPS[name]), metrics.get(METRIC_FILES[name]))

    checks.update(extra_checks or {})
    return {
        "id": fields.get("id"),
        "status": record_status(checks, fields.get("source")),
        "role": fields.get("role"),
        "source": fields.get("source"),
        "checks": checks,
        "errors": [error for check in checks.values() for error in check["errors"]],
        "warnings": [warning for check in checks.values() for warning in check["warnings"]],
        "record": record,
    }
