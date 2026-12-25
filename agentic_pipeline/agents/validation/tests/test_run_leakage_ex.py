"""Tests for run_leakage_ex.py: EX split by overlap (made-up records only)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from agentic_pipeline.agents.validation import run_leakage_ex as ex


def _line(record_id: str, correct: bool = True, **extra: Any) -> dict[str, Any]:
    return {"id": record_id, "correct": correct, "is_impossible": False, "gold_failed": False, **extra}


def _jsonl(path: Path, records: list[dict[str, Any]]) -> Path:
    path.write_text("".join(json.dumps(record) + "\n" for record in records), encoding="utf-8")
    return path


def _comparison(left: str, split: str) -> dict[str, Any]:
    pairs = [["ehrsql_train_x", f"ehrsql_{split}_a"], ["ehrsql_train_y", f"ehrsql_{split}_a"]]
    question = {"pairs": [], "right": {"answerable": {"matched": 0, "total": 3}}}
    return {"left": left, "right": split, "levels": {"question": question, "sql": {"pairs": pairs}}}


def test_split_counts_and_small_group_flag() -> None:
    correct = {str(i): i < 20 for i in range(40)}
    result = ex.ex_split(correct, {str(i) for i in range(10)} | {"not in this file"})
    assert result["matched"] == {"correct": 10, "n": 10, "ex_percent": 100.0, "too_small": True}
    assert result["other"] == {"correct": 10, "n": 30, "ex_percent": 33.3, "too_small": False}
    assert result["all"]["ex_percent"] == 50.0
    assert ex.ex_split(correct, set())["matched"]["ex_percent"] is None


def test_impossible_lines_are_left_out(tmp_path: Path) -> None:
    path = _jsonl(tmp_path / "p.jsonl", [_line("a"), _line("b", is_impossible=True)])
    assert ex.read_correct(path, "valid", 1) == {"ehrsql_valid_a": True}


@pytest.mark.parametrize(
    ("records", "message"),
    [
        ([_line("a")], "expected 2"),
        ([_line("a"), _line("a")], "duplicate ID"),
        ([_line("a"), _line("b", gold_failed=True)], "gold SQL failed"),
    ],
)
def test_unsuitable_prediction_files_are_refused(tmp_path: Path, records: list[Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        ex.read_correct(_jsonl(tmp_path / "p.jsonl", records), "valid", 2)


def test_report_uses_train_used_and_is_not_overwritten(tmp_path: Path) -> None:
    comparisons = [_comparison("train_used", split) for split in ("valid", "test")]
    leakage = tmp_path / "leakage.json"
    leakage.write_text(json.dumps({"comparisons": comparisons}), encoding="utf-8")
    for files in ex.PREDICTIONS.values():
        for name in files.values():
            _jsonl(tmp_path / name, [_line("a"), _line("b", False), _line("c")])
    argv = ["--leakage-report", str(leakage), "--predictions-dir", str(tmp_path), "--output-dir", str(tmp_path / "out")]
    assert ex.main(argv) == 0
    (path,) = (tmp_path / "out").iterdir()
    adapter = json.loads(path.read_text(encoding="utf-8"))["results"]["valid"]["sql"]["adapter"]
    assert (adapter["matched"]["correct"], adapter["matched"]["n"]) == (1, 1)
    assert (adapter["other"]["correct"], adapter["other"]["n"]) == (1, 2)
    with pytest.raises(FileExistsError):
        ex.main(argv)


def test_missing_train_used_comparison_is_an_error() -> None:
    with pytest.raises(ValueError, match="no train_used"):
        ex.matched_ids({"comparisons": [_comparison("train_full", "valid")]}, "valid")
