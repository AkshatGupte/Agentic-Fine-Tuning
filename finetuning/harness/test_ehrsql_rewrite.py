"""Tests for EHRSQL's official SQL rewrite and Stage B scorer v2 (no GPU, no download)."""

from __future__ import annotations

from pathlib import Path
import sqlite3

import pytest

from finetuning.harness.ehrsql_rewrite import EHRSQL_CURRENT_TIME, rewrite_ehrsql_sql
from finetuning.harness.ehrsql_scorer import ABSTAIN_TOKEN, prepare_sql, score_ehrsql_dataset
from finetuning.harness.rescore_ehrsql import align_predictions, rescored_lines
from finetuning.harness.run_ehrsql_baseline import gold_failure_ids_for_split, scorer_version_from_config

NOW = f"'{EHRSQL_CURRENT_TIME}'"


def test_step1_lowercases() -> None:
    assert rewrite_ehrsql_sql("SELECT A FROM T WHERE X = 'ABC'") == "select a from t where x = 'abc'"


def test_step2_current_time_becomes_fixed_timestamp() -> None:
    out = rewrite_ehrsql_sql("select datetime(current_time,'start of year')")
    assert out == f"select datetime({NOW},'start of year')"


def test_step3_vital_range_replaced_for_one_known_vital() -> None:
    sql = "select x from c where c.valuenum between systolic_bp_lower and systolic_bp_upper"
    assert rewrite_ehrsql_sql(sql) == "select x from c where c.valuenum between 90.0 and 120.0"


def test_step3_two_vitals_or_unknown_vital_left_unchanged() -> None:
    two = "select x where a > heart_rate_lower and a < heart_rate_upper and b > sao2_lower and b < sao2_upper"
    assert rewrite_ehrsql_sql(two) == two
    unknown = "select x where a between foo_lower and foo_upper"
    assert rewrite_ehrsql_sql(unknown) == unknown


def test_step3_needs_space_before_placeholder() -> None:
    sql = "select x where a between(heart_rate_lower)and heart_rate_upper"
    assert rewrite_ehrsql_sql(sql) == sql  # EHRSQL's pattern needs a space or newline before "_lower"


def test_step4_quote_and_operator_fixes() -> None:
    assert rewrite_ehrsql_sql("select 1 where a < = 2 and b = ''x''") == "select 1 where a <= 2 and b = 'x'"


def test_step5_year_and_day_formats() -> None:
    out = rewrite_ehrsql_sql("select strftime('%y',t), strftime('%j',t)")
    assert out == "select strftime('%Y',t), strftime('%J',t)"


def test_step6_now_literal() -> None:
    assert rewrite_ehrsql_sql("select datetime('now')") == f"select datetime({NOW})"


def test_prepare_sql_versions() -> None:
    assert prepare_sql("SELECT 1", 1) == "SELECT 1"
    assert prepare_sql("SELECT 1", 2) == "select 1"
    with pytest.raises(ValueError, match="Unknown EHRSQL scorer version"):
        prepare_sql("SELECT 1", 3)


def _db(tmp_path: Path) -> Path:
    path = tmp_path / "t.sqlite"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE ev (id INTEGER, t TEXT, v REAL)")
        connection.executemany(
            "INSERT INTO ev VALUES (?, ?, ?)",
            [(1, "2105-03-01 10:00:00", 85.0), (2, "2104-05-01 10:00:00", 130.0)],
        )
    return path


def _example(query: str) -> dict:
    return {"id": "q", "query": query, "is_impossible": False}


def test_v2_current_time_gold_has_rows_and_empty_prediction_no_longer_matches(tmp_path: Path) -> None:
    gold = "select id from ev where datetime(t,'start of year') = datetime(current_time,'start of year','-0 year')"
    empty = "select id from ev where 1 = 0"
    v1 = score_ehrsql_dataset([_example(gold)], [empty], _db(tmp_path), scorer_version=1)
    v2 = score_ehrsql_dataset([_example(gold)], [empty], tmp_path / "t.sqlite", scorer_version=2)
    assert v1["n_correct"] == 1   # v1: gold is empty (year 2000), so an empty prediction "matches"
    assert v2["n_correct"] == 0   # v2: gold returns id 1 (year 2105)
    right = score_ehrsql_dataset([_example(gold)], ["SELECT ID FROM EV WHERE T LIKE '2105%'"], tmp_path / "t.sqlite")
    assert right["n_correct"] == 1 and right["scorer_version"] == 2


def test_v2_year_format_and_vital_range_gold_run(tmp_path: Path) -> None:
    db = _db(tmp_path)
    year_gold = "select id from ev where strftime('%y',t) >= '2105'"
    assert score_ehrsql_dataset([_example(year_gold)], ["select 1"], db, scorer_version=2)["outcomes"][0]["valid"]
    vital_gold = "select id from ev where v not between systolic_bp_lower and systolic_bp_upper"
    v1 = score_ehrsql_dataset([_example(vital_gold)], ["select 2"], db, scorer_version=1)
    v2 = score_ehrsql_dataset([_example(vital_gold)], ["select id from ev where id in (1, 2)"], db, scorer_version=2)
    assert v1["n_gold_failed"] == 1
    assert v2["n_gold_failed"] == 0 and v2["n_correct"] == 1


def test_v2_abstention_never_rewritten_or_run(tmp_path: Path) -> None:
    impossible = {"id": "i", "query": "null", "is_impossible": True}
    summary = score_ehrsql_dataset([impossible], [ABSTAIN_TOKEN], _db(tmp_path), scorer_version=2)
    assert summary["n_correct_abstentions"] == 1
    lower = score_ehrsql_dataset([impossible], ["abstain"], tmp_path / "t.sqlite", scorer_version=2)
    assert lower["n_unsafe_answers"] == 1  # only the exact token counts, as in v1


def test_config_versions_select_gold_failure_lists() -> None:
    config = {"evaluation": {"scorer_version": 2,
                             "gold_failure_ids_by_split": {"valid": []},
                             "gold_failure_ids_by_split_v1": {"valid": ["a", "b"]}}}
    assert scorer_version_from_config(config) == 2
    assert gold_failure_ids_for_split(config, "valid") == set()
    assert gold_failure_ids_for_split(config, "valid", 1) == {"a", "b"}
    assert scorer_version_from_config({"evaluation": {}}) == 1


def test_align_and_rescore_keep_order_and_extra_fields() -> None:
    examples = [{"id": "a", "question": "qa"}, {"id": "b", "question": "qb"}]
    lines = [
        {"id": "b", "question": "qb", "predicted_sql": "select 2", "correct": True, "latency_ms": 5.0},
        {"id": "a", "question": "qa", "predicted_sql": "select 1", "correct": False, "latency_ms": 7.0},
    ]
    aligned = align_predictions(examples, lines)
    assert [line["id"] for line in aligned] == ["a", "b"]
    outcome = {"correct": True, "valid": True, "error_type": None, "gold_failed": False,
               "unsafe_answer": False, "unnecessary_abstention": False}
    out = rescored_lines(aligned, [outcome, dict(outcome, correct=False)])
    assert out[0]["correct"] is True and out[0]["latency_ms"] == 7.0
    assert out[1]["correct"] is False and lines[0]["correct"] is True  # originals untouched


def test_align_refuses_missing_extra_or_changed_questions() -> None:
    examples = [{"id": "a", "question": "qa"}]
    with pytest.raises(ValueError, match="1 missing"):
        align_predictions(examples, [])
    with pytest.raises(ValueError, match="1 extra"):
        align_predictions(examples, [{"id": "a", "question": "qa", "predicted_sql": "x"},
                                     {"id": "z", "question": "qz", "predicted_sql": "x"}])
    with pytest.raises(ValueError, match="Question text differs"):
        align_predictions(examples, [{"id": "a", "question": "other", "predicted_sql": "x"}])
