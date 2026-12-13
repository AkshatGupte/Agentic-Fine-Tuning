"""Unit tests for the Stage B3 held-out train slice."""

from __future__ import annotations

import json

import pytest

from finetuning.train.make_ehrsql_train_slice import accepted_ids, check_count, select_slice, sft_ids


def _line(record_id: str, status: str) -> str:
    return json.dumps({"id": f"ehrsql_train_{record_id}", "status": status})


def test_sft_ids_remove_length_dropped_records() -> None:
    assert sft_ids(["a", "b", "c"], ["b"]) == {"a", "c"}


def test_sft_ids_reject_unknown_dropped_id() -> None:
    with pytest.raises(ValueError, match="not train IDs"):
        sft_ids(["a", "b"], ["z"])


def test_sft_ids_reject_duplicates() -> None:
    with pytest.raises(ValueError, match="Duplicate"):
        sft_ids(["a", "a"], [])


def test_accepted_ids_keep_only_accepted_and_strip_prefix() -> None:
    lines = [_line("a", "accepted"), _line("b", "needs_review"), _line("c", "rejected"), "", _line("d", "accepted")]
    assert accepted_ids(lines) == {"a", "d"}


def test_accepted_ids_reject_other_splits() -> None:
    with pytest.raises(ValueError, match="Not an EHRSQL train"):
        accepted_ids([json.dumps({"id": "ehrsql_valid_x", "status": "accepted"})])


def test_select_slice_is_deterministic_sorted_and_sized() -> None:
    pool = {f"id{i:03d}" for i in range(100)}
    first = select_slice(pool, 10, 42)
    assert first == select_slice(set(sorted(pool, reverse=True)), 10, 42)
    assert first == sorted(first)
    assert len(set(first)) == 10 and set(first) <= pool
    assert first != select_slice(pool, 10, 43)


def test_select_slice_rejects_oversized_request() -> None:
    with pytest.raises(ValueError, match="exceeds pool"):
        select_slice({"a"}, 2, 42)


def test_check_count_stops_on_mismatch() -> None:
    check_count("x", 3, 3)
    with pytest.raises(ValueError, match="expected 4, found 3"):
        check_count("x", 3, 4)
