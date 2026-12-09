"""Unit tests for removing the Stage B3 slice from the SFT JSONL."""

from __future__ import annotations

import json

import pytest

from finetuning.train.filter_ehrsql_sft_data import filter_lines


def _lines(ids: list[str]) -> list[bytes]:
    return [
        (json.dumps({"id": i, "prompt": f"p {i} é", "completion": "SELECT 1"}, ensure_ascii=False) + "\n").encode()
        for i in ids
    ]


def test_filter_removes_slice_and_keeps_lines_unchanged() -> None:
    lines = _lines(["a", "b", "c", "d", "e"])
    kept = filter_lines(lines, {"b", "d"}, expect_input=5, expect_output=3)
    assert kept == [lines[0], lines[2], lines[4]]


def test_filter_rejects_slice_id_missing_from_file() -> None:
    with pytest.raises(ValueError, match="1 slice IDs are not in"):
        filter_lines(_lines(["a", "b"]), {"a", "z"}, expect_input=2, expect_output=0)


def test_filter_rejects_wrong_input_count() -> None:
    with pytest.raises(ValueError, match="expected 3 records, found 2"):
        filter_lines(_lines(["a", "b"]), {"a"}, expect_input=3, expect_output=1)


def test_filter_rejects_wrong_output_count() -> None:
    with pytest.raises(ValueError, match="Output: expected 2"):
        filter_lines(_lines(["a", "b"]), {"a"}, expect_input=2, expect_output=2)


def test_filter_rejects_duplicates_and_empty_lines() -> None:
    with pytest.raises(ValueError, match="Duplicate"):
        filter_lines(_lines(["a", "a"]), set(), expect_input=2, expect_output=2)
    with pytest.raises(ValueError, match="Empty line 2"):
        filter_lines(_lines(["a"]) + [b"\n"], set(), expect_input=2, expect_output=2)
