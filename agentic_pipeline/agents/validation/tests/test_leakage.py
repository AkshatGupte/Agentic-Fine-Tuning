"""Tests for leakage.py: normalization rules, matching, counting (made-up records only)."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from agentic_pipeline.agents.validation.leakage import compare, normalize_question, prepare, sql_keys

BASE_SQL = "SELECT name FROM people WHERE city = 'Pune' AND age > 30"


def rec(record_id: str, question: str = "Q?", sql: str | None = BASE_SQL, db_id: str = "toy") -> dict[str, Any]:
    """One input record; ``sql=None`` makes it an impossible question."""
    return {"id": record_id, "question": question, "sql": sql, "db_id": db_id, "is_impossible": sql is None}


def run(left: list[Any], right: list[Any]) -> dict[str, Any]:
    return compare(prepare(left), prepare(right))


def matched(report: dict[str, Any], level: str, side: str = "right", group: str = "answerable") -> tuple[int, int]:
    counts = report["levels"][level][side][group]
    return counts["matched"], counts["total"]


# --- Normalization --------------------------------------------------------------------


@pytest.mark.parametrize(
    "variant",
    ["how old is patient 12?", "  How  old\n is patient 12 ", "How old is patient 12 ?!", "HOW OLD IS PATIENT 12..."],
)
def test_question_formatting_is_ignored(variant: str) -> None:
    assert normalize_question(variant) == normalize_question("How old is patient 12?")


def test_question_content_is_kept() -> None:
    base = normalize_question("How old is patient 12?")
    assert normalize_question("How old is patient 13?") != base
    assert normalize_question("How old is patient 1.2?") != base
    assert normalize_question("How old is patient-12?") != base


@pytest.mark.parametrize(
    "variant",
    [
        BASE_SQL + ";",
        BASE_SQL + " ; ",
        "select NAME\nfrom People  where CITY='Pune' and age>30",
        BASE_SQL + " -- a comment",
        "SELECT `name` FROM [people] WHERE city = 'Pune' AND age > 30",
    ],
)
def test_sql_formatting_is_ignored(variant: str) -> None:
    assert sql_keys(variant) == sql_keys(BASE_SQL)


def test_spacing_inside_a_two_word_keyword_is_ignored() -> None:
    assert sql_keys("SELECT a FROM t ORDER   \n by a") == sql_keys("select a from t order by a")


@pytest.mark.parametrize(
    "variant",
    [
        "SELECT name FROM people WHERE city = 'Goa' AND age > 30",
        "SELECT name FROM people WHERE city = 'pune' AND age > 30",
        "SELECT name FROM people WHERE city = 'Pune ' AND age > 30",
        "SELECT name FROM people WHERE city = 'Pune' AND age > 31",
        "SELECT name FROM people WHERE city = 'Pune' AND age > '30'",
    ],
)
def test_changed_value_matches_only_when_masked(variant: str) -> None:
    kept, masked = sql_keys(variant)
    base_kept, base_masked = sql_keys(BASE_SQL)
    assert kept != base_kept
    assert masked == base_masked


def test_double_quoted_text_is_a_value() -> None:
    kept, masked = sql_keys('SELECT a FROM t WHERE b = "Le Pop"')
    assert kept != sql_keys('SELECT a FROM t WHERE b = "le pop"')[0]
    assert kept == sql_keys("SELECT a FROM t WHERE b = 'Le Pop'")[0]
    assert masked == sql_keys('SELECT a FROM t WHERE b = "Other"')[1]


def test_different_column_never_matches() -> None:
    assert sql_keys("SELECT a FROM t")[1] != sql_keys("SELECT b FROM t")[1]


def test_masked_value_differs_from_a_placeholder_in_the_sql() -> None:
    assert sql_keys("SELECT a FROM t WHERE b = ?")[1] != sql_keys("SELECT a FROM t WHERE b = 1")[1]


# --- Matching and counting ------------------------------------------------------------


def test_levels_are_counted_independently() -> None:
    left = [rec("l1", "Same question"), rec("l2", "Left wording", "SELECT a FROM t WHERE b = 1")]
    right = [
        rec("r1", "same question?", "SELECT z FROM t"),  # level 1 only
        rec("r2", "New wording", "select a from t where b = 1"),  # levels 2 and 3
        rec("r3", "Another", "SELECT a FROM t WHERE b = 2"),  # level 3 only
        rec("r4", "Unrelated", "SELECT q FROM t"),  # none
    ]
    report = run(left, right)
    assert [matched(report, level) for level in ("question", "sql", "template")] == [(1, 4), (1, 4), (2, 4)]
    assert report["levels"]["question"]["pairs"] == [["l1", "r1"]]
    assert report["levels"]["sql"]["pairs"] == [["l2", "r2"]]
    assert "pairs" not in report["levels"]["template"]


def test_different_database_does_not_match() -> None:
    report = run([rec("l1", db_id="a")], [rec("r1", db_id="b")])
    assert [matched(report, level) for level in ("question", "sql", "template")] == [(0, 1)] * 3


def test_impossible_questions_count_at_level_1_only() -> None:
    report = run([rec("l1", "Will it rain?", None)], [rec("r1", "will it rain", None), rec("r2", "Other")])
    question = report["levels"]["question"]["right"]
    assert question == {
        "answerable": {"matched": 0, "total": 1},
        "impossible": {"matched": 1, "total": 1},
        "all": {"matched": 1, "total": 2},
    }
    for level in ("sql", "template"):
        assert report["levels"][level]["right"] == {"answerable": {"matched": 0, "total": 1}}
    assert report["untokenized_ids"] == {"left": [], "right": []}


def test_several_matches_count_once_per_record() -> None:
    report = run([rec("l1"), rec("l2"), rec("l3")], [rec("r1")])
    assert matched(report, "question") == (1, 1)
    assert matched(report, "question", side="left") == (3, 3)
    assert report["levels"]["question"]["pairs"] == [["l1", "r1"], ["l2", "r1"], ["l3", "r1"]]


def test_same_question_with_different_sql_is_counted() -> None:
    left = [rec("l1", "Q", "SELECT a FROM t"), rec("l2", "Q", "select a from t;"), rec("l3", "Q", None)]
    report = run(left, [rec("r1", "Q", "SELECT b FROM t")])
    assert report["levels"]["question"]["pairs_with_different_sql"] == 2


# --- Bad input ------------------------------------------------------------------------


@pytest.mark.parametrize("bad_sql", ["SELECT 'open", "", " ; "])
def test_unusable_sql_is_listed_and_does_not_stop_the_run(bad_sql: str) -> None:
    report = run([rec("l1"), rec("l2", "Other", bad_sql)], [rec("r1"), rec("r2", "Other", bad_sql)])
    assert report["untokenized_ids"] == {"left": ["l2"], "right": ["r2"]}
    assert matched(report, "question") == (2, 2)
    assert matched(report, "sql") == (1, 2)


def test_malformed_records_are_skipped_and_counted() -> None:
    report = run([rec("l1")], [rec("r1"), "text", {"id": "r2"}, {**rec("r3"), "question": None}])
    assert report["skipped_records"] == {"left": 0, "right": 3}
    assert matched(report, "question") == (1, 1)


def test_questions_with_only_punctuation_do_not_match() -> None:
    assert matched(run([rec("l1", "?")], [rec("r1", "!")]), "question") == (0, 1)


def test_duplicate_ids_in_one_set_are_refused() -> None:
    with pytest.raises(ValueError, match="Duplicate record ID"):
        prepare([rec("x"), rec("x")])


def test_inputs_are_unchanged_and_report_has_no_text() -> None:
    left, right = [rec("l1", "Secret question")], [rec("r1", "Secret question")]
    before = copy.deepcopy((left, right))
    report = run(left, right)
    assert (left, right) == before
    assert "secret" not in str(report).lower() and "pune" not in str(report).lower()
