"""Train/test leakage check: normalization, matching and counting (docs/M2B_LEAKAGE_SPEC.md).

Compares two sets of input records (DATA_CONTRACT section 1) at three levels,
always within the same ``db_id``:

- level 1, ``question``: same normalized question -> leakage;
- level 2, ``sql``: same normalized SQL, values kept -> SQL overlap;
- level 3, ``template``: same normalized SQL, values masked -> shared template.

Report only: records are never modified, and no status is assigned. The results
hold IDs and counts, never question text or SQL.

Example:
    left, right = prepare(train_records), prepare(valid_records)
    report = compare(left, right)
    report["levels"]["question"]["right"]["all"]  # {"matched": ..., "total": ...}
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

from sqlglot.dialects.sqlite import SQLite
from sqlglot.errors import TokenError
from sqlglot.tokens import TokenType

RULE_VERSION = 1
LEVELS: tuple[str, ...] = ("question", "sql", "template")
LEVEL_LABELS: dict[str, str] = {
    "question": "leakage",
    "sql": "sql_overlap",
    "template": "shared_template",
}
PAIR_LEVELS: tuple[str, ...] = ("question", "sql")  # Level 3 gets counts only.

# One token as (kind, text). Kinds: "word" (keyword, name, operator), "string", "number",
# "blob", and "value" (any masked literal).
SqlKey = tuple[tuple[str, str], ...]
_MASK = ("value", "?")
_LITERAL_KINDS = {
    TokenType.STRING: "string",
    TokenType.NUMBER: "number",
    TokenType.HEX_STRING: "blob",
}


def normalize_question(question: str) -> str:
    """Lowercase, collapse whitespace, and drop trailing ``.``, ``?`` and ``!``."""
    return " ".join(question.lower().split()).rstrip(" .?!")


def sql_keys(sql: str) -> tuple[SqlKey, SqlKey]:
    """Return the level 2 key (values kept) and the level 3 key (values masked).

    Words are lowercased; literals keep their exact text. Double-quoted text counts
    as a string, because Spider writes strings that way. Comments and final
    semicolons are ignored. Raises ``TokenError`` if the SQL cannot be tokenized.
    """
    tokens = SQLite().tokenize(sql)
    while tokens and tokens[-1].token_type == TokenType.SEMICOLON:
        tokens.pop()
    kept: list[tuple[str, str]] = []
    masked: list[tuple[str, str]] = []
    for token in tokens:
        kind = _LITERAL_KINDS.get(token.token_type)
        if token.token_type == TokenType.IDENTIFIER and sql[token.start] == '"':
            kind = "string"
        if kind is None:
            word = ("word", token.text.lower())
            kept.append(word)
            masked.append(word)
        else:
            kept.append((kind, token.text))
            masked.append(_MASK)
    return tuple(kept), tuple(masked)


@dataclass(frozen=True)
class PreparedRecord:
    """One record's ID and match keys. A key is None when that level does not apply."""

    id: str
    db_id: str
    is_impossible: bool
    question: str | None
    sql: SqlKey | None
    template: SqlKey | None


@dataclass(frozen=True)
class PreparedSet:
    """A record set ready for ``compare``, plus what could not be used."""

    records: tuple[PreparedRecord, ...]
    untokenized_ids: tuple[str, ...]  # Answerable, but the SQL is missing or cannot be tokenized.
    skipped: int  # Records without a usable id, db_id, question or is_impossible.


def prepare(records: Iterable[Any]) -> PreparedSet:
    """Compute the match keys of input records once, so a set can be compared several times.

    IDs must be unique within the set (``ValueError`` otherwise), since matches are
    counted per record ID.
    """
    prepared: list[PreparedRecord] = []
    untokenized: list[str] = []
    seen: set[str] = set()
    skipped = 0
    for record in records:
        if not (
            isinstance(record, dict)
            and all(isinstance(record.get(field), str) for field in ("id", "db_id", "question"))
            and isinstance(record.get("is_impossible"), bool)
        ):
            skipped += 1
            continue
        record_id = record["id"]
        if record_id in seen:
            raise ValueError(f"Duplicate record ID: {record_id!r}")
        seen.add(record_id)
        sql_key = template_key = None
        if not record["is_impossible"]:
            sql = record.get("sql")
            try:
                sql_key, template_key = sql_keys(sql) if isinstance(sql, str) else ((), ())
            except TokenError:
                sql_key = template_key = ()
            if not sql_key:
                sql_key = template_key = None
                untokenized.append(record_id)
        prepared.append(
            PreparedRecord(
                id=record_id,
                db_id=record["db_id"],
                is_impossible=record["is_impossible"],
                question=normalize_question(record["question"]) or None,
                sql=sql_key,
                template=template_key,
            )
        )
    return PreparedSet(tuple(prepared), tuple(untokenized), skipped)


def _index(records: Sequence[PreparedRecord], level: str) -> dict[tuple[str, Any], list[PreparedRecord]]:
    """Group records by (db_id, key) for one level; records without a key are left out."""
    groups: dict[tuple[str, Any], list[PreparedRecord]] = defaultdict(list)
    for record in records:
        key = getattr(record, level)
        if key is not None:
            groups[(record.db_id, key)].append(record)
    return groups


def _counts(records: Sequence[PreparedRecord], matched: set[str], level: str) -> dict[str, dict[str, int]]:
    """Count matched records per group. Levels 2 and 3 apply to answerable records only."""
    groups = {"answerable": [r for r in records if not r.is_impossible]}
    if level == "question":
        groups["impossible"] = [r for r in records if r.is_impossible]
        groups["all"] = list(records)
    return {
        name: {"matched": sum(r.id in matched for r in group), "total": len(group)}
        for name, group in groups.items()
    }


def compare(left: PreparedSet, right: PreparedSet) -> dict[str, Any]:
    """Compare two prepared sets at all levels.

    Per level: ``left`` and ``right`` count the records of that side with at least one
    match on the other side (several matches count once). Levels 1 and 2 also list
    the matching ``pairs`` as ``[left ID, right ID]``. Level 1 adds
    ``pairs_with_different_sql``: same question, both answerable, different level 2 SQL.
    """
    levels: dict[str, Any] = {}
    for level in LEVELS:
        left_groups, right_groups = _index(left.records, level), _index(right.records, level)
        shared = [key for key in right_groups if key in left_groups]
        result: dict[str, Any] = {
            "label": LEVEL_LABELS[level],
            "left": _counts(left.records, {r.id for key in shared for r in left_groups[key]}, level),
            "right": _counts(right.records, {r.id for key in shared for r in right_groups[key]}, level),
        }
        if level in PAIR_LEVELS:
            pairs = [(a, b) for key in shared for b in right_groups[key] for a in left_groups[key]]
            result["pairs"] = [[a.id, b.id] for a, b in pairs]
            if level == "question":
                result["pairs_with_different_sql"] = sum(
                    a.sql is not None and b.sql is not None and a.sql != b.sql for a, b in pairs
                )
        levels[level] = result
    return {
        "rule_version": RULE_VERSION,
        "levels": levels,
        "untokenized_ids": {"left": list(left.untokenized_ids), "right": list(right.untokenized_ids)},
        "skipped_records": {"left": left.skipped, "right": right.skipped},
    }
