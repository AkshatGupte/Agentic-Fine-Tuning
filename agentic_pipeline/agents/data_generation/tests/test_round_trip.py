"""Tests for the round-trip check, on the made-up database."""

from __future__ import annotations

import random

import pytest

from agentic_pipeline.agents.data_generation.round_trip import count_matches, draw_check_records, measure_check

GENDER = "select patients.gender from patients where patients.subject_id = {}"
COUNT = "select count(*) from patients"


def reply(sql: str) -> str:
    return f"```sql\n{sql}\n```"


def test_one_matching_attempt_is_enough(db_path):
    replies = ["no sql here", reply("select broken"), reply("select count(patients.row_id) from patients")]
    assert count_matches(COUNT, replies, db_path, 5) == {"attempts": 3, "ran": 1, "matches": 1}


def test_other_answers_do_not_match(db_path):
    assert count_matches(COUNT, [reply("select count(*) from admissions"), "x"], db_path, 5)["matches"] == 0


def test_order_counts_only_when_the_original_orders(db_path):
    ascending = "select admissions.hadm_id from admissions order by admissions.hadm_id"
    descending = [reply(ascending + " desc")]
    assert count_matches(ascending, descending, db_path, 5)["matches"] == 0
    assert count_matches("select admissions.hadm_id from admissions", descending, db_path, 5)["matches"] == 1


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
