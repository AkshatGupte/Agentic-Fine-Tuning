"""Tests for the E1 SQL filter, on the made-up database."""

from __future__ import annotations

import sqlite3

import pytest

from agentic_pipeline.agents.data_generation.sql_filter import (
    check_sql, extract_sql, filter_sqls, is_blank_result, lacks_named_event, reason_counts, repair_problem, tidy_sql,
)
from agentic_pipeline.agents.validation.leakage import sql_keys

GENDER = "select patients.gender from patients where patients.subject_id = {}"


def reply(sql: str) -> str:
    return f"First I look at the tables.\n```sql\n{sql}\n```\nDone."


def test_extract_takes_the_last_finished_block():
    assert extract_sql(reply("select 1") + reply("select 2")) == "select 2"
    assert extract_sql("```SQL\nselect 3\n```") == "select 3"
    assert extract_sql("```sql\nFinal query:\n```sql\nselect 4\n```") == "select 4"
    assert extract_sql("```sql\nselect 5\n```\nThen ```sql\nselect cut off") == "select 5"
    assert extract_sql("```sql\nselect cut off") is None
    assert extract_sql("```sql\n```") is None
    assert extract_sql("select 1") is None


@pytest.mark.parametrize("raw, tidy", [
    ("SELECT Patients.GENDER\n  FROM patients -- the table\nWHERE x = 1 ;\n", "select patients.gender from patients where x = 1"),
    ("select /* all\nof it */ 1;;", "select 1"),
    ("select 'a  -- b', \"c  /* d */\"  from t", "select 'a  -- b', \"c  /* d */\" from t"),
    ("select 'it''s  ;' ;", "select 'it''s  ;'"),
    ("-- nothing else", ""),
])
def test_tidy(raw, tidy):
    assert tidy_sql(raw) == tidy
    assert tidy_sql(tidy) == tidy


@pytest.mark.parametrize("sql, reason", [
    (GENDER.format(105), None),
    ("with t as (select 5 as x) select t.x from t", None),
    ("delete from patients", "not_one_select"),
    ("select 1; drop table patients", "not_one_select"),
    ("-- only a comment", "no_sql_block"),
    ("select patients.age from patients", "no_such_column"),
    ("select x from nowhere", "no_such_table"),
    ("select from where", "syntax_error"),
    ("select '\ud800'", "invalid_text"),
    (GENDER.format(999999), "blank_result"),
    ("select patients.dod from patients", "blank_result"),
    ("select count(*)>0 from patients", "result_is_one"),
    ("select patients.row_id from patients where patients.row_id <= 1", None),
    ("select count(*) from patients where patients.subject_id < 0", "blank_result"),
])
def test_each_check(db_path, sql, reason):
    assert check_sql(reply(sql), db_path, 5)["reason"] == reason


def test_slow_sql_is_stopped(db_path):
    endless = "with recursive t(x) as (select 1 union all select x + 1 from t) select count(*) from t"
    assert check_sql(reply(endless), db_path, 0.2)["reason"] == "timeout"


def test_current_time_runs_after_the_rewrite_and_the_original_text_is_stored(db_path):
    sql = "select strftime('%y', current_time)"
    outcome = check_sql(reply(sql + " where strftime('%y', current_time) = '2105'"), db_path, 5)
    assert outcome["reason"] is None
    assert "current_time" in outcome["sql"] and "%y" in outcome["sql"]


def test_blank_result():
    assert is_blank_result([]) and is_blank_result([(None,), (0,), (0.0,)])
    assert not is_blank_result([(0,), (3,)])
    assert not is_blank_result([("",)]) and not is_blank_result([("0",)])


def test_filter_keeps_one_query_per_pattern_and_records_every_drop(db_path, styles):
    sqls = [
        GENDER.format(101),
        GENDER.format(102).upper(),  # same pattern: only the case and the value differ
        "select admissions.insurance from admissions",
        "select broken",
        "select patients.subject_id, patients.gender from patients",
    ]
    items = [{"index": i, "prompt": "P", "column_count": 1, "reply": reply(sql)} for i, sql in enumerate(sqls)]
    kept, dropped = filter_sqls(items, db_path, 5, styles.patterns)
    assert kept == [
        {"index": 0, "column_count": 1, "sql": sqls[0], "row_count": 1, "result_columns": 1, "new_pattern": False},
        {"index": 2, "column_count": 1, "sql": sqls[2], "row_count": 3, "result_columns": 1, "new_pattern": True},
    ]
    assert [(d["index"], d["reason"]) for d in dropped] == [
        (1, "duplicate_pattern"), (3, "no_such_column"), (4, "wrong_column_count")]
    assert reason_counts(dropped) == {"duplicate_pattern": 1, "no_such_column": 1, "wrong_column_count": 1}


@pytest.mark.parametrize("sql, message", [
    ("select patients.age from patients", "no such column: patients.age"),
    ("select x from nowhere", "no such table: nowhere"),
    ("select from where", "syntax error"),
    ("select nofunction(1)", "no such function"),
    (GENDER.format(999999), "finds nothing"),
    ("select count(*)>0 from patients", "the number 1"),
    ("select patients.subject_id, patients.gender from patients", "is 2, but it must be 1"),
    ("select 1; select 2", "exactly one select"),
    ("with recursive t(x) as (select 1 union all select x + 1 from t) select count(*) from t", "longer than 0.2 seconds"),
    ("-- only a comment", None),
    ("select '\ud800'", None),
])
def test_the_model_is_told_what_went_wrong(db_path, sql, message):
    _, [drop] = filter_sqls([{"index": 0, "column_count": 1, "reply": reply(sql)}], db_path, 0.2, frozenset())
    problem = repair_problem(drop, 1, 0.2)
    assert problem is None if message is None else message in problem


LISTS = ("select t2.drug from (select subject_id, charttime from diagnoses_icd{}) as t1 join "
         "(select subject_id, drug, startdate from prescriptions{}) as t2 on t1.subject_id = t2.subject_id "
         "where t1.charttime < t2.startdate")
NAMED = " where icd9_code = (select icd9_code from d_icd_diagnoses where short_title = 'toy')"


@pytest.mark.parametrize("sql, lacks", [
    (LISTS.format("", ""), True),
    (LISTS.format(" where strftime('%y',charttime) = '2104'", ""), True),
    (LISTS.format(NAMED, ""), False),
    (LISTS.format("", " where drug = 'toy'"), False),
    ("select drug from (select drug, dense_rank() over (order by count(*) desc) as r from prescriptions group by drug) as t where r <= 3", False),
    ("select patients.gender from patients join admissions on patients.subject_id = admissions.subject_id", False),
    ("not sql ((", False),
])
def test_two_lists_need_a_named_event(sql, lacks):
    assert lacks_named_event(sql) is lacks


def test_a_query_without_a_named_event_is_dropped(db_path):
    sql = ("select t2.hadm_id from (select subject_id from patients) as t1 join "
           "(select subject_id, hadm_id from admissions) as t2 on t1.subject_id = t2.subject_id")
    _, [drop] = filter_sqls([{"index": 0, "column_count": 1, "reply": reply(sql)}], db_path, 5, frozenset())
    assert drop["reason"] == "no_named_event" and repair_problem(drop, 1, 5) is None


def test_a_pattern_kept_earlier_is_a_repeat(db_path):
    item = {"index": 0, "column_count": 1, "reply": reply(GENDER.format(101))}
    earlier = {sql_keys(GENDER.format(102))[1]}
    kept, [drop] = filter_sqls([item], db_path, 5, frozenset(), earlier)
    assert kept == [] and drop["reason"] == "duplicate_pattern" and repair_problem(drop, 1, 5) is None


def test_a_failed_query_does_not_block_its_pattern(db_path):
    items = [{"index": i, "column_count": 1, "reply": reply(GENDER.format(n))} for i, n in enumerate((999999, 101))]
    kept, dropped = filter_sqls(items, db_path, 5, frozenset())
    assert [k["index"] for k in kept] == [1] and dropped[0]["reason"] == "blank_result"


def test_database_is_unchanged(db_path):
    before = db_path.read_bytes()
    for sql in ("delete from patients", "select 1; delete from patients", "with t as (select 1) delete from patients"):
        assert check_sql(reply(sql), db_path, 5)["reason"] is not None
    assert db_path.read_bytes() == before
    with sqlite3.connect(db_path) as connection:
        assert connection.execute("select count(*) from patients").fetchone() == (50,)
