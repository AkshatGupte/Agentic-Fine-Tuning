"""Tests for the E1 prompt builder."""

from __future__ import annotations

import json
import random
import re

import pytest
import yaml

from agentic_pipeline.agents.data_generation.prompts import (
    SQL_ANSWER, build_repair_prompt,
    CONVENTIONS, DIFFICULTIES, QUESTION_STYLES, SqlPromptBuilder, StylePool, build_question_prompt,
    build_round_trip_prompt, load_column_descriptions, load_settings, sample_rows, standard_formats, table_columns, used_columns,
)
from agentic_pipeline.agents.data_generation.sql_filter import tidy_sql
from agentic_pipeline.agents.validation.leakage import sql_keys
from agentic_pipeline.agents.validation.run_leakage import REPO_ROOT, SFT_REPORT, SLICE_FILE
from finetuning.harness.ehrsql_retrieval import build_store, load_store

DATA_ROOT = REPO_ROOT / "data/raw/ehrsql/dataset/ehrsql"
REAL_DB = DATA_ROOT / "mimic_iii/mimic_iii.sqlite"


def test_same_seed_gives_same_prompts_and_each_prompt_stands_alone(db_path, styles, settings):
    first = [SqlPromptBuilder(db_path, styles, settings).build(i) for i in range(10)]
    again = SqlPromptBuilder(db_path, styles, settings)
    assert [again.build(i) for i in range(10)] == first
    assert again.build(7) == first[7]  # a resumed run gets the same prompt without building 0-6
    assert len({item["prompt"] for item in first}) > 1


def test_another_seed_gives_other_prompts(db_path, styles, settings):
    other = {**settings, "seed": settings["seed"] + 1}
    assert [SqlPromptBuilder(db_path, styles, settings).build(i) for i in range(5)] != [
        SqlPromptBuilder(db_path, styles, other).build(i) for i in range(5)]


def test_sql_prompt_holds_every_part(db_path, styles, settings, records):
    queries = {record["id"]: record["query"] for record in records}
    seen = set()
    for index in range(60):
        item = SqlPromptBuilder(db_path, styles, settings).build(index)
        text = item["prompt"]
        seen.add(item["difficulty"])
        assert "CREATE TABLE PATIENTS" in text and CONVENTIONS in text
        assert DIFFICULTIES[item["difficulty"]] in text
        assert "exactly 1 column." in text
        assert len(item["example_ids"]) == 3 and all(queries[i] in text for i in item["example_ids"])
        assert text.count("insert into ") == settings["prompts"]["sample_rows"]
        assert len(item["functions"]) <= settings["prompts"]["max_functions"]
        assert ("**SQL Functions**" in text) == bool(item["functions"])
        assert "Toy question" not in text
        assert "2100 to 2105" in text and f"use {item['year']}." in text and 2100 <= item["year"] <= 2105
        assert "without an explanation" in text and "step by step" not in text
    assert seen == set(DIFFICULTIES)


def test_rows_come_from_the_whole_table(db_path):
    rows = sample_rows(db_path, per_table=5, seed=42)
    assert {table: len(items) for table, items in rows.items()} == {"patients": 5, "admissions": 3}
    positions = [int(re.search(r"values \((\d+),", row).group(1)) for row in rows["patients"]]
    assert max(positions) > 5
    assert "null" in rows["patients"][0] and "'o''toy'" in rows["admissions"][0]
    assert rows == sample_rows(db_path, per_table=5, seed=42)


def test_style_examples_have_different_patterns(styles, records):
    by_id = {record["id"]: record for record in records}
    for seed in range(20):
        drawn = styles.draw(random.Random(seed), 5)
        assert len({sql_keys(by_id[record["id"]]["query"])[1] for record in drawn}) == 5
    with pytest.raises(ValueError, match="Only 5 different patterns"):
        styles.draw(random.Random(0), 6)


def test_excluded_records_are_never_drawn(styles):
    for seed in range(20):
        assert not {"a0", "a1", "b0"} & {r["id"] for r in styles.draw(random.Random(seed), 4, {"a0", "a1", "b0"})}
    with pytest.raises(ValueError, match="Only 4"):
        styles.draw(random.Random(0), 5, {"b0"})


def test_style_store_refuses_other_splits():
    record = {"id": "x", "question": "q", "query": "select 1", "is_impossible": False, "split": "valid"}
    with pytest.raises(ValueError, match="train records only"):
        build_store([record], [], [], expected=None)


def test_used_columns_ignores_text_values():
    descriptions = {"patients": {"gender": "gender", "dod": "death"}, "cost": {"cost": "amount"}}
    sql = "select patients.gender from patients where patients.gender = 'cost dod'"
    assert used_columns(sql, descriptions) == {"patients.gender": "gender"}


def test_question_prompt(styles, settings, records):
    sql = "select patients.gender from patients where patients.subject_id = 7"
    questions = {record["id"]: record["question"] for record in records}
    items = [build_question_prompt(sql, i, styles, load_column_descriptions(), settings) for i in range(60)]
    assert {item["style"] for item in items} == set(QUESTION_STYLES)
    for item in items:
        assert sql in item["prompt"] and "- patients.gender: gender of the patient" in item["prompt"]
        assert all(questions[i] in item["prompt"] for i in item["example_ids"])
        assert "[QUESTION-START]" in item["prompt"] and "[EXPLANATION-END]" in item["prompt"]
    assert items[4] == build_question_prompt(sql, 4, styles, load_column_descriptions(), settings)


def test_round_trip_prompt_leaves_out_the_tested_record(styles, settings, records):
    item = build_round_trip_prompt("Toy question b0?", 0, "SCHEMA", styles, settings, exclude_id="b0")
    assert len(item["example_ids"]) == 5 and "b0" not in item["example_ids"]
    assert records[3]["query"] not in item["prompt"]
    assert item["prompt"].count("Toy question b0?") == 1 and "SCHEMA" in item["prompt"]
    assert "exactly 1 column." in item["prompt"]


def test_round_trip_examples_are_the_most_similar_questions(styles, settings):
    assert build_round_trip_prompt("Toy question b2?", 0, "S", styles, settings)["example_ids"][0] == "b2"


def test_a_hidden_pattern_is_never_shown(styles, records):
    pattern = sql_keys(records[0]["query"])[1]
    shown = styles.closest("Toy question a0?", 5, hidden_pattern=pattern)
    assert [record["id"] for record in shown] == ["b0", "b1", "b2", "b3"]  # a0, a1 and a2 share the pattern


@pytest.mark.parametrize("name, value", [("style_examples", 0), ("column_count", 0), ("sample_rows", "4"), ("max_functions", 99),
                                         ("years", [2105, 2100]), ("years", "2100 to 2105")])
def test_bad_settings_are_refused(tmp_path, name, value):
    settings = load_settings()
    settings["prompts"][name] = value
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump(settings), encoding="utf-8")
    with pytest.raises(ValueError, match=name):
        load_settings(path)


@pytest.mark.skipif(not REAL_DB.is_file(), reason="EHRSQL data is not on this machine")
def test_every_real_column_has_a_description():
    described = {table: list(columns) for table, columns in load_column_descriptions().items()}
    assert described == table_columns(REAL_DB)


@pytest.mark.skipif(not REAL_DB.is_file(), reason="EHRSQL data is not on this machine")
def test_real_style_store_leaves_out_the_slice():
    held_out = set(json.loads(SLICE_FILE.read_text(encoding="utf-8"))["slice_ids"])
    store = load_store(DATA_ROOT, SFT_REPORT, SLICE_FILE)
    assert len(store) == 8459 and not held_out & {record["id"] for record in store}


def test_the_model_sees_standard_time_formats_and_stored_sql_keeps_ehrsql_formats(settings, db_path):
    stored = "select strftime('%y-%m',admissions.admittime) , strftime('%j',current_time) from admissions"
    assert "'%Y-%m'" in standard_formats(stored) and "'%J'" in standard_formats(stored)
    assert tidy_sql(standard_formats(stored)) == stored
    pool = StylePool([{"id": str(n), "question": f"Question {n}?", "query": stored + " limit 1" * n} for n in range(5)])
    texts = [
        SqlPromptBuilder(db_path, pool, settings).build(0)["prompt"],
        build_question_prompt(stored, 0, pool, {}, settings)["prompt"],
        build_round_trip_prompt("Question 9?", 0, "S", pool, settings)["prompt"],
    ]
    for text in texts:
        assert "'%Y-%m'" in text and "%y" not in text and "%j" not in text


def test_repair_prompt_keeps_the_task_and_adds_the_failed_query(db_path, styles, settings):
    item = SqlPromptBuilder(db_path, styles, settings).build(0)
    repair = build_repair_prompt(item, "select strftime('%y',x) from t", "It finds nothing.")
    task = item["prompt"].removesuffix(SQL_ANSWER)
    assert repair["prompt"].startswith(task) and repair["prompt"].endswith(SQL_ANSWER)
    assert repair["prompt"].count("**Answer**") == 1
    assert "strftime('%Y',x)" in repair["prompt"] and "It finds nothing." in repair["prompt"]
    assert {k: v for k, v in repair.items() if k != "prompt"} == {k: v for k, v in item.items() if k != "prompt"}
