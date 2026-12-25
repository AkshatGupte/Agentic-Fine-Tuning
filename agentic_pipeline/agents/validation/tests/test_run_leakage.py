"""Tests for run_leakage.py: set building, report file, command line (made-up records only)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from agentic_pipeline.agents.validation import run_leakage


def _write(path: Path, data: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _ehrsql(record_id: str, split: str, question: str, query: str | None) -> dict[str, Any]:
    return {"id": record_id, "db_id": "mimic_iii", "question": question, "query": query or "null",
            "split": split, "is_impossible": query is None}


@pytest.fixture
def spider_args(tmp_path: Path) -> list[str]:
    train = _write(tmp_path / "in/train_sft.json", [
        {"db_id": "toy", "question": "Private wording?", "query": "SELECT a FROM t WHERE b = 'Secret'"}])
    dev = _write(tmp_path / "in/dev_eval.json", [
        {"db_id": "toy", "question": "private wording", "query": "select a from t where b = 'Secret';"},
        {"db_id": "toy", "question": "Other", "query": "SELECT c FROM t"}])
    return ["--source", "spider", "--train", str(train), "--dev", str(dev), "--output-dir", str(tmp_path / "out")]


def test_ehrsql_sets_use_only_the_trained_records(tmp_path: Path) -> None:
    root = tmp_path / "ehrsql"
    (root / "mimic_iii").mkdir(parents=True)
    (root / "mimic_iii/mimic_iii.sqlite").touch()
    _write(root / "mimic_iii/train.json", [
        _ehrsql("keep", "train", "A", "SELECT 1"), _ehrsql("dropped", "train", "B", "SELECT 2"),
        _ehrsql("slice", "train", "C", "SELECT 3")])
    _write(root / "mimic_iii/valid.json", [_ehrsql("v", "valid", "b", "SELECT 2")])
    _write(root / "mimic_iii/test.json", [_ehrsql("t", "test", "Impossible", None)])
    sft = _write(tmp_path / "sft.json", {"dropped_ids": ["dropped"]})
    held_out = _write(tmp_path / "slice.json", {"slice_ids": ["slice"]})

    sets, inputs = run_leakage.load_ehrsql_sets(root, sft, held_out, expected=1)
    assert [record["id"] for record in sets["train_used"]] == ["ehrsql_train_keep"]
    assert {name: len(records) for name, records in sets.items()} == {
        "train_full": 3, "train_used": 1, "valid": 1, "test": 1}
    assert inputs["train"]["path"] == "mimic_iii/train.json"

    report = run_leakage.build_report("ehrsql", sets, run_leakage.EHRSQL_COMPARISONS, inputs, run_leakage.date.today())
    matched = {(c["left"], c["right"]): c["levels"]["question"]["right"]["all"]["matched"]
               for c in report["comparisons"]}
    assert matched == {("train_used", "valid"): 0, ("train_full", "valid"): 1,
                       ("train_used", "test"): 0, ("train_full", "test"): 0, ("valid", "test"): 0}

    with pytest.raises(ValueError, match="expected 2"):
        run_leakage.load_ehrsql_sets(root, sft, held_out, expected=2)


def test_report_has_counts_hashes_and_no_text(
    spider_args: list[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_leakage.main(spider_args) == 0
    (path,) = (tmp_path / "out").iterdir()
    text = path.read_text(encoding="utf-8")
    report = json.loads(text)
    assert path.name == f"{report['created_at']}_leakage_spider.json"
    (comparison,) = report["comparisons"]
    assert comparison["levels"]["question"]["right"]["all"] == {"matched": 1, "total": 2}
    assert comparison["levels"]["sql"]["pairs"] == [["spider_train_sft_0", "spider_dev_eval_0"]]
    assert report["inputs"]["train"]["path"] == "train_sft.json"
    assert len(report["inputs"]["dev"]["sha256"]) == 64
    for private in ("private", "secret", str(tmp_path).lower()):
        assert private not in text.lower()
    assert "private" not in capsys.readouterr().out.lower()


def test_existing_report_is_never_overwritten(spider_args: list[str], tmp_path: Path) -> None:
    run_leakage.main(spider_args)
    (path,) = (tmp_path / "out").iterdir()
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        run_leakage.main(spider_args)
    assert path.read_bytes() == before


def test_samples_are_printed_on_request(spider_args: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    run_leakage.main([*spider_args, "--show-samples", "3"])
    out = capsys.readouterr().out
    assert "Private wording?" in out and "private wording" in out


@pytest.mark.parametrize("argv", [["--source", "ehrsql"], ["--source", "spider"]])
def test_missing_inputs_are_a_usage_error(argv: list[str]) -> None:
    with pytest.raises(SystemExit):
        run_leakage.parse_args(argv)
