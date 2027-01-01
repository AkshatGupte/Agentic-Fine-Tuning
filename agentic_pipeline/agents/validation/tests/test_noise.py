"""Tests for noise.py: each error type on a toy database."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from agentic_pipeline.agents.validation import noise
from agentic_pipeline.agents.validation.tests.conftest import TOY_DB_ID
from common.sql.executor import run_sql


@pytest.fixture
def database(db_root: Path) -> noise.Database:
    return noise.Database(db_root / TOY_DB_ID / f"{TOY_DB_ID}.sqlite")


def damage(error: str, sql: str, database: noise.Database, seed: int = 0) -> str | None:
    return noise.damage_sql(error, noise.parse(sql), database, random.Random(seed))


@pytest.mark.parametrize("sql", [
    "SELECT name FROM people",
    "SELECT COUNT(*) FROM people WHERE name = 'a) b'",
    "SELECT p.name FROM people AS p WHERE p.age IN (SELECT MAX(age) FROM people)",
])
@pytest.mark.parametrize("error", noise.GROUPS["structure"])
def test_structure_errors_do_not_run(sql, error, database):
    wrong = damage(error, sql, database)
    assert wrong is not None
    assert run_sql(database.path, sql, 5).ok
    assert not run_sql(database.path, wrong, 5).ok


def test_broken_syntax_leaves_brackets_in_values_alone(database):
    assert damage("broken_syntax", "SELECT COUNT(*) FROM people WHERE name = 'a) b'", database) == \
        "SELECT COUNT(* FROM people WHERE name = 'a) b'"


def test_wrong_column_is_another_column_of_the_same_table(database):
    wrong = {damage("wrong_column", "SELECT p.name FROM people AS p", database, seed) for seed in range(20)}
    assert wrong == {"SELECT p.id FROM people AS p", "SELECT p.age FROM people AS p"}


@pytest.mark.parametrize("value", ["'Ana'", '"Ana"'])
def test_wrong_value_comes_from_the_column(value, database):
    wrong = {damage("wrong_value", f"SELECT age FROM people WHERE name = {value}", database, seed) for seed in range(30)}
    assert wrong == {f"SELECT age FROM people WHERE name = '{name}'" for name in ("Ben", "Cleo", "Dan")}


def test_wrong_value_keeps_numbers_as_numbers(database):
    assert damage("wrong_value", "SELECT name FROM people WHERE age = 30", database) in {
        "SELECT name FROM people WHERE age = 25", "SELECT name FROM people WHERE age = 41"}


def test_missing_condition_keeps_join_conditions(database):
    sql = "SELECT a.name FROM people AS a, people AS b WHERE a.id = b.id AND a.age > 30"
    for seed in range(10):
        assert damage("missing_condition", sql, database, seed) == \
            "SELECT a.name FROM people AS a CROSS JOIN people AS b WHERE a.id = b.id"  # how sqlglot writes a, b


def test_missing_condition_removes_one_of_three(database):
    sql = "SELECT name FROM people WHERE age > 30 AND id > 1 AND name = 'Ben'"
    wrong = {damage("missing_condition", sql, database, seed) for seed in range(30)}
    assert wrong == {
        "SELECT name FROM people WHERE id > 1 AND name = 'Ben'",
        "SELECT name FROM people WHERE age > 30 AND name = 'Ben'",
        "SELECT name FROM people WHERE age > 30 AND id > 1",
    }


def test_missing_condition_ignores_having_and_join(database):
    assert damage("missing_condition",
                  "SELECT age FROM people GROUP BY age HAVING COUNT(*) > 1 AND age > 2", database) is None


@pytest.mark.parametrize(("sign", "other"), [(">", "<"), ("<", ">"), (">=", "<="), ("<=", ">=")])
def test_wrong_comparison(sign, other, database):
    assert damage("wrong_comparison", f"SELECT name FROM people WHERE age {sign} 30", database) == \
        f"SELECT name FROM people WHERE age {other} 30"


@pytest.mark.parametrize(("good", "wrong"), [
    ("MAX(age)", "MIN(age)"), ("MIN(age)", "MAX(age)"), ("AVG(age)", "SUM(age)"), ("SUM(age)", "AVG(age)"),
    ("COUNT(DISTINCT age)", "COUNT(age)"),
])
def test_wrong_calculation(good, wrong, database):
    assert damage("wrong_calculation", f"SELECT {good} FROM people", database) == f"SELECT {wrong} FROM people"


@pytest.mark.parametrize("error", ["wrong_value", "missing_condition", "wrong_comparison", "wrong_calculation"])
def test_error_that_does_not_fit_gives_none(error, database):
    assert damage(error, "SELECT COUNT(*) FROM people", database) is None


def test_tree_is_not_changed(database):
    sql = "SELECT MAX(age) FROM people WHERE name = 'Ana' AND age > 20"
    tree = noise.parse(sql)
    for error in noise.SQL_ERRORS:
        assert noise.damage_sql(error, tree, database, random.Random(1)) != sql
    assert noise.render(tree) == sql


def test_column_of_an_outer_query_is_found(database):
    tree = noise.parse("SELECT name FROM people AS p WHERE EXISTS(SELECT 1 FROM people AS q WHERE q.id = p.age)")
    tables = {column.sql(): noise.source_table(column, database) for column in tree.find_all(noise.exp.Column)}
    assert tables == {"name": "people", "q.id": "people", "p.age": "people"}


def test_misspelled_never_gives_a_real_name():
    assert noise.misspelled("name", ["nae", "naex"]) == "naexx"
    assert noise.misspelled("id", []) == "idx"
