"""Tests for Phase 3b step 1: ``--save-confidence`` and ``--split train_slice`` (no GPU, no download)."""

from __future__ import annotations

from contextlib import contextmanager
import json
import math
from pathlib import Path
import sqlite3
import sys
from typing import Iterator

import pytest

from finetuning.harness import generate
from finetuning.harness import run_ehrsql_baseline as runner


MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
CONFIG = Path(__file__).resolve().parents[1] / "configs" / "ehrsql.yaml"
GOOD_SQL = "SELECT id FROM records"
QUESTIONS = {"List ids": "SELECT 999", "Unsupported?": "ABSTAIN", "Count ids": "ABSTAIN", "Who is the doctor?": GOOD_SQL}
LINE_KEYS = {"id", "question", "gold_sql", "predicted_sql", "is_impossible", "correct", "valid", "error_type",
             "gold_failed", "unsafe_answer", "unnecessary_abstention", "latency_ms"}
RESULT_KEYS_ABSENT_WITHOUT_FLAG = {"confidence", "slice"}


# ---------------------------------------------------------------- pure helpers in generate.py
def test_summarize_confidence_values() -> None:
    summary = generate.summarize_confidence([-0.1, -2.0, -0.3], [0.5, 1.5, 0.2])
    assert summary["min_token_prob"] == pytest.approx(math.exp(-2.0))
    assert summary["mean_token_logprob"] == pytest.approx(-0.8)
    assert summary["max_token_entropy"] == 1.5
    assert summary["n_tokens"] == 3
    assert tuple(summary) == generate.CONFIDENCE_KEYS


def test_summarize_confidence_empty_and_mismatch() -> None:
    assert generate.summarize_confidence([], []) == {
        "min_token_prob": None, "mean_token_logprob": None, "max_token_entropy": None, "n_tokens": 0}
    with pytest.raises(ValueError, match="same length"):
        generate.summarize_confidence([-1.0], [])


@pytest.mark.parametrize("ids, kept", [([5, 6, 2, 0, 0], 3), ([2, 0], 1), ([5, 6, 7], 3), ([], 0), ([5, 9, 2], 2)])
def test_kept_token_count_includes_first_end_token(ids: list[int], kept: int) -> None:
    assert generate.kept_token_count(ids, {2, 9}) == kept


def test_end_token_ids_merges_model_and_tokenizer() -> None:
    class Config:
        eos_token_id = [151645, 151643]

    class Model:
        generation_config = Config()

    class Tokenizer:
        eos_token_id = 151643

    assert generate.end_token_ids(Model(), Tokenizer()) == {151645, 151643}
    assert generate.end_token_ids(object(), Tokenizer()) == {151643}


# ---------------------------------------------------------------- writer_confidences
def test_writer_confidences_maps_writer_call_to_answered_positions() -> None:
    router, writer = [{"r": 1}] * 4, [{"w": "a"}, {"w": "b"}]
    assert runner.writer_confidences([router, writer], [3.0, None, None, 4.0]) == [{"w": "a"}, None, None, {"w": "b"}]
    assert runner.writer_confidences([router], [None, None, None, None]) == [None] * 4


def test_writer_confidences_refuses_mismatch() -> None:
    with pytest.raises(ValueError, match="do not match"):
        runner.writer_confidences([[{}], [{}]], [None])
    with pytest.raises(ValueError, match="do not match"):
        runner.writer_confidences([[{}], [{}], [{}]], [1.0])


# ---------------------------------------------------------------- load_train_slice
def _record(id_: str, question: str, impossible: bool, split: str) -> dict:
    return {"id": id_, "db_id": "mimic_iii", "question": question, "query": "null" if impossible else GOOD_SQL,
            "split": split, "is_impossible": impossible}


def _fake_data_root(root: Path) -> Path:
    (root / "mimic_iii").mkdir(parents=True)
    with sqlite3.connect(root / "mimic_iii" / "mimic_iii.sqlite") as connection:
        connection.execute("CREATE TABLE records (id INTEGER)")
        connection.execute("INSERT INTO records VALUES (1)")
    valid = [_record("q1", "List ids", False, "valid"), _record("q2", "Unsupported?", True, "valid"),
             _record("q3", "Count ids", False, "valid"), _record("q4", "Who is the doctor?", True, "valid")]
    train = [_record("t1", "List ids", False, "train"), _record("t2", "Count ids", False, "train"),
             _record("t3", "Who is the doctor?", True, "train"), _record("t4", "List ids", False, "train")]
    (root / "mimic_iii" / "valid.json").write_text(json.dumps(valid), encoding="utf-8")
    (root / "mimic_iii" / "train.json").write_text(json.dumps(train), encoding="utf-8")
    return root


def _slice_file(path: Path, ids: list[str]) -> Path:
    path.write_text(json.dumps({"run_name": "slice", "slice_ids": ids}), encoding="utf-8")
    return path


def test_load_train_slice_keeps_slice_order(tmp_path: Path) -> None:
    root = _fake_data_root(tmp_path / "data")
    slice_file = _slice_file(tmp_path / "slice.json", ["t4", "t1"])
    examples, field = runner.load_train_slice(root, slice_file)
    assert [example["id"] for example in examples] == ["t4", "t1"]
    assert field == {"path": str(slice_file), "sha256": runner.sha256_file(slice_file), "source_split": "train", "n": 2}


@pytest.mark.parametrize("ids, message", [(["t1", "zz"], "not in train.json"), (["t1", "t1"], "repeats"),
                                          (["t1", "t3"], "answerable")])
def test_load_train_slice_refuses_bad_slices(tmp_path: Path, ids: list[str], message: str) -> None:
    root = _fake_data_root(tmp_path / "data")
    with pytest.raises(ValueError, match=message):
        runner.load_train_slice(root, _slice_file(tmp_path / "slice.json", ids))


def test_config_has_train_slice_gold_failures() -> None:
    config = runner.load_config(CONFIG)
    assert runner.gold_failure_ids_for_split(config, runner.TRAIN_SLICE) == set()


# ---------------------------------------------------------------- main() with fake models
class FakePeftModel:
    def __init__(self) -> None:
        self.adapter_enabled = True

    @contextmanager
    def disable_adapter(self) -> Iterator[None]:
        self.adapter_enabled = False
        try:
            yield
        finally:
            self.adapter_enabled = True


def _question(prompt: str) -> str:
    return next(question for question in QUESTIONS if question in prompt)


def _texts(prompts: list[str], model: object) -> list[str]:
    router_step = isinstance(model, FakePeftModel) and not model.adapter_enabled
    return [QUESTIONS[_question(prompt)] if router_step else GOOD_SQL for prompt in prompts]


def _fake_confidence(prompt: str, model: object) -> dict:
    step = "router" if isinstance(model, FakePeftModel) and not model.adapter_enabled else "writer"
    return {"min_token_prob": 0.5, "mean_token_logprob": -0.1, "max_token_entropy": float(len(_question(prompt))),
            "n_tokens": 7, "step": step}


def _run_main(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, extra: list[str]) -> tuple[dict, list[dict]]:
    model = FakePeftModel()
    calls = {"plain": 0, "confidence": 0}

    def plain(prompts: list[str], model_: object, tokenizer: object, **kw: object) -> list[str]:
        calls["plain"] += 1
        return _texts(prompts, model_)

    def with_confidence(prompts: list[str], model_: object, tokenizer: object, **kw: object):
        calls["confidence"] += 1
        return _texts(prompts, model_), [_fake_confidence(prompt, model_) for prompt in prompts]

    monkeypatch.setattr(runner, "load_model_and_tokenizer", lambda name, four_bit: ("base", "tokenizer"))
    monkeypatch.setattr(runner, "attach_adapter", lambda base, path: model)
    monkeypatch.setattr(runner, "generate_sql", plain)
    monkeypatch.setattr(runner, "generate_sql_with_confidence", with_confidence)
    adapter = tmp_path / "adapter"
    adapter.mkdir(parents=True, exist_ok=True)
    (adapter / "adapter_info.json").write_text(json.dumps({"model": MODEL, "prompt": "B"}), encoding="utf-8")
    root = tmp_path / "data"
    if not root.exists():
        _fake_data_root(root)
    results = tmp_path / "results"
    argv = ["run", "--config", str(CONFIG), "--prompt", "B", "--data-root", str(root), "--results-dir", str(results),
            "--adapter", str(adapter), *extra]
    monkeypatch.setattr(sys, "argv", argv)
    runner.main()
    (result_file,) = results.glob("*.json")
    (prediction_file,) = (results / "predictions").glob("*.jsonl")
    lines = [json.loads(line) for line in prediction_file.read_text(encoding="utf-8").splitlines()]
    result = json.loads(result_file.read_text(encoding="utf-8"))
    result["_calls"] = calls
    return result, lines


def _strip_volatile(result: dict) -> dict:
    return {key: value for key, value in result.items() if key not in {"measurement", "_calls", "confidence", "adapter"}}


def test_main_without_flag_writes_no_confidence(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    result, lines = _run_main(monkeypatch, tmp_path, [])
    assert result["_calls"] == {"plain": 4, "confidence": 0}             # one call per batch of 1
    assert not RESULT_KEYS_ABSENT_WITHOUT_FLAG & set(result)
    assert all(set(line) == LINE_KEYS for line in lines)


def test_main_with_flag_adds_only_confidence(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    plain_result, plain_lines = _run_main(monkeypatch, tmp_path / "a", [])
    result, lines = _run_main(monkeypatch, tmp_path / "b", ["--save-confidence"])
    assert result["_calls"] == {"plain": 0, "confidence": 4}
    for plain_line, line in zip(plain_lines, lines, strict=True):
        assert set(line) == LINE_KEYS | {"confidence"}
        assert {k: v for k, v in line.items() if k not in {"confidence", "latency_ms"}} == \
            {k: v for k, v in plain_line.items() if k != "latency_ms"}
        assert line["confidence"]["max_token_entropy"] == float(len(line["question"]))
    plain_view = {k: v for k, v in _strip_volatile(plain_result).items() if k not in {"date", "git_commit"}}
    view = {k: v for k, v in _strip_volatile(result).items() if k not in {"date", "git_commit"}}
    assert view == plain_view
    assert result["confidence"]["threshold_statistic"] == "max_token_entropy"
    assert result["confidence"]["n_with_confidence"] == 4
    assert result["confidence"]["step"] == "the run's model"


def test_main_router_with_flag_saves_writer_confidence(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    result, lines = _run_main(monkeypatch, tmp_path, ["--router", "B", "--save-confidence"])
    assert result["_calls"] == {"plain": 0, "confidence": 6}             # 4 router + 2 writer batches
    assert [line["route"] for line in lines] == ["writer", "abstain", "abstain", "writer"]
    for line in lines:
        if line["route"] == "writer":
            assert line["confidence"]["step"] == "writer"
        else:
            assert line["confidence"] is None
    assert result["confidence"]["n_with_confidence"] == 2
    assert result["confidence"]["step"].startswith("writer")


def test_main_train_slice(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    slice_file = _slice_file(tmp_path / "slice.json", ["t2", "t1", "t4"])
    result, lines = _run_main(monkeypatch, tmp_path, ["--split", "train_slice", "--slice", str(slice_file),
                                                      "--save-confidence"])
    assert result["split"] == "train_slice"
    assert result["run_name"].endswith("_adapter_train_slice")
    assert result["slice"]["n"] == 3 and result["slice"]["source_split"] == "train"
    assert [line["id"] for line in lines] == ["t2", "t1", "t4"]
    assert result["n_scored"] == 3 and result["n_correct"] == 3 and result["n_impossible"] == 0
    assert all(line["confidence"]["n_tokens"] == 7 for line in lines)
