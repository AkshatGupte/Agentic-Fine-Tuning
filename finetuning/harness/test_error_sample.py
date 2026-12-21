"""Tests for the error-analysis sampler (LOG 2026-12-21); no model, no database, no test data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from finetuning.harness import error_sample as es


def line(qid: str, impossible: bool, correct: bool, sql: str = "SELECT 1") -> dict:
    return {"id": qid, "question": f"q {qid}", "gold_sql": None if impossible else "SELECT 1",
            "predicted_sql": sql, "is_impossible": impossible, "correct": correct,
            "error_type": None if correct else ("unsafe_answer" if impossible else "wrong_result"),
            "unsafe_answer": impossible and sql != "ABSTAIN"}


def make_file(tmp_path: Path, n_wrong: int, n_unsafe: int) -> Path:
    lines = ([line(f"w{i:03d}", False, False) for i in range(n_wrong)]
             + [line("ok", False, True), line("abst", False, False, "ABSTAIN"), line("imp_ok", True, True, "ABSTAIN")]
             + [line(f"u{i:03d}", True, False) for i in range(n_unsafe)])
    path = tmp_path / "pred.jsonl"
    path.write_text("".join(json.dumps(l) + "\n" for l in lines), encoding="utf-8")
    return path


def test_piles_exclude_correct_and_abstentions(tmp_path: Path) -> None:
    ans, imp = es.piles(es.load_lines(make_file(tmp_path, 3, 2)))
    assert sorted(l["id"] for l in ans) == ["w000", "w001", "w002"]
    assert sorted(l["id"] for l in imp) == ["u000", "u001"]


def test_twenty_plus_twenty_and_reproducible(tmp_path: Path) -> None:
    path = make_file(tmp_path, 50, 60)
    a, b = es.build_sample(path, "valid", "x"), es.build_sample(path, "valid", "x")
    assert [i["id"] for i in a["items"]] == [i["id"] for i in b["items"]]
    assert [i["pile"] for i in a["items"]].count("answerable") == 20
    assert [i["pile"] for i in a["items"]].count("impossible") == 20
    assert a["pile_sizes"] == {"answerable_failures": 50, "impossible_answered": 60}
    assert all(i["cause"] is None for i in a["items"])


def test_small_pile_takes_all(tmp_path: Path) -> None:
    sample = es.build_sample(make_file(tmp_path, 5, 0), "valid", "x")
    assert len(sample["items"]) == 5


def test_draw_independent_of_file_order(tmp_path: Path) -> None:
    pile = [line(f"w{i:03d}", False, False) for i in range(30)]
    assert [l["id"] for l in es.draw(pile)] == [l["id"] for l in es.draw(list(reversed(pile)))]


def test_summarize_counts_and_checks(tmp_path: Path) -> None:
    sample = es.build_sample(make_file(tmp_path, 2, 1), "valid", "x")
    sample["items"][0]["cause"], sample["items"][1]["cause"] = "schema", "schema"
    sample["items"][2]["cause"] = "not_in_database"
    assert es.summarize(sample) == {"answerable": {"schema": 2}, "impossible": {"not_in_database": 1}}
    sample["items"][2]["cause"] = "schema"  # answerable cause on an impossible item
    with pytest.raises(ValueError, match="not in the impossible list"):
        es.summarize(sample)
    sample["items"][2]["cause"] = "other"
    with pytest.raises(ValueError, match="needs a note"):
        es.summarize(sample)


def test_main_refuses_test_overwrite_and_bad_label(tmp_path: Path) -> None:
    path = make_file(tmp_path, 3, 3)
    with pytest.raises(SystemExit, match="allow-test"):
        es.main(["sample", "--split", "test", "--label", "x", "--predictions", str(path), "--output-dir", str(tmp_path)])
    with pytest.raises(SystemExit, match="label"):
        es.main(["sample", "--split", "valid", "--label", "a/b", "--predictions", str(path)])
    argv = ["sample", "--split", "valid", "--label", "x", "--predictions", str(path), "--output-dir", str(tmp_path)]
    out = es.main(argv)
    assert out.with_suffix(".md").exists()
    with pytest.raises(SystemExit, match="overwrite"):
        es.main(argv)
