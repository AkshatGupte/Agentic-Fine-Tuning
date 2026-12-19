"""Tests for the Phase 5 ``--router B`` two-step mode of run_ehrsql_baseline.py (no GPU, no download)."""

from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
import sys
from typing import Iterator

import pytest

from finetuning.harness import run_ehrsql_baseline as runner


MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
CONFIG = Path(__file__).resolve().parents[1] / "configs" / "ehrsql.yaml"
GOOD_SQL = "SELECT id FROM records"

# What Prompt B says with the adapter switched off, by question text.
ROUTER_OUTPUT = {
    "List ids": "SELECT 999",           # answers (wrong SQL) -> writer
    "Unsupported?": "ABSTAIN",          # impossible, abstains -> correct abstention
    "Count ids": "ABSTAIN",             # answerable, abstains -> unnecessary abstention
    "Who is the doctor?": GOOD_SQL,     # impossible, answers -> writer -> unsafe answer
}


class FakePeftModel:
    """Records whether the adapter is on; ``disable_adapter`` works like PEFT's context manager."""

    def __init__(self) -> None:
        self.adapter_enabled = True
        self.disable_calls = 0

    @contextmanager
    def disable_adapter(self) -> Iterator[None]:
        self.disable_calls += 1
        self.adapter_enabled = False
        try:
            yield
        finally:
            self.adapter_enabled = True


def _question(prompt: str) -> str:
    return next(question for question in ROUTER_OUTPUT if question in prompt)


def _fake_generate(seen: dict[str, list[str]]):
    """Router step (adapter off) answers from ROUTER_OUTPUT; writer step (adapter on) always writes GOOD_SQL."""

    def generate(prompts: list[str], model: FakePeftModel, tokenizer: object, **kw: object) -> list[str]:
        step = "writer" if model.adapter_enabled else "router"
        questions = [_question(prompt) for prompt in prompts]
        seen[step].extend(questions)
        return [GOOD_SQL if step == "writer" else ROUTER_OUTPUT[q] for q in questions]

    return generate


# ---------------------------------------------------------------- two_step_generate
def _batches(model: FakePeftModel, seen: dict[str, list[str]], ms: float = 10.0):
    generate = _fake_generate(seen)

    def run_batches(prompts: list[str]) -> tuple[list[str], list[float]]:
        return generate(prompts, model, None), [ms] * len(prompts)

    return run_batches


def test_two_step_routes_abstentions_and_answers() -> None:
    model, seen = FakePeftModel(), {"router": [], "writer": []}
    prompts = [f"### Question\n{q}\n" for q in ROUTER_OUTPUT]
    predictions, router_sql, router_ms, writer_ms = runner.two_step_generate(prompts, model, _batches(model, seen))
    assert seen["router"] == list(ROUTER_OUTPUT)                       # router sees every question
    assert seen["writer"] == ["List ids", "Who is the doctor?"]       # writer sees only the answered ones
    assert router_sql == list(ROUTER_OUTPUT.values())
    assert predictions == [GOOD_SQL, "ABSTAIN", "ABSTAIN", GOOD_SQL]
    assert router_ms == [10.0] * 4
    assert writer_ms == [10.0, None, None, 10.0]
    assert model.disable_calls == 1 and model.adapter_enabled         # adapter back on after step 1


def test_two_step_skips_writer_when_router_always_abstains() -> None:
    model, seen = FakePeftModel(), {"router": [], "writer": []}
    prompts = ["Unsupported?", "Count ids"]
    predictions, _, _, writer_ms = runner.two_step_generate(prompts, model, _batches(model, seen))
    assert predictions == ["ABSTAIN", "ABSTAIN"]
    assert seen["writer"] == [] and writer_ms == [None, None]


def test_two_step_cleans_writer_output() -> None:
    model = FakePeftModel()

    def run_batches(prompts: list[str]) -> tuple[list[str], list[float]]:
        text = "```sql\nSELECT 1;\n```" if model.adapter_enabled else "SELECT 2"
        return [text] * len(prompts), [1.0] * len(prompts)

    predictions, router_sql, _, _ = runner.two_step_generate(["q"], model, run_batches)
    assert predictions == [runner.clean_ehrsql_output("```sql\nSELECT 1;\n```")]
    assert router_sql == ["SELECT 2"]


# ---------------------------------------------------------------- run_identity
def test_run_identity_router() -> None:
    info = {"n_training_examples": 8459, "data_file": "x.jsonl", "git_commit": "abc1234"}
    name, step, field = runner.run_identity("B", MODEL, "valid", False, Path("ad"), info, None, "B")
    assert name == "phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_valid"
    assert step == "P5" and field["path"] == "ad"
    assert runner.run_identity("B", MODEL, "test", True, Path("ad"), info, None, "B")[0].endswith("_test_smoke")


@pytest.mark.parametrize("prompt, adapter", [("B", None), ("A", Path("ad")), ("C", Path("ad"))])
def test_run_identity_router_refuses_bad_combinations(prompt: str, adapter: Path | None) -> None:
    with pytest.raises(ValueError, match="router"):
        runner.run_identity(prompt, MODEL, "valid", False, adapter, {}, None, "B")


# ---------------------------------------------------------------- main() with a fake model
def _write_adapter(directory: Path) -> Path:
    info = {"model": MODEL, "prompt": "B", "n_training_examples": 8459, "data_file": "x.jsonl", "git_commit": "abc1234"}
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "adapter_info.json").write_text(json.dumps(info), encoding="utf-8")
    return directory


def _fake_data_root(root: Path) -> Path:
    (root / "mimic_iii").mkdir(parents=True)
    with sqlite3.connect(root / "mimic_iii" / "mimic_iii.sqlite") as connection:
        connection.execute("CREATE TABLE records (id INTEGER)")
        connection.execute("INSERT INTO records VALUES (1)")

    def record(id_: str, question: str, impossible: bool) -> dict:
        return {"id": id_, "db_id": "mimic_iii", "question": question, "query": "null" if impossible else GOOD_SQL,
                "split": "valid", "is_impossible": impossible}

    records = [record("q1", "List ids", False), record("q2", "Unsupported?", True),
               record("q3", "Count ids", False), record("q4", "Who is the doctor?", True)]
    (root / "mimic_iii" / "valid.json").write_text(json.dumps(records), encoding="utf-8")
    return root


def _run_main(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, extra: list[str]) -> tuple[dict, list[dict], dict]:
    seen: dict[str, list[str]] = {"router": [], "writer": []}
    model = FakePeftModel()
    monkeypatch.setattr(runner, "load_model_and_tokenizer", lambda name, four_bit: ("base", "tokenizer"))
    monkeypatch.setattr(runner, "attach_adapter", lambda base, path: model)
    monkeypatch.setattr(runner, "generate_sql", _fake_generate(seen))
    results = tmp_path / "results"
    argv = ["run", "--config", str(CONFIG), "--prompt", "B", "--split", "valid",
            "--data-root", str(_fake_data_root(tmp_path / "data")), "--results-dir", str(results), *extra]
    monkeypatch.setattr(sys, "argv", argv)
    runner.main()
    (result_file,) = results.glob("*.json")
    (prediction_file,) = (results / "predictions").glob("*.jsonl")
    lines = [json.loads(line) for line in prediction_file.read_text(encoding="utf-8").splitlines()]
    return json.loads(result_file.read_text(encoding="utf-8")), lines, seen


def test_main_router_writes_phase5_result(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    adapter = _write_adapter(tmp_path / "adapter")
    result, lines, seen = _run_main(monkeypatch, tmp_path, ["--adapter", str(adapter), "--router", "B"])
    assert seen["writer"] == ["List ids", "Who is the doctor?"]
    assert result["run_name"] == "phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_valid"
    assert result["step"] == "P5" and result["prompt"] == "B"
    assert result["adapter"]["path"] == str(adapter)
    assert result["router"] == {"prompt": "B", "adapter_in_router_step": "disabled", "writer": "adapter",
                                "n_routed_to_writer": 2}
    assert result["n_correct"] == 1 and result["n_correct_abstentions"] == 1
    assert result["n_unsafe_answers"] == 1 and result["n_unnecessary_abstentions"] == 1
    cost = result["measurement"]
    assert set(cost["latency_router_ms"]) == set(cost["latency_writer_ms"]) == set(cost["latency_ms"])
    assert cost["latency_scope"].startswith("router + writer")

    assert [line["route"] for line in lines] == ["writer", "abstain", "abstain", "writer"]
    assert [line["router_sql"] for line in lines] == list(ROUTER_OUTPUT.values())
    assert [line["predicted_sql"] for line in lines] == [GOOD_SQL, "ABSTAIN", "ABSTAIN", GOOD_SQL]
    for line in lines:
        assert "retrieved_ids" not in line
        if line["route"] == "abstain":
            assert line["latency_writer_ms"] is None
            assert line["latency_ms"] == line["latency_router_ms"]
        else:
            assert isinstance(line["latency_writer_ms"], float)
            assert abs(line["latency_ms"] - line["latency_router_ms"] - line["latency_writer_ms"]) <= 0.11


def test_main_adapter_without_router_is_unchanged(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    adapter = _write_adapter(tmp_path / "adapter")
    result, lines, seen = _run_main(monkeypatch, tmp_path, ["--adapter", str(adapter)])
    assert seen["router"] == [] and len(seen["writer"]) == 4           # adapter on for every question
    assert result["step"] == "B3" and "router" not in result
    assert "latency_router_ms" not in result["measurement"]
    assert all("route" not in line and "router_sql" not in line for line in lines)


@pytest.mark.parametrize("extra, prompt", [
    (["--router", "B"], "B"),                                # no adapter
    (["--router", "B", "--adapter", "ADAPTER"], "A"),       # wrong prompt
    (["--router", "B", "--adapter", "ADAPTER"], "C"),       # Prompt C (refused as Phase 5 hybrid)
])
def test_main_router_refuses_before_loading_model(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, extra: list[str], prompt: str
) -> None:
    adapter = _write_adapter(tmp_path / "adapter")
    extra = [str(adapter) if part == "ADAPTER" else part for part in extra]

    def must_not_load(*args: object) -> None:
        raise AssertionError("model loaded despite a refused option combination")

    monkeypatch.setattr(runner, "load_model_and_tokenizer", must_not_load)
    argv = ["run", "--config", str(CONFIG), "--prompt", prompt, "--data-root", str(tmp_path), *extra]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(ValueError):
        runner.main()
