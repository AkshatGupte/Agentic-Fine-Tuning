"""EHRSQL's official SQL rewrite, applied before execution (Stage B scorer v2).

EHRSQL's gold SQL is written for the authors' evaluator, which rewrites every
query (gold and predicted) before running it: ``post_process_sql`` in
``evaluate.py`` of https://github.com/glee4810/EHRSQL (CC BY 4.0). This module
re-implements those steps in the same order; see docs/STAGE_B_SCORER_V2_SPEC.md.

Example:
    rewrite_ehrsql_sql("select ... where datetime(x,'start of year') = datetime(current_time,'start of year')")
"""

from __future__ import annotations

import re

EHRSQL_CURRENT_TIME = "2105-12-31 23:59:00"

# Normal ranges used by EHRSQL for "<vital>_lower" / "<vital>_upper" placeholders.
VITAL_RANGES: dict[str, tuple[float, float]] = {
    "temperature": (35.5, 38.1),
    "sao2": (95.0, 100.0),
    "heart rate": (60.0, 100.0),
    "respiration": (12.0, 18.0),
    "systolic bp": (90.0, 120.0),
    "diastolic bp": (60.0, 90.0),
    "mean bp": (60.0, 110.0),
}

_LOWER = re.compile(r"[ \n]+([a-zA-Z0-9_]+_lower)")
_UPPER = re.compile(r"[ \n]+([a-zA-Z0-9_]+_upper)")


def _replace_vital_ranges(query: str) -> str:
    """Replace one vital's ``_lower``/``_upper`` placeholders with its normal range."""
    lowers = _LOWER.findall(query)
    uppers = _UPPER.findall(query)
    if not lowers or not uppers:
        return query
    names = {name[: -len("_lower")] for name in lowers} | {name[: -len("_upper")] for name in uppers}
    if len(names) != 1:
        return query
    name = names.pop()
    vital = name.replace("_", " ")
    if vital not in VITAL_RANGES:
        return query
    low, high = VITAL_RANGES[vital]
    return query.replace(f"{name}_lower", str(low)).replace(f"{name}_upper", str(high))


def rewrite_ehrsql_sql(sql: str, current_time: str = EHRSQL_CURRENT_TIME) -> str:
    """Apply EHRSQL's six rewrite steps, in EHRSQL's order."""
    query = sql.lower()                                                   # 1. lowercase
    if "current_time" in query:                                           # 2. fixed "now"
        query = query.replace("current_time", f"'{current_time}'")
    query = _replace_vital_ranges(query)                                  # 3. vital ranges
    query = query.replace("''", "'").replace("< =", "<=")                 # 4. quote / operator fixes
    query = query.replace("%y", "%Y").replace("%j", "%J")                 # 5. 4-digit year, day number
    query = query.replace("'now'", f"'{current_time}'")                   # 6. 'now'
    return query
