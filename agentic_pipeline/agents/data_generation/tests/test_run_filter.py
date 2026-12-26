"""Tests for the validation and leakage filter, on the made-up database."""

from __future__ import annotations

import csv
import json
import shutil

import pytest

from agentic_pipeline.agents.data_generation import run_filter
from agentic_pipeline.agents.data_generation.run_filter import (
    load_references, remove_repeats, run, shared_patterns, split_by_status, to_records, write_review,
)
from agentic_pipeline.agents.validation import adapters, integrity
from agentic_pipeline.agents.validation.leakage import prepare

ONE = "select patients.gender from patients where patients.subject_id = {}"


def pair(index, question, sql):
    return {"index": index, "question": question, "sql": sql, "new_pattern": True, "difficulty": "Simple"}


def reference(name, question, sql, impossible=False):
    return {"id": name, "db_id": "mimic_iii", "question": question, "sql": sql, "is_impossible": impossible}


@pytest.fixture
def references():
    return {
        "valid": [reference("v1", "Gender of patient 101?", ONE.format(101)),
                  reference("v2", "What is the weather?", None, impossible=True)],
        "slice": [reference("s1", "Gender of patient 102?", ONE.format(102))],
        "train": [reference("t1", "Gender of patient 103?", ONE.format(103))],
    }


def test_records_pass_the_integrity_check():
    records = to_records([pair(3, "How many patients?", "select count(*) from patients")], "pilot")
    assert records[0]["id"] == "generated_pilot_3" and records[0]["original"]["difficulty"] == "Simple"
    assert integrity.check_record(records[0]) == []


def test_only_accepted_records_go_on():
    record = to_records([pair(0, "q", "s")], "r")[0]
    outputs = [{"status": status, "record": record, "errors": [{"code": "E"}], "warnings": [{"code": "W"}]}
               for status in ("accepted", "needs_review", "rejected")]
    accepted, dropped = split_by_status(outputs)
    assert len(accepted) == 1
    assert [(d["reason"], d["codes"]) for d in dropped] == [("needs_review", ["E", "W"]), ("rejected", ["E", "W"])]


def test_every_kind_of_repeat_is_dropped(references):
    records = to_records([
        pair(0, "gender of  patient 101", "select 1"),                    # valid question, other spelling
        pair(1, "A new wording?", ONE.format(101)),                       # valid SQL
        pair(2, "What is the weather", "select 2"),                       # impossible valid question
        pair(3, "Another wording?", ONE.format(102)),                     # slice SQL
        pair(4, "Gender of patient 103?", "select 3"),                    # train question
        pair(5, "Gender of patient 110?", ONE.format(110)),               # new: only the pattern is shared
        pair(6, "gender of patient 110", "select 4"),                     # question of pair 5
        pair(7, "Yet another wording?", ONE.format(110)),                 # SQL of pair 5
    ], "r")
    prepared = {name: prepare(items) for name, items in references.items()}
    kept, dropped = remove_repeats(records, prepared)
    assert [record["id"] for record in kept] == ["generated_r_5"]
    assert [item["reason"] for item in dropped] == [
        "valid_question", "valid_sql", "valid_question", "slice_sql", "train_question",
        "generated_question", "generated_sql"]
    assert shared_patterns(kept, prepared["valid"]) == 1


def test_a_dropped_record_does_not_block_a_later_one(references):
    records = to_records([pair(0, "Same words?", ONE.format(101)), pair(1, "Same words?", ONE.format(120))], "r")
    kept, _ = remove_repeats(records, {name: prepare(items) for name, items in references.items()})
    assert [record["id"] for record in kept] == ["generated_r_1"]


def test_review_sheet(tmp_path):
    records = to_records([pair(i, f"Question {i}, \"quoted\"?", "select 1") for i in range(9)], "r")
    assert write_review(tmp_path / "a.csv", records, 4, 42) == 4
    assert write_review(tmp_path / "b.csv", records, 4, 42) == 4
    assert (tmp_path / "a.csv").read_bytes() == (tmp_path / "b.csv").read_bytes()
    rows = list(csv.reader((tmp_path / "a.csv").open(encoding="utf-8", newline="")))
    assert len(rows) == 5 and all(row[0] == "" and row[1].startswith("Question") for row in rows[1:])
    assert write_review(tmp_path / "c.csv", records, 50, 42) == 9


def test_references_never_include_test(tmp_path, monkeypatch):
    splits = []

    def load(data_root, split):
        splits.append(split)
        return [{"id": f"ehrsql_{split}_{n}"} for n in range(3)]

    monkeypatch.setattr(adapters, "load_ehrsql", load)
    slice_file = tmp_path / "slice.json"
    slice_file.write_text(json.dumps({"slice_ids": ["1"]}))
    sets = load_references(tmp_path, slice_file)
    assert sorted(splits) == ["train", "valid"]
    assert [r["id"] for r in sets["slice"]] == ["ehrsql_train_1"] and len(sets["train"]) == 2
    slice_file.write_text(json.dumps({"slice_ids": ["1", "99"]}))
    with pytest.raises(ValueError, match="1 of 2"):
        load_references(tmp_path, slice_file)


def test_whole_filter_with_the_real_validation_agent(tmp_path, db_path, references, settings, monkeypatch):
    monkeypatch.setattr(run_filter, "git_commit", lambda: "test")
    db_root = tmp_path / "db"
    (db_root / "mimic_iii").mkdir(parents=True)
    shutil.copy(db_path, db_root / "mimic_iii/mimic_iii.sqlite")
    run_dir = tmp_path / "pilot"
    run_dir.mkdir()
    pairs = [
        pair(0, "How many patients are there?", "select count(*) from patients"),
        pair(1, "What is the age of the patients?", "select patients.age from patients"),   # no such column
        pair(2, "What is the gender of patient 101?", ONE.format(101)),                      # valid SQL
    ]
    (run_dir / "generated.jsonl").write_text("".join(json.dumps(item) + "\n" for item in pairs))
    summary = run(run_dir, db_root, references, settings)
    assert summary["counts"] == {"generated": 3, "after_validation": 2, "final_pairs": 1}
    assert summary["validation_status"] == {"accepted": 2, "rejected": 1}
    assert summary["leakage_reasons"] == {"valid_sql": 1}
    final = [json.loads(line) for line in (run_dir / "pairs.jsonl").read_text().splitlines()]
    assert [record["id"] for record in final] == ["generated_pilot_0"]
    assert integrity.check_record(final[0]) == []
    assert "patients" not in (run_dir / "summary_filter.json").read_text()
    with pytest.raises(FileExistsError, match="already filtered"):
        run(run_dir, db_root, references, settings)


def test_empty_run(tmp_path, references, settings, monkeypatch):
    monkeypatch.setattr(run_filter, "git_commit", lambda: "test")
    (tmp_path / "generated.jsonl").write_text("")
    assert run(tmp_path, tmp_path, references, settings)["counts"]["final_pairs"] == 0
