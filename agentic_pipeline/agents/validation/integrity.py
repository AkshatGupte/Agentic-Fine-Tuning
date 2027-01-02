"""Record integrity checks for the Validation Agent (DATA_CONTRACT section 5, check ``integrity``).

``check_record`` is a pure function over one input record. ``find_duplicate_ids``
works on a whole batch, because duplicates cannot be seen one item at a time;
the verdict step attaches ``DUPLICATE_ID`` to every record it returns.

``RecordIntegrityAnalyzer`` wraps ``check_record`` as a plugin of the Text2SQL
Dataset Analyzer. Placed first in the analyzer chain, it marks its step
``failed`` when an error-severity issue is found, so the analyzer skips the
later SQL checks for that item. Import this module before calling
``run_pipeline`` so the plugin is registered.

Impossible questions are not sent to the analyzer; the runner calls
``check_record`` for them directly.

Example:
    from agentic_pipeline.agents.validation.integrity import check_record
    issues = check_record({"id": "x", "question": "", "sql": "SELECT 1", ...})
"""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import asdict, dataclass
from typing import Any, Iterable, Iterator, Literal

from text2sql_pipeline.core.models import DataItem
from text2sql_pipeline.core.utils import has_previous_failure
from text2sql_pipeline.pipeline.registry import register_analyzer

from common.sql.executor import _is_allowed_query, _split_statements

Severity = Literal["error", "review"]

# Field -> allowed Python types (DATA_CONTRACT section 1). ``original`` may be any value.
FIELD_TYPES: dict[str, tuple[type, ...]] = {
    "id": (str,),
    "question": (str,),
    "sql": (str, type(None)),
    "db_id": (str,),
    "is_impossible": (bool,),
    "role": (str,),
    "source": (str,),
    "split": (str,),
    "original": (object,),
}
REQUIRED_FIELDS: tuple[str, ...] = tuple(FIELD_TYPES)
# Fields the analyzer item carries; ``original`` is rejoined by row index, not sent.
ANALYZER_REQUIRED_FIELDS: tuple[str, ...] = tuple(f for f in REQUIRED_FIELDS if f != "original")
FIELD_VALUES: dict[str, tuple[str, ...]] = {
    "role": ("train", "test"),
    "source": ("spider", "ehrsql", "analyst_correction", "generated"),
}


@dataclass(frozen=True)
class Issue:
    """One integrity finding. ``error`` leads to rejected, ``review`` to needs_review."""

    code: str
    message: str
    severity: Severity

    def to_dict(self) -> dict[str, str]:
        """Return the issue as a plain dict (for JSON output and analyzer annotations)."""
        return asdict(self)


def _type_name(value: Any) -> str:
    return "null" if value is None else type(value).__name__


def _field_issues(record: dict[str, Any], required: Iterable[str]) -> tuple[list[Issue], set[str]]:
    """Return missing/invalid field issues and the names of fields that are present and valid."""
    issues: list[Issue] = []
    valid: set[str] = set()
    for field in required:
        if field not in record:
            issues.append(Issue("MISSING_FIELD", f"Required field {field!r} is missing.", "error"))
            continue
        value = record[field]
        allowed = FIELD_TYPES[field]
        # bool is a subclass of int; only is_impossible may be a bool, and it must be one exactly.
        if not isinstance(value, allowed) or (field != "is_impossible" and isinstance(value, bool)):
            expected = " or ".join("null" if t is type(None) else t.__name__ for t in allowed)
            issues.append(
                Issue("INVALID_FIELD_TYPE", f"Field {field!r} must be {expected}, got {_type_name(value)}.", "error")
            )
            continue
        if field in FIELD_VALUES and value not in FIELD_VALUES[field]:
            issues.append(
                Issue(
                    "INVALID_FIELD_TYPE",
                    f"Field {field!r} must be one of {list(FIELD_VALUES[field])}, got {value!r}.",
                    "error",
                )
            )
            continue
        valid.add(field)
    return issues, valid


def _sql_issues(sql: str) -> list[Issue]:
    """Return multi-statement and non-SELECT/WITH issues, using the harness SQL splitter."""
    statements = _split_statements(sql)
    issues: list[Issue] = []
    if len(statements) > 1:
        issues.append(
            Issue("MULTIPLE_STATEMENTS", f"SQL contains {len(statements)} statements; exactly one is allowed.", "error")
        )
    if any(not _is_allowed_query(statement) for statement in statements):
        issues.append(
            Issue("UNSUPPORTED_SQL_STATEMENT", "Only SELECT or WITH statements are allowed.", "error")
        )
    return issues


def check_record(record: Any, required: Iterable[str] = REQUIRED_FIELDS) -> list[Issue]:
    """Check one input record and return its integrity issues (empty list if none).

    Codes: MISSING_FIELD, INVALID_FIELD_TYPE, EMPTY_QUESTION,
    ANSWERABLE_MISSING_SQL, IMPOSSIBLE_HAS_SQL (review), MULTIPLE_STATEMENTS,
    UNSUPPORTED_SQL_STATEMENT. DUPLICATE_ID needs the whole batch: see
    ``find_duplicate_ids``. Never raises on malformed input.
    """
    if not isinstance(record, dict):
        return [Issue("INVALID_FIELD_TYPE", f"Record must be an object, got {_type_name(record)}.", "error")]

    issues, valid = _field_issues(record, required)

    if "question" in valid and not record["question"].strip():
        issues.append(Issue("EMPTY_QUESTION", "Question is empty.", "error"))

    if "is_impossible" in valid and "sql" in valid:
        sql = record["sql"]
        has_sql = sql is not None and bool(sql.strip())
        if record["is_impossible"]:
            if has_sql:
                issues.append(
                    Issue("IMPOSSIBLE_HAS_SQL", "Question is marked impossible but has reference SQL.", "review")
                )
        elif not has_sql:
            issues.append(Issue("ANSWERABLE_MISSING_SQL", "Answerable question has no reference SQL.", "error"))
        else:
            issues.extend(_sql_issues(sql))
    return issues


def has_errors(issues: Iterable[Issue]) -> bool:
    """Return whether any issue has error severity (the record would be rejected)."""
    return any(issue.severity == "error" for issue in issues)


def find_duplicate_ids(records: Iterable[Any]) -> set[str]:
    """Return the string IDs that occur more than once in a batch of input records."""
    counts = Counter(
        record["id"] for record in records if isinstance(record, dict) and isinstance(record.get("id"), str)
    )
    return {record_id for record_id, count in counts.items() if count > 1}


# --------------------------------------------------------------------------------------
# Analyzer plugin
# --------------------------------------------------------------------------------------

STEP_NAME = "record_integrity"
# Metadata keys written by the runner; ``record_id`` holds the contract ID
# (the analyzer item ``id`` is the row index used as join key).
_METADATA_FIELDS: tuple[str, ...] = ("is_impossible", "role", "source", "split")


def record_from_item(item: DataItem) -> dict[str, Any]:
    """Rebuild the contract fields of an input record from an analyzer item.

    Note: the analyzer's ``alias_mapper`` stores ``question``, ``sql`` and ``db_id``
    as strings (and a missing question/SQL as ``""``), so type errors in those
    fields are only fully visible when ``check_record`` runs on the input record.
    """
    metadata = item.metadata or {}
    record: dict[str, Any] = {
        "id": metadata.get("record_id", item.id),
        "question": item.question,
        "sql": item.sql,
        "db_id": item.dbId,
    }
    for field in _METADATA_FIELDS:
        if field in metadata:
            record[field] = metadata[field]
    return record


@register_analyzer(STEP_NAME)
class RecordIntegrityAnalyzer:
    """Analyzer plugin: record integrity, placed first so failures skip later SQL checks.

    Appends ``{"name": "record_integrity", "status": ok|warns|failed|skipped,
    "issues": [...], "duration_ms": float}`` to ``metadata.analysisSteps``.
    """

    name = STEP_NAME

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled

    def analyze(self, items: Iterable[DataItem], sink: Any, dataset_id: str) -> Iterator[DataItem]:
        """Check each item and annotate it; ``sink`` is not used (issues live in the annotation)."""
        for item in items:
            if not self.enabled:
                yield item
                continue
            item.metadata = item.metadata or {}
            steps = item.metadata.setdefault("analysisSteps", [])
            if has_previous_failure(item.metadata):
                steps.append({"name": STEP_NAME, "status": "skipped", "reason": "previous analyzer failed"})
                yield item
                continue
            started = time.perf_counter()
            issues = check_record(record_from_item(item), required=ANALYZER_REQUIRED_FIELDS)
            duration_ms = round((time.perf_counter() - started) * 1000, 3)
            if has_errors(issues):
                status = "failed"
            elif issues:
                status = "warns"
            else:
                status = "ok"
            steps.append(
                {
                    "name": STEP_NAME,
                    "status": status,
                    "issues": [issue.to_dict() for issue in issues],
                    "duration_ms": duration_ms,
                }
            )
            yield item
