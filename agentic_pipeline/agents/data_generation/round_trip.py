"""Round-trip check: does the question lead the model back to the same answer? (docs/SPEC.md §3, step 5)

The model writes SQL from the question alone. A pair passes if at least one attempt returns the
same result as the original SQL. Row order counts only if the original SQL promises one.

``measure_check`` measures the check itself on real training pairs (SPEC §5): how often it passes a
correct pair, and how often it passes a question whose SQL was swapped for another record's.

Example:
    count_matches(sql, replies, db_path, timeout_s=10)["matches"]  # 0 means the pair is dropped
"""

from __future__ import annotations

import random
import re
from pathlib import Path
from typing import Any, Mapping, Sequence

from agentic_pipeline.agents.data_generation.sql_filter import extract_sql, unusable_result
from agentic_pipeline.agents.validation.leakage import sql_keys
from common.sql.executor import Result, run_sql
from finetuning.harness.ehrsql_retrieval import BM25Index
from finetuning.harness.ehrsql_rewrite import rewrite_ehrsql_sql
from finetuning.harness.scorer import compare_results, has_order_by

Record = Mapping[str, Any]


def _run(sql: str, db_path: Path, timeout_s: float) -> Result:
    try:
        return run_sql(db_path, rewrite_ehrsql_sql(sql), timeout_s)
    except ValueError:
        return Result(False, None, "invalid_text", "SQLite cannot accept this text.")


def run_attempts(replies: Sequence[str], db_path: Path, timeout_s: float) -> list[Result | None]:
    """Run the SQL of each reply; None for a reply without a SQL block."""
    queries = [extract_sql(reply) for reply in replies]
    return [None if sql is None else _run(sql, db_path, timeout_s) for sql in queries]


def promises_order(sql: str) -> bool:
    """Return whether the outermost query has an ORDER BY, so that its row order means something.

    An ORDER BY inside brackets, as in ``dense_rank() over (order by ...)``, leaves the final row
    order open. Stage B's ``has_order_by`` counts those too, which rejected correct "top N" pairs.
    """
    text, shorter = "", re.sub(r"'(?:[^']|'')*'", " ", sql)
    while text != shorter:
        text, shorter = shorter, re.sub(r"\([^()]*\)", " ", shorter)
    return has_order_by(text)


def matches(original_sql: str, original: Result, attempts: Sequence[Result | None]) -> int:
    """Count the attempts that return the original result."""
    if not original.ok:
        return 0
    ordered = promises_order(original_sql)
    return sum(
        attempt is not None and attempt.ok and compare_results(original.rows or [], attempt.rows or [], ordered)
        for attempt in attempts
    )


def count_matches(sql: str, replies: Sequence[str], db_path: Path, timeout_s: float) -> dict[str, int]:
    """Return how many attempts ran and how many gave the original result."""
    attempts = run_attempts(replies, db_path, timeout_s)
    return {
        "attempts": len(attempts),
        "ran": sum(attempt is not None and attempt.ok for attempt in attempts),
        "matches": matches(sql, _run(sql, db_path, timeout_s), attempts),
    }


def draw_check_records(
    records: Sequence[Record], count: int, similar_from: int, rng: random.Random, db_path: Path, timeout_s: float
) -> list[dict[str, Any]]:
    """Draw training pairs and choose two wrong SQL queries for each question.

    Only pairs with a usable result are drawn, because the SQL filter lets nothing else through.
    ``random_sql`` comes from another drawn pair. ``similar_sql`` is the harder test: the SQL of the
    closest question (BM25) with another SQL pattern.
    """
    drawn: list[Record] = []
    for record in rng.sample(list(records), len(records)):
        if len(drawn) == count:
            break
        result = _run(record["query"], db_path, timeout_s)
        if result.ok and unusable_result(result.rows or []) is None:
            drawn.append(record)
    if len(drawn) < count or count < 2:
        raise ValueError(f"Need at least 2 check records and found {len(drawn)} of {count}.")
    index = BM25Index(records)
    output = []
    for position, record in enumerate(drawn):
        pattern = sql_keys(record["query"])[1]
        similar = next((other for other in index.top_k(record["question"], similar_from)
                        if sql_keys(other["query"])[1] != pattern), None)
        output.append({
            "index": position, "id": record["id"], "question": record["question"], "sql": record["query"],
            "random_sql": drawn[(position + 1) % count]["query"],
            "similar_sql": similar["query"] if similar else None,
        })
    return output


def measure_check(
    items: Sequence[Mapping[str, Any]], replies: Mapping[int, Sequence[str]], db_path: Path, timeout_s: float
) -> dict[str, dict[str, int]]:
    """Return passed and total counts for the correct, randomly swapped and similar SQL."""
    counts = {name: {"passed": 0, "total": 0} for name in ("sql", "random_sql", "similar_sql")}
    for item in items:
        attempts = run_attempts(replies[item["index"]], db_path, timeout_s)
        for name, count in counts.items():
            if item[name] is not None:
                count["total"] += 1
                count["passed"] += matches(item[name], _run(item[name], db_path, timeout_s), attempts) > 0
    return {"correct": counts["sql"], "random_swap": counts["random_sql"], "similar_swap": counts["similar_sql"]}
