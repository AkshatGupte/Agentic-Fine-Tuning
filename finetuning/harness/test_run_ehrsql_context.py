"""Tests for Phase 4 Prompt C and ``run_ehrsql_baseline.py --prompt C`` (no GPU, no download)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3
import sys

import pytest

from finetuning.harness import run_ehrsql_baseline as runner
from finetuning.harness.ehrsql_prompts import build_ehrsql_prompt_a, build_ehrsql_prompt_b, build_ehrsql_prompt_c

MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
CONFIG = Path(__file__).resolve().parents[1] / "configs" / "ehrsql.yaml"
SHOTS = [{"question": "dose of aspirin?", "query": "select dose from rx where drug = 'aspirin'"},
         {"question": "route of heparin?", "query": "select route from rx where drug = 'heparin'"}]


# ---------------------------------------------------------------- prompts
def test_prompt_a_and_b_text_unchanged_since_phase_3() -> None:
    """SHA-256 of the committed (deda628) Prompt A/B output for a fixed input."""
    args = ("CREATE TABLE t (id INT)", "How many ids?")
    assert hashlib.sha256(build_ehrsql_prompt_a(*args).encode()).hexdigest() == \
        "5daf8ea6ff7ef57744a0339078e387b47706d94c1259f4de10f922f8d6bff61b"
    assert hashlib.sha256(build_ehrsql_prompt_b(*args).encode()).hexdigest() == \
        "a1b0b8da3b0d3f8d43e16dc60ced9d110a61dc2fe23adb4031f8be6901eb608f"


def test_prompt_c_is_prompt_b_plus_examples_section() -> None:
    schema, question = "CREATE TABLE rx (drug TEXT)", "dose of heparin?"
    prompt_c = build_ehrsql_prompt_c(schema, question, SHOTS)
    section = ("### Examples\nQuestion: dose of aspirin?\nSQL: select dose from rx where drug = 'aspirin'\n\n"
               "Question: route of heparin?\nSQL: select route from rx where drug = 'heparin'\n\n")
    assert section in prompt_c
    assert prompt_c.replace(section, "") == build_ehrsql_prompt_b(schema, question)
    assert prompt_c.index("aspirin") < prompt_c.index("route of heparin")   # best match first


def test_prompt_c_needs_examples() -> None:
    with pytest.raises(ValueError, match="at least one"):
        build_ehrsql_prompt_c("s", "q", [])


# ---------------------------------------------------------------- identity
def test_run_identity_prompt_c() -> None:
    assert runner.run_identity("C", MODEL, "valid", False, None, None, 5) == (
        "phase4_ehrsql_mimic_iii_promptC_k5_qwen2.5-coder-1.5b_valid", "P4", None)
    with pytest.raises(ValueError, match="Phase 5"):
        runner.run_identity("C", MODEL, "valid", False, Path("x"), {}, 5)


# ---------------------------------------------------------------- main() with a fake model
def _fake_data(root: Path) -> dict[str, Path]:
    db_dir = root / "data" / "mimic_iii"
    db_dir.mkdir(parents=True)
    with sqlite3.connect(db_dir / "mimic_iii.sqlite") as connection:
        connection.execute("CREATE TABLE rx (drug TEXT, dose TEXT, route TEXT)")
        connection.execute("INSERT INTO rx VALUES ('heparin', '5 mg', 'iv')")

    def train(id_: str, question: str, query: str, tag: str) -> dict:
        return {"id": id_, "db_id": "mimic_iii", "question": question, "query": query, "q_tag": tag,
                "split": "train", "is_impossible": False}

    records = [train("t1", "what is the dose of aspirin?", "select dose from rx where drug = 'aspirin'", "dose"),
               train("t2", "what is the route of heparin?", "select route from rx where drug = 'heparin'", "route"),
               train("t3", "count the drugs", "select count(*) from rx", "count"),
               train("t4", "what is the dose of insulin?", "select dose from rx where drug = 'insulin'", "dose")]
    (db_dir / "train.json").write_text(json.dumps(records), encoding="utf-8")
    valid = [{"id": "v1", "db_id": "mimic_iii", "question": "what is the dose of heparin?",
              "query": "select dose from rx where drug = 'heparin'", "split": "valid", "is_impossible": False},
             {"id": "v2", "db_id": "mimic_iii", "question": "who is the doctor?", "query": "null",
              "split": "valid", "is_impossible": True}]
    (db_dir / "valid.json").write_text(json.dumps(valid), encoding="utf-8")
    sft = root / "sft.json"
    sft.write_text(json.dumps({"dropped_ids": ["t3"]}), encoding="utf-8")
    held_out = root / "slice.json"
    held_out.write_text(json.dumps({"slice_ids": ["t4"]}), encoding="utf-8")
    return {"data": root / "data", "sft": sft, "slice": held_out, "results": root / "results"}


def _run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, prompt: str, extra: list[str] = ()) -> tuple[dict, list, list]:
    paths = _fake_data(tmp_path)
    seen: list[str] = []

    def fake_generate(prompts: list[str], model: object, tokenizer: object, **kw: object) -> list[str]:
        seen.extend(prompts)
        return ["select dose from rx where drug = 'heparin'" if "dose of heparin" in p.split("### Question")[1]
                else "ABSTAIN" for p in prompts]

    monkeypatch.setattr(runner, "CONTEXT_STORE_SIZE", 2)
    monkeypatch.setattr(runner, "load_model_and_tokenizer", lambda name, four_bit: ("model", "tokenizer"))
    monkeypatch.setattr(runner, "generate_sql", fake_generate)
    monkeypatch.setattr(runner, "prompt_token_stats", lambda prompts, tok: {"min": 1, "median": 1, "max": 1, "n": len(prompts)})
    argv = ["run", "--config", str(CONFIG), "--prompt", prompt, "--split", "valid", "--data-root", str(paths["data"]),
            "--results-dir", str(paths["results"]), "--sft-report", str(paths["sft"]), "--slice", str(paths["slice"]), *extra]
    monkeypatch.setattr(sys, "argv", argv)
    runner.main()
    (result_file,) = paths["results"].glob("*.json")
    (prediction_file,) = (paths["results"] / "predictions").glob("*.jsonl")
    lines = [json.loads(line) for line in prediction_file.read_text(encoding="utf-8").splitlines()]
    return json.loads(result_file.read_text(encoding="utf-8")), lines, seen


def test_main_prompt_c_retrieves_and_records_context(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    result, lines, seen = _run(monkeypatch, tmp_path, "C", ["--store-k", "2"])
    assert result["run_name"] == "phase4_ehrsql_mimic_iii_promptC_k2_qwen2.5-coder-1.5b_valid"
    assert result["step"] == "P4" and result["prompt"] == "C"
    context = result["context"]
    assert context["k"] == 2 and context["store_size"] == 2 and context["method"] == "bm25_question_text"
    assert len(context["sft_report"]["sha256"]) == 64 and context["prompt_tokens"]["n"] == 2
    # store = t1, t2 (t3 length-dropped, t4 held out); best match for "dose of heparin" ranks first
    assert lines[0]["retrieved_ids"][0] in {"t1", "t2"} and sorted(lines[0]["retrieved_ids"]) == ["t1", "t2"]
    assert "t3" not in str(seen) and "insulin" not in "".join(seen)
    assert "### Examples" in seen[0] and "what is the dose of aspirin?" in seen[0]
    assert result["n_correct"] == 1 and result["n_correct_abstentions"] == 1


def test_main_prompt_c_defaults_to_k5(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    result, lines, _ = _run(monkeypatch, tmp_path, "C")
    assert result["context"]["k"] == 5 and "_k5_" in result["run_name"]
    assert len(lines[0]["retrieved_ids"]) == 2        # store has only 2 records


def test_main_prompt_b_output_has_no_context_fields(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    result, lines, seen = _run(monkeypatch, tmp_path, "B")
    assert "context" not in result and result["step"] == "B2"
    assert set(lines[0]) == {"id", "question", "gold_sql", "predicted_sql", "is_impossible", "correct", "valid",
                             "error_type", "gold_failed", "unsafe_answer", "unnecessary_abstention", "latency_ms"}
    assert "### Examples" not in seen[0]


def test_main_refuses_store_k_without_prompt_c(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Prompt C only"):
        _run(monkeypatch, tmp_path, "B", ["--store-k", "3"])


def test_main_refuses_prompt_c_with_adapter_before_loading(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(runner, "load_model_and_tokenizer", lambda *a: (_ for _ in ()).throw(AssertionError("loaded")))
    argv = ["run", "--config", str(CONFIG), "--prompt", "C", "--data-root", str(tmp_path), "--adapter", str(tmp_path)]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(ValueError, match="Phase 5"):
        runner.main()


def test_build_context_refuses_questions_inside_the_store(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    paths = _fake_data(tmp_path)
    monkeypatch.setattr(runner, "CONTEXT_STORE_SIZE", 2)
    question = {"id": "t1", "question": "what is the dose of aspirin?"}
    with pytest.raises(ValueError, match="in the retrieval store"):
        runner.build_context([question], paths["data"], paths["sft"], paths["slice"], 2)
