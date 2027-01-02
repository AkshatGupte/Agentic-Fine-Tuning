"""Tests for the small-organization training files (made-up data, no tokenizer)."""

from __future__ import annotations

from collections import Counter
import csv
import json
from pathlib import Path
import random

import pytest

from finetuning.train import make_small_org_data as data

STORE = [{"id": f"r{i:03}", "question": f"real {i}?", "query": f"select {i}", "q_tag": "x"} for i in range(50)]
GENERATED = [{"id": f"g{i}", "question": f"made {i}?", "query": f"select {i} + 1"} for i in range(4)]


def make(out: Path, generated=GENERATED, length=lambda record: 10):
    return data.prepare(out, STORE, generated, "CREATE TABLE a (b)", length, 2048, real=6, lines=32, draws=(1, 2))


def lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_sets_differ_only_in_the_added_pairs(tmp_path):
    models = make(tmp_path / "x")["models"]
    for draw in (1, 2):
        a, b, c = (models[f"draw{draw}_{name}"]["ids"] for name in "ABC")
        assert a == b[:6] == c[:6]
        assert b[6:] == ["g0", "g1", "g2", "g3"]
        assert len(set(c)) == 10 and all(item.startswith("r") for item in c)
    assert models["draw1_A"]["ids"] != models["draw2_A"]["ids"]


def test_every_model_trains_on_the_same_number_of_lines(tmp_path):
    plan = make(tmp_path / "x")
    for name, model in plan["models"].items():
        records = lines(tmp_path / "x" / f"{name}.jsonl")
        counts = Counter(record["id"] for record in records)
        assert len(records) == 32 and set(counts) == set(model["ids"])
        assert max(counts.values()) - min(counts.values()) <= 1
        assert set(records[0]) == {"id", "prompt", "completion"}


def test_files_are_the_same_every_time_and_never_overwritten(tmp_path):
    assert make(tmp_path / "x") == make(tmp_path / "y")
    with pytest.raises(FileExistsError):
        make(tmp_path / "x")


def test_too_long_generated_pair_is_left_out_of_b_and_c(tmp_path):
    plan = make(tmp_path / "x", length=lambda record: 3000 if "made 2?" in record["prompt"] else 10)
    assert plan["too_long_generated"] == 1
    assert len(plan["models"]["draw1_B"]["ids"]) == len(plan["models"]["draw1_C"]["ids"]) == 9


def test_fill_is_exact():
    assert len(data.fill(STORE, 960, random.Random(0))) == 960


def write_review(folder: Path, rows: list[list[str]]) -> Path:
    folder.mkdir()
    pairs = [{"id": f"p{i}", "question": f"q{i}", "sql": f"select {i}"} for i in range(3)]
    (folder / "pairs.jsonl").write_text("".join(json.dumps(pair) + "\n" for pair in pairs))
    with (folder / "review.csv").open("w", newline="") as file:
        csv.writer(file).writerows([["mark", "question", "sql", "id"], *rows])
    return folder / "review.csv"


def test_collect_approved_reads_both_layouts(tmp_path):
    plain = write_review(tmp_path / "a", [["yes", "q0", "select 0", "p0"], ["no", "q1", "select 1", "p1"]])
    assert data.collect_approved([plain]) == [{"id": "p0", "question": "q0", "query": "select 0"}]
    reasons = write_review(tmp_path / "b", [["n", "A", "q0", "select 0", "p0"], ["Y", "", "q2", "select 2", "p2"]])
    assert [pair["id"] for pair in data.collect_approved([reasons])] == ["p2"]


@pytest.mark.parametrize("row", [["", "q0", "select 0", "p0"], ["y", "q0", "select 0", "unknown"]])
def test_collect_approved_stops_on_an_unclear_row(tmp_path, row):
    with pytest.raises(ValueError, match="row 2"):
        data.collect_approved([write_review(tmp_path / "a", [row])])


def test_config_keeps_the_frozen_settings():
    small, frozen = (data.load_config(Path(f"finetuning/configs/{name}.yaml")) for name in ("train_small_org", "train_ehrsql_qlora"))
    changed = {key for key in frozen if small.get(key) != frozen[key]}
    assert small.keys() == frozen.keys() and changed == {"num_train_epochs", "save_steps", "data_file", "output_dir"}
    assert data.LINES / small["gradient_accumulation_steps"] * small["num_train_epochs"] == 60
