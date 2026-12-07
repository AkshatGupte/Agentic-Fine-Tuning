"""Tests for adapters.py: Spider/EHRSQL mapping, roles, missing SQL, malformed records."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from agentic_pipeline.agents.validation import adapters
from agentic_pipeline.agents.validation.integrity import check_record

SPIDER_RECORD = {
    "db_id": "toy",
    "query": "SELECT name FROM people",
    "question": "List all names.",
    "query_toks": ["SELECT", "name", "FROM", "people"],
    "sql": {"select": [False, []]},  # Spider's parsed AST, not our SQL.
}

EHRSQL_RECORD = {
    "id": "abc123",
    "db_id": "mimic_iii",
    "question": "How many patients?",
    "query": "SELECT COUNT(*) FROM patients",
    "split": "valid",
    "is_impossible": False,
}


def _write(path: Path, data: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


# --- Spider ---------------------------------------------------------------------------


def test_spider_mapping(tmp_path: Path) -> None:
    path = _write(tmp_path / "dev.json", [SPIDER_RECORD, SPIDER_RECORD])
    records = adapters.load_spider(path)
    assert [r["id"] for r in records] == ["spider_dev_0", "spider_dev_1"]
    first = records[0]
    assert first["sql"] == "SELECT name FROM people"
    assert first["question"] == "List all names."
    assert first["db_id"] == "toy"
    assert first["is_impossible"] is False
    assert first["role"] == "test"
    assert first["source"] == "spider"
    assert first["split"] == "dev"
    assert first["original"] == SPIDER_RECORD
    assert check_record(first) == []


@pytest.mark.parametrize(
    ("file_name", "role"),
    [
        ("train_spider.json", "train"),
        ("train_others.json", "train"),
        ("train_sft.json", "train"),
        ("dev.json", "test"),
        ("dev_eval.json", "test"),
    ],
)
def test_spider_role_from_file_name(file_name: str, role: str) -> None:
    assert adapters.spider_role(Path(file_name)) == role


def test_spider_unknown_file_name_requires_role(tmp_path: Path) -> None:
    path = _write(tmp_path / "my_sample.json", [SPIDER_RECORD])
    with pytest.raises(ValueError, match="role"):
        adapters.load_spider(path)
    records = adapters.load_spider(path, role="train")
    assert records[0]["role"] == "train"
    assert records[0]["id"] == "spider_my_sample_0"


def test_spider_invalid_explicit_role(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        adapters.spider_role(Path("dev.json"), role="validation")


def test_spider_file_must_be_a_list(tmp_path: Path) -> None:
    path = _write(tmp_path / "dev.json", {"not": "a list"})
    with pytest.raises(ValueError, match="JSON list"):
        adapters.load_spider(path)


def test_spider_malformed_records_do_not_raise() -> None:
    records = adapters.adapt_spider(["just a string", {"db_id": "toy"}], split="dev", role="test")
    assert records[0]["id"] == "spider_dev_0"
    assert records[0]["original"] == "just a string"
    assert "question" not in records[0] and "sql" not in records[0]
    codes = {issue.code for issue in check_record(records[1])}
    assert codes == {"MISSING_FIELD"}


def test_spider_source_record_not_mutated() -> None:
    source = copy.deepcopy(SPIDER_RECORD)
    records = adapters.adapt_spider([source], split="dev", role="test")
    records[0]["original"]["query"] = "changed"
    assert source == SPIDER_RECORD


# --- EHRSQL ---------------------------------------------------------------------------


def test_ehrsql_mapping_nested_layout(tmp_path: Path) -> None:
    _write(tmp_path / "mimic_iii" / "valid.json", [EHRSQL_RECORD])
    records = adapters.load_ehrsql(tmp_path, "valid")
    record = records[0]
    assert record["id"] == "ehrsql_valid_abc123"
    assert record["sql"] == "SELECT COUNT(*) FROM patients"
    assert record["question"] == "How many patients?"
    assert record["db_id"] == "mimic_iii"
    assert record["is_impossible"] is False
    assert record["role"] == "test"
    assert record["source"] == "ehrsql"
    assert record["split"] == "valid"
    assert record["original"] == EHRSQL_RECORD
    assert check_record(record) == []


def test_ehrsql_flat_kaggle_layout(tmp_path: Path) -> None:
    _write(tmp_path / "train.json", [{**EHRSQL_RECORD, "split": "train"}])
    records = adapters.load_ehrsql(tmp_path, "train")
    assert records[0]["id"] == "ehrsql_train_abc123"
    assert records[0]["role"] == "train"


@pytest.mark.parametrize(("split", "role"), [("train", "train"), ("valid", "test"), ("test", "test")])
def test_ehrsql_roles(split: str, role: str) -> None:
    assert adapters.ehrsql_role(split) == role


def test_ehrsql_unknown_split_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        adapters.load_ehrsql(tmp_path, "dev")


@pytest.mark.parametrize("query", [None, "", "   ", "null", "NULL", "Null"])
def test_ehrsql_missing_sql_markers(query: object) -> None:
    source = {**EHRSQL_RECORD, "query": query, "is_impossible": True}
    record = adapters.adapt_ehrsql([source], "valid")[0]
    assert record["sql"] is None
    assert record["original"]["query"] == query  # Untouched source value.
    assert check_record(record) == []  # Impossible question without SQL is correct.


def test_ehrsql_missing_query_key_means_no_sql() -> None:
    source = {k: v for k, v in EHRSQL_RECORD.items() if k != "query"}
    record = adapters.adapt_ehrsql([source], "valid")[0]
    assert record["sql"] is None
    assert [i.code for i in check_record(record)] == ["ANSWERABLE_MISSING_SQL"]


def test_ehrsql_malformed_records_do_not_raise() -> None:
    records = adapters.adapt_ehrsql([42, {"question": "q"}], "valid")
    assert len(records) == 2
    assert records[0]["original"] == 42
    assert "id" not in records[0]
    missing = {i.message for i in check_record(records[1]) if i.code == "MISSING_FIELD"}
    assert any("'id'" in m for m in missing)
    assert any("'is_impossible'" in m for m in missing)
    assert any("'db_id'" in m for m in missing)


def test_ehrsql_non_string_query_kept_for_integrity() -> None:
    record = adapters.adapt_ehrsql([{**EHRSQL_RECORD, "query": 7}], "valid")[0]
    assert record["sql"] == 7
    assert [i.code for i in check_record(record)] == ["INVALID_FIELD_TYPE"]


def test_ehrsql_source_record_not_mutated() -> None:
    source = copy.deepcopy({**EHRSQL_RECORD, "query": "null"})
    adapters.adapt_ehrsql([source], "valid")
    assert source == {**EHRSQL_RECORD, "query": "null"}
