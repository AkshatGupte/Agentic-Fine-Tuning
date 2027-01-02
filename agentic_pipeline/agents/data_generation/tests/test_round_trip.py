"""Tests for the round-trip check, on the made-up database."""

from __future__ import annotations

import random

import pytest

from agentic_pipeline.agents.data_generation.round_trip import (
    conditions, count_matches, draw_check_records, measure_check, promises_order,
)

GENDER = "select patients.gender from patients where patients.subject_id = {}"
COUNT = "select count(*) from patients"


def reply(sql: str) -> str:
    return f"```sql\n{sql}\n```"


def test_one_matching_attempt_is_enough(db_path):
    replies = ["no sql here", reply("select broken"), reply("select count(patients.row_id) from patients")]
    assert count_matches(COUNT, replies, db_path, 5) == {"attempts": 3, "ran": 1, "same_answer": 1, "matches": 1}


def test_other_answers_do_not_match(db_path):
    assert count_matches(COUNT, [reply("select count(*) from admissions"), "x"], db_path, 5)["matches"] == 0


def test_order_counts_only_when_the_original_orders(db_path):
    ascending = "select admissions.hadm_id from admissions order by admissions.hadm_id"
    descending = [reply(ascending + " desc")]
    assert count_matches(ascending, descending, db_path, 5)["matches"] == 0
    assert count_matches("select admissions.hadm_id from admissions", descending, db_path, 5)["matches"] == 1


@pytest.mark.parametrize("sql, expected", [
    ("select a from t order by a", True),
    ("select a from (select b from t) order by a desc limit 1", True),
    ("select a from t where x in (select y from u order by count(*) desc limit 1)", False),
    ("select a from (select a, dense_rank() over (order by count(*) desc) as r from t group by a) where r <= 3", False),
    ("select a from t where b = 'order by :)' and c = 'it''s ('", False),
    ("select a from t where b = '(' order by a", True),
])
def test_only_an_outer_order_by_promises_an_order(sql, expected):
    assert promises_order(sql) is expected


def test_the_same_answer_with_other_conditions_does_not_match(db_path):
    sql = "select count(*) from patients where patients.gender = 'f' and patients.subject_id >= 100"
    fewer = reply("select count(*) from patients where patients.subject_id >= 100")
    same = reply("select count(patients.row_id) from patients where subject_id >= 100 and gender = 'f'")
    assert count_matches(sql, [fewer, fewer], db_path, 5) == {"attempts": 2, "ran": 2, "same_answer": 2, "matches": 0}
    assert count_matches(sql, [fewer, same], db_path, 5)["matches"] == 1


@pytest.mark.parametrize("one, other, same", [
    ("select a from t where b = 1 and c = 'x'", "select a from t as u where u.c = 'x' and u.b = 1", True),
    ("select a from t where b = 1", "select a from t where b = 2", False),
    ("select a from t where b > 1", "select a from t where b < 1", False),
    ("select a from t where b is null", "select a from t", False),
    ("select a from t where b is null", "select a from t where b is not null", False),
    ("select a from t where b in (select b from u where c = 1)", "select a from t join u on t.b = u.b where u.c = 1", True),
    ("select a from t where b >= datetime(current_time,'-1 year')", "select a from t where b >= datetime(current_time,'-2 year')", False),
    ("select a from t where b = 1 group by a having count(*) > 2", "select a from t where b = 1 group by a", False),
])
def test_conditions(one, other, same):
    assert (conditions(one) == conditions(other)) is same


def test_unreadable_sql_has_no_conditions():
    assert conditions("select from where ((") is None


def test_a_ranking_matches_in_any_row_order(db_path):
    ranking = ("select t1.hadm_id from (select admissions.hadm_id, dense_rank() over (order by admissions.hadm_id) as r "
               "from admissions) as t1 where t1.r <= 3")
    attempt = [reply(ranking + " order by t1.hadm_id desc")]
    assert count_matches(ranking, attempt, db_path, 5)["matches"] == 1


def test_broken_original_never_matches(db_path):
    assert count_matches("select broken", [reply("select broken")], db_path, 5)["matches"] == 0


@pytest.fixture
def check_store():
    usable = [
        {"id": "p", "question": "count of patients", "query": COUNT},
        {"id": "a", "question": "count of admissions", "query": "select count(*) from admissions"},
        {"id": "m", "question": "highest stay number", "query": "select max(admissions.hadm_id) from admissions"},
    ]
    return usable + [{"id": "blank", "question": "count of nobody", "query": COUNT + " where patients.row_id < 0"}]


def test_check_records(db_path, check_store):
    items = draw_check_records(check_store, 3, 3, random.Random(0), db_path, 5)
    assert {item["id"] for item in items} == {"p", "a", "m"}  # the blank result is never drawn
    for item in items:
        assert item["random_sql"] != item["sql"] and item["similar_sql"] != item["sql"]
    with pytest.raises(ValueError, match="found 3 of 4"):
        draw_check_records(check_store, 4, 3, random.Random(0), db_path, 5)


def test_measure_check(db_path, check_store):
    items = draw_check_records(check_store, 3, 3, random.Random(0), db_path, 5)
    right = {item["index"]: [reply(item["sql"])] for item in items}
    assert measure_check(items, right, db_path, 5) == {
        "correct": {"passed": 3, "total": 3},
        "random_swap": {"passed": 0, "total": 3},
        "similar_swap": {"passed": 0, "total": 3},
    }
    wrong = {item["index"]: [reply(item["random_sql"])] for item in items}
    assert measure_check(items, wrong, db_path, 5)["random_swap"] == {"passed": 3, "total": 3}
