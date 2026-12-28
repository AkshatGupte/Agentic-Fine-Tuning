"""Filter the SQL that the model wrote (docs/SPEC.md §3, step 3). No model is called here.

Checks, in order: a SQL block exists; it holds one SELECT; it runs in time after EHRSQL's rewrite;
it returns something other than nothing, NULL, 0 or a single 1; it has the requested number of columns; its masked pattern has not been kept before.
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

from sqlglot.errors import TokenError

from agentic_pipeline.agents.validation.leakage import SqlKey, sql_keys
from common.sql.executor import run_sql
from finetuning.harness.ehrsql_rewrite import rewrite_ehrsql_sql

STEP = "sql_filter"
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
        return {"sql": sql, "reason": "not_one_select" if not_select else result.error_type}
    rows = result.rows or []
    if (reason := unusable_result(rows)) is not None:
        return {"sql": sql, "reason": reason}
    return {"sql": sql, "reason": None, "row_count": len(rows), "result_columns": len(rows[0])}


def filter_sqls(
    items: Iterable[Mapping[str, Any]],
    db_path: Path,
    timeout_s: float,
    training_patterns: Collection[SqlKey],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return ``(kept, dropped)`` for prompt items that carry the model's ``reply``.

    Kept items lose the prompt and reply and gain ``sql``, ``row_count``, ``result_columns`` and
    ``new_pattern`` (no training record has this pattern). The first query of a pattern is kept.
    """
    kept: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    seen: set[SqlKey] = set()
    for item in items:
        outcome = check_sql(item["reply"], db_path, timeout_s)
        reason, pattern = outcome.pop("reason"), None
        if reason is None and outcome["result_columns"] != item["column_count"]:
            reason = "wrong_column_count"
        if reason is None:
            try:
                pattern = sql_keys(outcome["sql"])[1]
            except TokenError:
                reason = "untokenized"
        if reason is None and pattern in seen:
            reason = "duplicate_pattern"
        if reason is not None:
            dropped.append({"index": item["index"], "step": STEP, "reason": reason, "sql": outcome["sql"]})
            continue
        seen.add(pattern)
        details = {key: value for key, value in item.items() if key not in ("prompt", "reply")}
        kept.append({**details, **outcome, "new_pattern": pattern not in training_patterns})
    return kept, dropped


def reason_counts(dropped: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """Count dropped items per reason; safe to print, as it holds no SQL."""
    return dict(Counter(item["reason"] for item in dropped).most_common())
