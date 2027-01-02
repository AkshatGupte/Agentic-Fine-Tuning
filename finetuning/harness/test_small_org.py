"""Tests for the small-organization evaluation and report (toy database, fake model)."""

from __future__ import annotations

import json
import sqlite3

import numpy as np
import pytest

from finetuning.harness import run_small_org, small_org_report as report


@pytest.fixture
def toy(tmp_path):
    path = tmp_path / "toy.sqlite"
    with sqlite3.connect(path) as connection:
        connection.execute("create table t (a int)")
        connection.executemany("insert into t values (?)", [(1,), (2,), (3,)])
    connection.close()
    examples = [{"id": f"v{i}", "question": f"question {i}", "query": f"select a from t where a = {i}", "is_impossible": False}
                for i in (1, 2, 3)]
    return path, examples


def test_evaluate_scores_and_resumes(tmp_path, toy):
    path, examples = toy
    asked = []

    def generate(prompts):
        asked.extend(prompts)
        return ["```sql\nselect a from t where a = 1\n```" if "question 1" in prompt else "select nothing from t" for prompt in prompts]

    target = tmp_path / "draw1_A.jsonl"
    run_small_org.evaluate(target, examples[:1], "schema", path, generate, 2)
    with target.open("a") as file:
        file.write('{"id": "v2", "cor')
    assert run_small_org.evaluate(target, examples, "schema", path, generate, 2)["answered"] == 2
    saved = [json.loads(line) for line in target.read_text().splitlines()]
    assert [(line["id"], line["correct"], line["valid"]) for line in saved] == [("v1", True, True), ("v2", False, False), ("v3", False, False)]
    assert len(asked) == 3


def test_evaluate_stops_if_reference_sql_fails(tmp_path, toy):
    path, examples = toy
    with pytest.raises(ValueError, match="reference SQL"):
        run_small_org.evaluate(tmp_path / "x.jsonl", [{**examples[0], "query": "select z from t"}], "s", path, lambda p: ["select 1"] * len(p))


def test_compare_averages_draws_and_gives_an_interval():
    first = np.array([[1, 1, 0, 0], [1, 1, 1, 0]], dtype=bool)
    second = np.array([[1, 0, 0, 0], [0, 0, 1, 0]], dtype=bool)
    result = report.compare(first, second, np.ones((2, 4), dtype=bool), np.random.default_rng(0), 2000)
    assert result["per_draw"] == [25.0, 50.0] and result["average"] == 37.5
    assert result["interval_95"][0] < 37.5 < result["interval_95"][1]
    same = report.compare(first, first, np.ones((2, 4), dtype=bool), np.random.default_rng(0), 100)
    assert same["interval_95"] == [0.0, 0.0]


@pytest.mark.parametrize(("per_draw", "interval", "text"), [
    ([1, 2, 3], [0.5, 4], "generated pairs help"),
    ([1, 2, 3], [-0.5, 4], "no clear effect"),
    ([1, -1, 9], [0.5, 4], "no clear effect"),
    ([-1, -2, -3], [-4, -1], "generated pairs hurt"),
])
def test_conclusion_follows_the_rules(per_draw, interval, text):
    assert report.conclusion({"per_draw": per_draw, "interval_95": interval}) == text


def make_case(draws=3):
    valid = {f"v{i}": f"select a from t where a = {i}" if i < 20 else f"select b from t where b > {i}" for i in range(40)}
    real = {"r1": "select a from t where a = 99", "r2": "select c from t"}
    plan = {"models": {f"draw{d}_{letter}": {"ids": ids, "sha256": "x"} for d in (1, 2, 3)
                       for letter, ids in {"A": ["r2"], "B": ["r2", "g"], "C": ["r2", "r1"]}.items()}}
    good = {"A": 5, "B": 25, "C": 30}
    answers = {f"draw{d}_{letter}": {item: {"correct": n < count, "valid": True} for n, item in enumerate(valid)}
               for d in range(1, draws + 1) for letter, count in good.items()}
    return plan, answers, valid, real


def test_report_counts_and_unseen_patterns():
    result = report.build_report(*make_case(), resamples=500)
    everything, unseen = result["groups"]["all"], result["groups"]["unseen_pattern"]
    assert everything["correct_per_draw"] == {"A": [5] * 3, "B": [25] * 3, "C": [30] * 3}
    assert everything["differences"]["B minus A"]["average"] == 50.0
    assert unseen["questions_per_draw"] == [20] * 3  # the "a = value" pattern is among C's real pairs
    assert unseen["correct_per_draw"] == {"A": [0] * 3, "B": [5] * 3, "C": [10] * 3}
    assert result["conclusion"] == "generated pairs help"
    assert "select" not in json.dumps(result)


def test_report_stays_open_until_three_draws():
    assert report.build_report(*make_case(draws=1), resamples=100)["conclusion"] == "open: 1 of 3 draws"


def test_report_refuses_missing_questions():
    plan, answers, valid, real = make_case()
    del answers["draw2_B"]["v3"]
    with pytest.raises(ValueError, match="draw2_B"):
        report.build_report(plan, answers, valid, real, resamples=10)
