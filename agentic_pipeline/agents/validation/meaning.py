"""Version 2 checks: does the SQL mean what the question asks? (docs/V2_SPEC.md)

- ``replace_ranges``: EHRSQL's names for normal ranges (``systolic_bp_lower``) become numbers, as in
  its official rewrite. Only the copy that is checked changes, never the record.
- ``result_check``: no rows or only NULL gives ``EMPTY_RESULT_REVIEW``.
- ``RoundTrip``: a local model wrote SQL from the question alone (``run_round_trip.py``). If no attempt
  has the same answer and the same conditions, the pair gets ``ROUND_TRIP_NO_MATCH``.

These checks never reject a pair; a person decides. They are off in version 1 (``validation.yaml``).

Example:
    RoundTrip({"pair_1": ["```sql\\nSELECT ...\\n```"]}).check("pair_1", sql, db_path)["matches"]  # 0 to 3
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Mapping, Sequence

from agentic_pipeline.agents.data_generation.round_trip import matches, run_attempts
from agentic_pipeline.agents.validation.verdict import finding, make_check
from common.sql.executor import Result, run_sql
from finetuning.harness.ehrsql_rewrite import _replace_vital_ranges, rewrite_ehrsql_sql

TIMEOUT_S = 10.0  # project protocol


def uses_ehrsql_sql(record: Mapping[str, Any]) -> bool:
    """Return whether the record's SQL follows EHRSQL's conventions; only Spider's does not."""
    return record.get("source") != "spider"


def replace_ranges(sql: str) -> str:
    """Replace EHRSQL's normal-range names with their numbers; other SQL comes back unchanged."""
    return _replace_vital_ranges(sql)


def _elapsed(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 3)


def result_check(sql: str, db_path: Path, ehrsql: bool, ranges_replaced: bool = False) -> dict[str, Any]:
    """Run the SQL (after EHRSQL's rewrite) and flag a result without any value."""
    started = time.perf_counter()
    try:
        result = run_sql(db_path, rewrite_ehrsql_sql(sql) if ehrsql else sql, TIMEOUT_S)
    except ValueError:
        result = Result(False, None, "invalid_text", "SQLite cannot accept this text.")
    findings = []
    if ranges_replaced:
        findings.append(finding("NORMAL_RANGES_REPLACED", "Normal-range names were replaced by numbers for the checks."))
    if not result.ok:
        code = "EXECUTION_TIMEOUT" if result.error_type == "timeout" else "CHECK_INCONCLUSIVE"
        findings.append(finding(code, f"The SQL did not run after the rewrite: {result.error_type}."))
    elif all(value is None for row in result.rows or [] for value in row):
        findings.append(finding("EMPTY_RESULT_REVIEW", "The result has no rows or only NULL."))
    return make_check(findings, _elapsed(started))


class RoundTrip:
    """Compare each record's SQL with the SQL that the model wrote from the question alone."""

    def __init__(self, replies: Mapping[str, Sequence[str]]) -> None:
        self.replies = replies
        self._runs: dict[tuple[Path, tuple[str, ...]], list[Result | None]] = {}

    def check(self, record_id: str, sql: str, db_path: Path) -> dict[str, Any]:
        """Return the check, with the number of matching attempts in ``matches``."""
        started = time.perf_counter()
        replies = tuple(replace_ranges(reply) for reply in self.replies.get(record_id) or ())
        if not replies:
            return {**make_check([finding("CHECK_INCONCLUSIVE", "No round-trip attempts for this record.")]), "matches": None}
        key = (db_path, replies)
        if key not in self._runs:  # one question can belong to many records
            self._runs[key] = run_attempts(replies, db_path, TIMEOUT_S)
        count = matches(sql, replies, self._runs[key], db_path, TIMEOUT_S)["matches"]
        findings = [] if count else [finding(
            "ROUND_TRIP_NO_MATCH", "No attempt from the question alone gave the same answer and conditions.")]
        return {**make_check(findings, _elapsed(started)), "matches": count}
