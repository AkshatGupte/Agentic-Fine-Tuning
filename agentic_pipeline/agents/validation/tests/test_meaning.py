"""Tests for version 2: meaning.py, its place in run_validation, run_round_trip.py, run_v2_test.py."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from agentic_pipeline.agents.data_generation import prompts as P
from agentic_pipeline.agents.validation import meaning, noise, run_noise, run_round_trip, run_v2_test, run_validation
from agentic_pipeline.agents.validation.tests.conftest import TOY_DB_ID
from agentic_pipeline.agents.validation.tests.test_run_noise import QUERIES

V2 = Path(run_validation.__file__).with_name("validation_v2.yaml")
FULL = run_v2_test.FULL


def block(sql: str) -> str:
    return f"```sql\n{sql}\n```"


def record(sql: str | None, record_id: str = "r1", source: str = "ehrsql", impossible: bool = False) -> dict:
    return {"id": record_id, "question": "How old is Ana?", "sql": sql, "db_id": TOY_DB_ID, "is_impossible": impossible,
            "role": "train", "source": source, "split": "train", "original": {}}


def validate(records, db_root, tmp_path, version2=None, attempts=None):
    runner, config = run_validation.load_config(run_validation.DEFAULT_CONFIG)
    outputs, _ = run_validation.validate_records(
        records, db_root, config, tmp_path / "run", runner["antipattern_warning_patterns"], version2, attempts)
    return outputs


def codes(output):
    return {item["code"] for item in output["errors"]}


@pytest.fixture
def toy(db_root):
    return db_root / TOY_DB_ID / f"{TOY_DB_ID}.sqlite"


# --- meaning.py ---------------------------------------------------------------------------


def test_ranges_become_numbers():
    sql = "select 1 where x between systolic_bp_lower and systolic_bp_upper"
    assert meaning.replace_ranges(sql) == "select 1 where x between 90.0 and 120.0"
    assert meaning.replace_ranges("select AGE from people") == "select AGE from people"


@pytest.mark.parametrize("sql, code", [
    ("SELECT age FROM people WHERE name = 'Nobody'", "EMPTY_RESULT_REVIEW"),
    ("SELECT max(age) FROM people WHERE id > 9", "EMPTY_RESULT_REVIEW"),
    ("SELECT count(*) FROM people WHERE id > 9", None),  # 0 can be the right answer
    ("SELECT age FROM people WHERE id = 1", None),
    ("SELECT nothing FROM people", "CHECK_INCONCLUSIVE"),
])
def test_result_check(toy, sql, code):
    check = meaning.result_check(sql, toy, ehrsql=False)
    assert [item["code"] for item in check["errors"]] == ([code] if code else [])


def test_round_trip_needs_the_same_answer_and_conditions(toy):
    trip = meaning.RoundTrip({
        "good": [block("SELECT age FROM people WHERE id = 1"), block("SELECT age FROM people WHERE id = 2")],
        "bad": [block("SELECT age FROM people WHERE id = 4")],  # also 41, but another person
        "none": [],
    })
    original = "SELECT age FROM people WHERE id = 2"
    assert trip.check("good", original, toy)["matches"] == 1
    bad = trip.check("bad", original, toy)
    assert bad["matches"] == 0 and bad["errors"][0]["code"] == "ROUND_TRIP_NO_MATCH"
    for name in ("none", "unknown"):
        missing = trip.check(name, original, toy)
        assert missing["status"] == "review" and missing["errors"][0]["code"] == "CHECK_INCONCLUSIVE"


# --- run_validation -----------------------------------------------------------------------


def test_settings_file_adds_to_version_1():
    runner1, config1 = run_validation.load_config(run_validation.DEFAULT_CONFIG)
    runner2, config2 = run_validation.load_config(V2)
    assert config1 == config2 and "version2" not in runner1
    assert {**runner1, "version2": FULL} == runner2


def test_version_1_has_no_new_checks_and_version_2_never_rejects(db_root, tmp_path):
    records = [
        record("SELECT age FROM people WHERE id = 1", "match"),
        record("SELECT age FROM people WHERE id = 2", "no_match"),
        record("SELECT age FROM people WHERE id = 99", "empty"),
        record("SELECT nothing FROM people", "broken"),
        record(None, "impossible", impossible=True),
    ]
    attempts = {name: [block("SELECT age FROM people WHERE id = 1")] for name in ("match", "no_match", "empty", "broken")}
    old = validate(records, db_root, tmp_path / "a")
    new = validate(records, db_root, tmp_path / "b", FULL, attempts)
    assert [o["status"] for o in old] == ["accepted", "accepted", "accepted", "rejected", "accepted"]
    assert [o["status"] for o in new] == ["accepted", "needs_review", "needs_review", "rejected", "accepted"]
    assert all("round_trip" not in output["checks"] for output in old)
    assert codes(new[1]) == {"ROUND_TRIP_NO_MATCH"}
    assert codes(new[2]) == {"EMPTY_RESULT_REVIEW", "ROUND_TRIP_NO_MATCH"}
    assert new[3]["checks"]["round_trip"]["status"] == "skipped"
    assert new[4]["checks"].keys() == old[4]["checks"].keys()


def test_missing_attempts_are_never_accepted(db_root, tmp_path):
    output = validate([record("SELECT age FROM people WHERE id = 1")], db_root, tmp_path, FULL)[0]
    assert output["status"] == "needs_review" and codes(output) == {"CHECK_INCONCLUSIVE"}


def test_range_fix_stops_the_false_rejection_and_keeps_the_record(db_root, tmp_path):
    sql = "SELECT name FROM people WHERE age + 60 between systolic_bp_lower and systolic_bp_upper"
    given = record(sql)
    assert validate([given], db_root, tmp_path / "a")[0]["status"] == "rejected"
    output = validate([given], db_root, tmp_path / "b", run_v2_test.LOCAL)[0]
    assert output["status"] == "accepted" and output["record"]["sql"] == sql
    assert "NORMAL_RANGES_REPLACED" in {item["code"] for item in output["warnings"]}
    spider = validate([record(sql, source="spider")], db_root, tmp_path / "c", run_v2_test.LOCAL)[0]
    assert spider["status"] == "rejected"


# --- run_round_trip -----------------------------------------------------------------------


class FakeModel:
    revision = "fake"

    def __init__(self, fail_after: int | None = None) -> None:
        self.calls, self.fail_after = 0, fail_after

    def generate(self, prompts, samples, max_new_tokens, seed):
        if self.calls == self.fail_after:
            raise RuntimeError("stopped")
        self.calls += 1
        return [[block("SELECT age FROM people WHERE id = 1")] * samples for _ in prompts]


def train_records():
    return [{"id": f"ehrsql_train_{i}", "question": question, "sql": sql, "db_id": TOY_DB_ID}
            for i, (question, sql) in enumerate(QUERIES)]


def test_prompts_hide_the_question_itself_and_its_pattern():
    train = train_records()
    store = [{"id": r["id"].removeprefix("ehrsql_train_"), "question": r["question"], "query": r["sql"]} for r in train]
    items = run_round_trip.build_items([train[0]["id"]], train, store, "schema", P.load_settings())
    assert items[0]["example_ids"] and not {"0", "1"} & set(items[0]["example_ids"])  # 1 has the same pattern
    with pytest.raises(ValueError, match="1 are unknown"):
        run_round_trip.build_items(["other"], train, store, "schema", P.load_settings())


def test_round_trip_run_resumes(tmp_path):
    ids, items = ["a", "b", "c"], [{"index": i, "prompt": str(i)} for i in range(3)]
    settings = P.load_settings()
    with pytest.raises(RuntimeError):
        run_round_trip.run(tmp_path, ids, items, settings, {}, lambda: FakeModel(fail_after=1))
    model = FakeModel()
    summary = run_round_trip.run(tmp_path, ids, items, settings, {}, lambda: model)
    assert model.calls == 2 and summary["attempts"] == 9 and summary["attempts_without_sql"] == 0
    assert set(run_round_trip.load_attempts(tmp_path)) == set(ids)
    with pytest.raises(ValueError, match="other questions"):
        run_round_trip.run(tmp_path, ["a", "b", "d"], items, settings, {}, FakeModel)


# --- run_v2_test --------------------------------------------------------------------------


def test_v2_test_from_pairs_to_report(db_root, tmp_path, monkeypatch):
    records = [r for r in train_records() if "name =" not in r["sql"]]
    out = tmp_path / "v2"
    plan = run_v2_test.prepare(out, records, {records[0]["id"]}, db_root, base=4)
    pairs = run_noise.read_lines(out / "pairs.jsonl")
    clean = {pair["base_id"]: pair for pair in pairs if pair["error"] == "clean"}
    assert len(clean) == 4 and records[0]["id"] not in clean
    questions = {r["id"]: r["question"] for r in records}
    assert all(questions[pair["question_id"]] == pair["question"] for pair in pairs)
    assert all(pair["question_id"] in clean for pair in pairs if pair["error"] == "random_question")
    assert set(plan["question_ids"]) == {pair["question_id"] for pair in pairs}

    run_noise.run_filters(out, {"ehrsql": db_root})
    run_v2_test.run_version(out, "v2_local", db_root)
    assert run_v2_test.report(out)["targets"] is None
    sql_of = {r["id"]: r["sql"] for r in records}
    attempts = {value: [block(sql_of[value])] * 3 for value in plan["question_ids"]}  # a perfect model
    with pytest.raises(ValueError, match="no attempts"):
        run_v2_test.run_version(out, "v2_full", db_root, {})
    run_v2_test.run_version(out, "v2_full", db_root, attempts)
    sizes = run_v2_test.write_review(out, per_group=2)
    with (out / "review.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == sum(sizes.values()) and "status" not in rows[0]
    marked = out / "marked.csv"
    with marked.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, rows[0])
        writer.writeheader()
        writer.writerows({**row, "correct (y/n)": "y"} for row in rows)
    result = run_v2_test.report(out, marked)
    numbers = result["numbers"]
    assert numbers["false_alarms"]["v2_full"]["stopped"] == 0
    assert numbers["caught_by_group"]["pairing"]["v2_full"]["percent"] == 100.0
    assert set(result["targets"]) == {"v2_full"}
    assert result["targets"]["v2_full"]["clean"]["met"] and result["targets"]["v2_full"]["structure"]["met"]
    run_v2_test.run_version(out, "v2_api", db_root, attempts)
    again = run_v2_test.report(out)
    assert again["targets"]["v2_api"] == again["targets"]["v2_full"]
    assert result["hand_check"]["accepted"] == {"correct": 2, "wrong": 0}
    text = json.dumps(result)
    assert not any(question in text or sql in text for question, sql in QUERIES)


def test_targets_are_those_of_the_spec():
    def numbers(structure, meaning_, pairing, clean):
        part = lambda hits: {"v2_full": {"stopped": hits, "total": 1000}}
        return {"caught_by_group": {"structure": part(structure), "meaning": part(meaning_), "pairing": part(pairing)},
                "false_alarms": part(clean)}
    assert run_v2_test.target_results(numbers(1000, 850, 900, 400))["all_met"]
    for values in ((999, 850, 900, 400), (1000, 849, 900, 400), (1000, 850, 899, 400), (1000, 850, 900, 401)):
        assert not run_v2_test.target_results(numbers(*values))["all_met"]
    assert set(noise.GROUPS) | {"clean"} == set(run_v2_test.TARGETS)
