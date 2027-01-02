"""Add one known error to a correct question/SQL pair (docs/NOISE_EXPERIMENT_SPEC.md, sections 2 and 3).

Every function here is deterministic for a given random generator. SQL is edited as a ``sqlglot``
tree, so an edit never touches text inside a value by accident.

Example:
    tree = parse("SELECT name FROM people WHERE age > 30")
    damage_sql("wrong_comparison", tree, Database(path), random.Random(1))
    # 'SELECT name FROM people WHERE age < 30'
"""

from __future__ import annotations

import random
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Callable, Iterator, Sequence

from sqlglot import exp, parse_one

GROUPS: dict[str, tuple[str, ...]] = {
    "structure": ("broken_syntax", "unknown_table", "unknown_column"),
    "meaning": ("wrong_column", "wrong_value", "missing_condition", "wrong_comparison", "wrong_calculation"),
    "pairing": ("random_question", "similar_question"),
}
SQL_ERRORS = GROUPS["structure"] + GROUPS["meaning"]
ERROR_TYPES = SQL_ERRORS + GROUPS["pairing"]
MAX_VALUES = 1000  # different values read per column when a wrong value is chosen


class Database:
    """Column names and values of one SQLite file, read-only."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._values: dict[tuple[str, str], list[Any]] = {}
        with closing(self._connect()) as connection:
            names = [row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY rowid")]
            self.tables = {
                name.lower(): [row[1].lower() for row in connection.execute(f"PRAGMA table_info({_quoted(name)})")]
                for name in names
            }

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(f"file:{self.path.resolve().as_posix()}?mode=ro", uri=True)
        connection.text_factory = lambda data: data.decode("utf-8", errors="replace")
        return connection

    def values(self, table: str, column: str) -> list[Any]:
        """Return up to ``MAX_VALUES`` different text or number values of a column, in a fixed order."""
        key = (table, column)
        if key not in self._values:
            with closing(self._connect()) as connection:
                rows = connection.execute(
                    f"SELECT DISTINCT {_quoted(column)} FROM {_quoted(table)} "
                    f"WHERE {_quoted(column)} IS NOT NULL ORDER BY 1 LIMIT {MAX_VALUES}").fetchall()
            self._values[key] = [row[0] for row in rows if isinstance(row[0], (str, int, float)) and row[0] != ""]
        return self._values[key]


def _quoted(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def parse(sql: str) -> exp.Expression:
    return parse_one(sql, read="sqlite")


def render(tree: exp.Expression) -> str:
    return tree.sql(dialect="sqlite")


# --- Finding what a column belongs to ---------------------------------------------------


def _tables_in_scope(node: exp.Expression, database: Database) -> Iterator[tuple[str, str]]:
    """Yield (alias, real table) for the query around ``node``, then for each query around that one."""
    select = node.parent_select
    while select is not None:
        for table in select.find_all(exp.Table):
            if table.parent_select is select and table.name.lower() in database.tables:
                yield table.alias_or_name.lower(), table.name.lower()
        select = select.parent_select


def source_table(column: exp.Column, database: Database) -> str | None:
    """Return the real table of a column, or None if it is not clear (for example an alias of a result)."""
    for alias, table in _tables_in_scope(column, database):
        if (not column.table or column.table.lower() == alias) and column.name.lower() in database.tables[table]:
            return table
    return None


def _real_columns(tree: exp.Expression, database: Database) -> list[tuple[exp.Column, str]]:
    found = [(column, source_table(column, database)) for column in tree.find_all(exp.Column)]
    return [(column, table) for column, table in found if table is not None]


def _text_value(node: exp.Expression, database: Database) -> bool:
    """A literal, or "text" in double quotes that names no column (SQLite reads it as a string; Spider uses it)."""
    if isinstance(node, exp.Literal):
        return True
    return (isinstance(node, exp.Column) and not node.table and isinstance(node.this, exp.Identifier)
            and bool(node.this.quoted) and source_table(node, database) is None)


# --- The eight SQL errors ---------------------------------------------------------------
# Each takes its own copy of the tree and returns the wrong SQL, or None if the error does not fit.


def misspelled(name: str, known: Sequence[str]) -> str:
    """Drop one letter; add letters instead while the result is a real name."""
    wrong = name[:-2] + name[-1] if len(name) > 2 else name + "x"
    while wrong.lower() in known:
        wrong += "x"
    return wrong


def _broken_syntax(tree: exp.Expression, database: Database, rng: random.Random) -> str | None:
    """Remove the last closing bracket outside values; without brackets, stop in the middle of a condition."""
    sql = render(tree)
    hidden = re.sub(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"", lambda match: "_" * len(match.group()), sql)
    last = hidden.rfind(")")
    return f"{sql} AND" if last < 0 else sql[:last] + sql[last + 1:]


def _unknown_table(tree: exp.Expression, database: Database, rng: random.Random) -> str | None:
    tables = [table for table in tree.find_all(exp.Table) if table.name.lower() in database.tables]
    if not tables:
        return None
    table = rng.choice(tables)
    table.set("this", exp.to_identifier(misspelled(table.name, list(database.tables))))
    return render(tree)


def _unknown_column(tree: exp.Expression, database: Database, rng: random.Random) -> str | None:
    columns = _real_columns(tree, database)
    if not columns:
        return None
    known = [name for names in database.tables.values() for name in names]
    column, _ = rng.choice(columns)
    column.set("this", exp.to_identifier(misspelled(column.name, known)))
    return render(tree)


def _wrong_column(tree: exp.Expression, database: Database, rng: random.Random) -> str | None:
    options = [(column, [name for name in database.tables[table] if name != column.name.lower()])
               for column, table in _real_columns(tree, database)]
    options = [(column, names) for column, names in options if names]
    if not options:
        return None
    column, names = rng.choice(options)
    name = rng.choice(names)
    column.set("this", exp.to_identifier(name, quoted=not re.fullmatch(r"[a-z_][a-z0-9_]*", name)))
    return render(tree)


def _wrong_value(tree: exp.Expression, database: Database, rng: random.Random) -> str | None:
    options = []
    for equal in tree.find_all(exp.EQ):
        for column, value in ((equal.left, equal.right), (equal.right, equal.left)):
            if not isinstance(column, exp.Column) or not _text_value(value, database):
                continue
            table = source_table(column, database)
            if table is None:
                continue
            old = value.name.lower()
            others = [other for other in database.values(table, column.name.lower()) if str(other).lower() != old]
            if others:
                options.append((value, others))
    if not options:
        return None
    value, others = rng.choice(options)
    other = rng.choice(others)
    value.replace(exp.Literal.string(other) if isinstance(other, str) else exp.Literal.number(other))
    return render(tree)


def _missing_condition(tree: exp.Expression, database: Database, rng: random.Random) -> str | None:
    """Remove one part of an AND in a WHERE. Parts that only join two columns are left alone."""
    options = []
    for both in tree.find_all(exp.And):
        if both.find_ancestor(exp.Where, exp.Select).__class__ is not exp.Where:
            continue
        for part, rest in ((both.left, both.right), (both.right, both.left)):
            joins = isinstance(part, exp.EQ) and all(
                isinstance(side, exp.Column) and not _text_value(side, database) for side in (part.left, part.right))
            if not joins and not isinstance(part, exp.And):
                options.append((both, rest))
    if not options:
        return None
    both, rest = rng.choice(options)
    both.replace(rest.copy())
    return render(tree)


_OPPOSITE: dict[type[exp.Expression], type[exp.Expression]] = {
    exp.GT: exp.LT, exp.LT: exp.GT, exp.GTE: exp.LTE, exp.LTE: exp.GTE,
}
_OTHER_CALCULATION: dict[type[exp.Expression], type[exp.Expression]] = {
    exp.Max: exp.Min, exp.Min: exp.Max, exp.Avg: exp.Sum, exp.Sum: exp.Avg,
}


def _wrong_comparison(tree: exp.Expression, database: Database, rng: random.Random) -> str | None:
    found = list(tree.find_all(*_OPPOSITE))
    if not found:
        return None
    node = rng.choice(found)
    wrong = _OPPOSITE[type(node)](this=node.this.copy(), expression=node.expression.copy())
    if node is tree:
        return render(wrong)
    node.replace(wrong)
    return render(tree)


def _wrong_calculation(tree: exp.Expression, database: Database, rng: random.Random) -> str | None:
    """Swap max/min or avg/sum, or drop DISTINCT from a count."""
    found = [node for node in tree.find_all(exp.Count, *_OTHER_CALCULATION)
             if not isinstance(node, exp.Count) or isinstance(node.this, exp.Distinct)]
    if not found:
        return None
    node = rng.choice(found)
    if isinstance(node, exp.Count):
        node.set("this", node.this.expressions[0].copy())
    else:
        node.replace(_OTHER_CALCULATION[type(node)](this=node.this.copy()))
    return render(tree)


_DAMAGE: dict[str, Callable[[exp.Expression, Database, random.Random], str | None]] = {
    "broken_syntax": _broken_syntax,
    "unknown_table": _unknown_table,
    "unknown_column": _unknown_column,
    "wrong_column": _wrong_column,
    "wrong_value": _wrong_value,
    "missing_condition": _missing_condition,
    "wrong_comparison": _wrong_comparison,
    "wrong_calculation": _wrong_calculation,
}


def damage_sql(error: str, tree: exp.Expression, database: Database, rng: random.Random) -> str | None:
    """Return the SQL with one error of this type, or None if the type does not fit. ``tree`` is not changed."""
    wrong = _DAMAGE[error](tree.copy(), database, rng)
    return None if wrong == render(tree) else wrong
