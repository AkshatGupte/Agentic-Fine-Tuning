"""Tests for the Stage B3 ``--adapter`` option of run_ehrsql_baseline.py (no GPU, no download)."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import sys
import types

import pytest

from finetuning.harness import run_ehrsql_baseline as runner


MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
CONFIG = Path(__file__).resolve().parents[1] / "configs" / "ehrsql.yaml"


def _write_adapter(directory: Path, **overrides: object) -> Path:
    info = {"model": MODEL, "prompt": "B", "n_training_examples": 8459, "data_file": "x.jsonl", "git_commit": "abc1234"}
    info.update(overrides)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "adapter_info.json").write_text(json.dumps(info), encoding="utf-8")
    return directory


def test_load_adapter_info_accepts_matching_adapter(tmp_path: Path) -> None:
    info = runner.load_adapter_info(_write_adapter(tmp_path / "a"), MODEL, "B")
    assert info["n_training_examples"] == 8459


def test_load_adapter_info_refuses_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="adapter_info.json"):
        runner.load_adapter_info(tmp_path, MODEL, "B")


def test_load_adapter_info_refuses_other_model(tmp_path: Path) -> None:
    adapter = _write_adapter(tmp_path / "a", model="Qwen/Qwen2.5-Coder-7B-Instruct")
    with pytest.raises(ValueError, match="trained for model"):
        runner.load_adapter_info(adapter, MODEL, "B")


def test_load_adapter_info_refuses_other_prompt(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Prompt 'B', run uses Prompt 'A'"):
        runner.load_adapter_info(_write_adapter(tmp_path / "a"), MODEL, "A")


def test_run_identity_without_adapter_keeps_stage_b2_values() -> None:
    assert runner.run_identity("B", MODEL, "valid", False, None, None) == (
        "stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid",
        "B2",
        None,
    )
    assert runner.run_identity("A", MODEL, "test", True, None, None)[0] == (
        "stageb2_ehrsql_mimic_iii_promptA_qwen2.5-coder-1.5b_test_smoke"
    )


def test_run_identity_with_adapter(tmp_path: Path) -> None:
    info = {"n_training_examples": 8459, "data_file": "x.jsonl", "git_commit": "abc1234", "other": 1}
    name, step, field = runner.run_identity("B", MODEL, "valid", False, tmp_path, info)
    assert name == "stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_valid"
    assert step == "B3"
    assert field == {"path": str(tmp_path), "n_training_examples": 8459, "data_file": "x.jsonl", "git_commit": "abc1234"}


def test_attach_adapter_uses_peft_and_sets_eval(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[tuple[object, str]] = []

    class FakePeftModel:
        def __init__(self) -> None:
            self.evaluated = False

        @classmethod
        def from_pretrained(cls, model: object, path: str) -> "FakePeftModel":
            calls.append((model, path))
            return cls()

        def eval(self) -> None:
            self.evaluated = True

    monkeypatch.setitem(sys.modules, "peft", types.SimpleNamespace(PeftModel=FakePeftModel))
    wrapped = runner.attach_adapter("base-model", tmp_path)
    assert calls == [("base-model", str(tmp_path))]
    assert wrapped.evaluated


def _fake_data_root(root: Path) -> Path:
    (root / "mimic_iii").mkdir(parents=True)
    with sqlite3.connect(root / "mimic_iii" / "mimic_iii.sqlite") as connection:
        connection.execute("CREATE TABLE records (id INTEGER)")
        connection.execute("INSERT INTO records VALUES (1)")
    records = [
        {"id": "q1", "db_id": "mimic_iii", "question": "List ids", "query": "SELECT id FROM records",
         "split": "valid", "is_impossible": False},
        {"id": "q2", "db_id": "mimic_iii", "question": "Unsupported?", "query": "null",
         "split": "valid", "is_impossible": True},
    ]
    (root / "mimic_iii" / "valid.json").write_text(json.dumps(records), encoding="utf-8")
    return root


def _run_main(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, extra: list[str]) -> tuple[dict, list[dict], list]:
    attached: list[Path] = []
    monkeypatch.setattr(runner, "load_model_and_tokenizer", lambda name, four_bit: ("model", "tokenizer"))
    monkeypatch.setattr(
        runner,
        "generate_sql",
        lambda prompts, model, tokenizer, **kw: ["SELECT id FROM records" if "List ids" in p else "ABSTAIN" for p in prompts],
    )
    monkeypatch.setattr(runner, "attach_adapter", lambda model, path: attached.append(path) or "adapted")
    results = tmp_path / "results"
    argv = ["run", "--config", str(CONFIG), "--prompt", "B", "--split", "valid",
            "--data-root", str(_fake_data_root(tmp_path / "data")), "--results-dir", str(results), *extra]
    monkeypatch.setattr(sys, "argv", argv)
    runner.main()
    (result_file,) = results.glob("*.json")
    (prediction_file,) = (results / "predictions").glob("*.jsonl")
    lines = [json.loads(line) for line in prediction_file.read_text(encoding="utf-8").splitlines()]
    return json.loads(result_file.read_text(encoding="utf-8")), lines, attached


def test_main_without_adapter_writes_stage_b2_result(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    result, lines, attached = _run_main(monkeypatch, tmp_path, [])
    assert attached == []
    assert result["run_name"] == "stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid"
    assert result["step"] == "B2" and result["adapter"] is None
    assert result["n_correct"] == 1 and result["n_correct_abstentions"] == 1
    assert [line["id"] for line in lines] == ["q1", "q2"]
    assert all(isinstance(line["latency_ms"], float) for line in lines)
    cost = result["measurement"]
    assert cost["latency_ms"] == {"n": 0, "warmup_excluded": 2, "median": None, "p95": None}
    assert cost["versions"]["python"] and cost["wall_time_s"] >= 0
    if cost["gpu"] is None:
        assert cost["peak_gpu_memory_mb"] is None


def test_main_with_adapter_attaches_it_and_records_it(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    adapter = _write_adapter(tmp_path / "adapter")
    result, lines, attached = _run_main(monkeypatch, tmp_path, ["--adapter", str(adapter)])
    assert attached == [adapter]
    assert result["run_name"] == "stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_valid"
    assert result["step"] == "B3"
    assert result["adapter"]["path"] == str(adapter) and result["adapter"]["n_training_examples"] == 8459
    assert result["n_correct"] == 1 and len(lines) == 2


def test_main_refuses_mismatched_adapter_before_loading_model(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    adapter = _write_adapter(tmp_path / "adapter", prompt="A")

    def must_not_load(*args: object) -> None:
        raise AssertionError("model loaded despite a mismatched adapter")

    monkeypatch.setattr(runner, "load_model_and_tokenizer", must_not_load)
    argv = ["run", "--config", str(CONFIG), "--prompt", "B", "--data-root", str(tmp_path), "--adapter", str(adapter)]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(ValueError, match="Prompt 'A'"):
        runner.main()
