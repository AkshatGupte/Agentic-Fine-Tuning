"""Filter the SQL that the model wrote (docs/SPEC.md §3, step 3). No model is called here.

Checks, in order: a SQL block exists; it holds one SELECT; it runs in time after EHRSQL's rewrite;
it returns something other than nothing, NULL, 0 or a single 1; it has the requested number of columns; a query on two lists of
events names an event (SPEC §12); its masked pattern has not been kept before.
The SQL is first tidied into EHRSQL's layout. The stored SQL is the text before the rewrite, as in
EHRSQL's own training data.

Example:
    kept, dropped = filter_sqls(items, db_path, timeout_s=10, training_patterns=styles.patterns)
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any, Collection, Iterable, Mapping, Sequence

from sqlglot import exp, parse_one
from sqlglot.errors import SqlglotError, TokenError

from agentic_pipeline.agents.validation.leakage import SqlKey, sql_keys
from common.sql.executor import run_sql
from finetuning.harness.ehrsql_rewrite import rewrite_ehrsql_sql

STEP = "sql_filter"
# Columns with the names of diagnoses, procedures, lab tests, items and drugs.
EVENT_NAMES = frozenset({"short_title", "long_title", "label", "drug"})
# A block holds no other code mark, so a doubled opening mark ("```sql ... ```sql") starts at the second.
_SQL_BLOCK = re.compile(r"```sql\b((?:(?!```).)*)```(?!sql\b)", re.DOTALL | re.IGNORECASE)

# Quoted text comes first, so spaces and comment marks inside quotes are left alone.
_TIDY = re.compile(r"""('(?:[^']|'')*'|"(?:[^"]|"")*"|`[^`]*`)|(?:--[^\n]*|/\*.*?\*/|\s)+""", re.DOTALL)


def tidy_sql(sql: str) -> str:
    """Return the SQL in EHRSQL's layout: lowercase, one line, no comments or final semicolon.

    Lowercasing changes no answer: EHRSQL's rewrite lowercases every query before it runs.
    """
    text = _TIDY.sub(lambda match: match.group(1) or " ", sql)
    return text.strip().rstrip("; ").lower()


def extract_sql(reply: str) -> str | None:
    """Return the last ``sql`` code block of a reply, tidied, or None if it is missing, cut off or empty."""
    blocks = _SQL_BLOCK.findall(reply)
    return (tidy_sql(blocks[-1]) or None) if blocks else None


def is_blank_result(rows: Sequence[Sequence[object]]) -> bool:
    """Return whether a result has no rows, or only NULL and 0."""
    return all(value is None or value == 0 for row in rows for value in row)


def is_only_one(rows: Sequence[Sequence[object]]) -> bool:
    """Return whether the whole result is the single number 1, which unrelated queries often share."""
    return len(rows) == 1 and len(rows[0]) == 1 and rows[0][0] == 1


def unusable_result(rows: Sequence[Sequence[object]]) -> str | None:
    """Return why the round-trip check could not judge a query with this result, or None."""
    if is_blank_result(rows):
        return "blank_result"
    return "result_is_one" if is_only_one(rows) else None


def lacks_named_event(sql: str) -> bool:
    """Return whether the SQL joins two lists of events and neither names an event.

    EHRSQL asks "which drugs follow diagnosis X?"; the model copies that shape and leaves out X.
    """
    try:
        tree = parse_one(sql, read="sqlite")
    except SqlglotError:
        return False
    for select in tree.find_all(exp.Select):
        # sqlglot names the FROM part "from" or "from_", depending on its version.
        sources = [select.args.get("from") or select.args.get("from_"), *(select.args.get("joins") or [])]
        lists = [source.this for source in sources if source is not None and isinstance(source.this, exp.Subquery)]
        if len(lists) >= 2 and not any(
            any(column.name.lower() in EVENT_NAMES for column in test.find_all(exp.Column))
            and any(literal.is_string for literal in test.find_all(exp.Literal))
            for part in lists for where in part.find_all(exp.Where) for test in where.find_all(exp.EQ, exp.In, exp.Like)
        ):
            return True
    return False


def check_sql(reply: str, db_path: Path, timeout_s: float) -> dict[str, Any]:
    """Check one reply. The result has ``reason`` None if the SQL passed, otherwise why it failed."""
    sql = extract_sql(reply)
    if sql is None:
        return {"sql": None, "reason": "no_sql_block"}
    try:
        result = run_sql(db_path, rewrite_ehrsql_sql(sql), timeout_s)
    except ValueError:  # Text that SQLite cannot accept, such as a broken Unicode character.
        return {"sql": sql, "reason": "invalid_text"}
    if not result.ok:
        not_select = (result.error_message or "").startswith("Only one SELECT")
        return {"sql": sql, "reason": "not_one_select" if not_select else result.error_type,
                "error": result.error_message}
    rows = result.rows or []
    if (reason := unusable_result(rows)) is not None:
        return {"sql": sql, "reason": reason}
    return {"sql": sql, "reason": None, "row_count": len(rows), "result_columns": len(rows[0])}


def filter_sqls(
    items: Iterable[Mapping[str, Any]],
    db_path: Path,
    timeout_s: float,
    training_patterns: Collection[SqlKey],
    kept_patterns: Collection[SqlKey] = (),
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return ``(kept, dropped)`` for prompt items that carry the model's ``reply``.

    Kept items lose the prompt and reply and gain ``sql``, ``row_count``, ``result_columns`` and
    ``new_pattern`` (no training record has this pattern). The first query of a pattern is kept,
    unless ``kept_patterns`` (from an earlier call) already holds the pattern. Dropped items also have
    SQLite's ``error`` or the ``result_columns``, for the repair try.
    """
    kept: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    seen: set[SqlKey] = set(kept_patterns)
    for item in items:
        outcome = check_sql(item["reply"], db_path, timeout_s)
        reason, pattern = outcome.pop("reason"), None
        if reason is None and outcome["result_columns"] != item["column_count"]:
            reason = "wrong_column_count"
        if reason is None and lacks_named_event(outcome["sql"]):
            reason = "no_named_event"
        if reason is None:
            try:
                pattern = sql_keys(outcome["sql"])[1]
            except TokenError:
                reason = "untokenized"
        if reason is None and pattern in seen:
            reason = "duplicate_pattern"
        if reason is not None:
            details = {key: outcome[key] for key in ("error", "result_columns") if key in outcome}
            dropped.append({"index": item["index"], "step": STEP, "reason": reason, "sql": outcome["sql"], **details})
            continue
        seen.add(pattern)
        details = {key: value for key, value in item.items() if key not in ("prompt", "reply")}
        kept.append({**details, **outcome, "new_pattern": pattern not in training_patterns})
    return kept, dropped


def repair_problem(drop: Mapping[str, Any], column_count: int, timeout_s: float) -> str | None:
    """Return what to tell the model about a dropped query, or None if it gets no repair try."""
    reason = drop["reason"]
    if reason in ("no_such_column", "no_such_table", "syntax_error", "other"):
        return f"SQLite could not run it. Error message: {drop['error']}"
    return {
        "blank_result": "It runs, but it finds nothing: the result is empty, null or 0. Use fewer conditions, or "
                        "other values from the sample rows and style examples.",
        "result_is_one": "It runs, but the whole result is the number 1, which is too general. Ask for a name, a time "
                         "or another value.",
        "wrong_column_count": f"The number of columns in its result is {drop.get('result_columns')}, but it must be "
                              f"{column_count}.",
        "timeout": f"It was stopped because it ran longer than {timeout_s:g} seconds. Write a query that needs less work.",
        "not_one_select": "It is not a single select statement. Write exactly one select statement and nothing else.",
    }.get(reason)


def reason_counts(dropped: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """Count dropped items per reason; safe to print, as it holds no SQL."""
    return dict(Counter(item["reason"] for item in dropped).most_common())
