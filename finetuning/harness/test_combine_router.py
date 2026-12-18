"""Tests for the offline two-step (router → writer) combiner (docs/PHASE5_ROUTER_SPEC.md §3.1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from finetuning.harness import combine_router as cr

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def line(qid: str, impossible: bool, sql: str, correct: bool, **extra) -> dict:
    abst = sql == "ABSTAIN"
    return {"id": qid, "question": f"q {qid}", "gold_sql": None if impossible else f"gold {qid}",
            "is_impossible": impossible, "predicted_sql": sql, "correct": correct,
            "valid": (not impossible) and correct, "error_type": None if correct else ("unsafe_answer" if impossible else
                                                                                    ("unnecessary_abstention" if abst else "wrong_result")),
            "gold_failed": False, "unsafe_answer": impossible and not abst,
            "unnecessary_abstention": (not impossible) and abst, **extra}


# Router (Prompt B-like): abstains on a3 and i1, answers the rest (badly).
ROUTER = [line("a1", False, "SELECT r1", False), line("a2", False, "SELECT r2", False),
          line("a3", False, "ABSTAIN", False), line("i1", True, "ABSTAIN", True),
          line("i2", True, "SELECT r5", False)]
# Writer (adapter-like): never abstains, good SQL on answerable.
WRITER = [line("a1", False, "SELECT w1", True, latency_ms=5.0), line("a2", False, "SELECT w2", False, latency_ms=5.0),
          line("a3", False, "SELECT w3", True, latency_ms=5.0), line("i1", True, "SELECT w4", False, latency_ms=5.0),
          line("i2", True, "SELECT w5", False, latency_ms=5.0)]


def write(tmp_path: Path, name: str, lines: list[dict], **overrides) -> tuple[Path, Path]:
    pred, res = tmp_path / f"{name}.jsonl", tmp_path / f"{name}.json"
    pred.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    result = {"run_name": name, "split": "valid", "scorer_version": 2, "n_examples": len(lines),
              "prompt": "B", "model": "m", "dataset": "d", "adapter": None}
    result.update(overrides)
    res.write_text(json.dumps(result), encoding="utf-8")
    return pred, res


def test_routing_takes_router_line_on_abstain_else_writer_line() -> None:
    out = cr.combine(ROUTER, WRITER)
    assert [x["route"] for x in out] == ["writer", "writer", "abstain", "abstain", "writer"]
    assert [x["predicted_sql"] for x in out] == ["SELECT w1", "SELECT w2", "ABSTAIN", "ABSTAIN", "SELECT w5"]
    assert [x["router_sql"] for x in out] == ["SELECT r1", "SELECT r2", "ABSTAIN", "ABSTAIN", "SELECT r5"]
    assert all("latency_ms" not in x for x in out)


def test_summary_counts() -> None:
    s = cr.summarize(cr.combine(ROUTER, WRITER))
    assert s["n_correct"] == 1              # a1 (a3 was abstained by the router)
    assert s["n_correct_abstentions"] == 1  # i1
    assert s["n_unsafe_answers"] == 1       # i2 passed the router
    assert s["n_unnecessary_abstentions"] == 1  # a3
    assert s["n_routed_to_writer"] == 3
    assert s["answerable_ex"] == pytest.approx(1 / 3)
    assert s["error_counts"]["wrong_result"] == 1


def test_refuses_different_ids() -> None:
    with pytest.raises(ValueError, match="different question IDs"):
        cr.combine(ROUTER, WRITER[:-1] + [dict(WRITER[-1], id="zz")])


def test_refuses_gold_disagreement() -> None:
    with pytest.raises(ValueError, match="disagree"):
        cr.combine(ROUTER, [dict(WRITER[0], gold_sql="other")] + WRITER[1:])


@pytest.mark.parametrize("overrides, message", [({"scorer_version": 1}, "scorer_version"),
                                                ({"split": "test"}, "split"),
                                                ({"n_examples": 9}, "n_examples")])
def test_load_refuses_bad_result_json(tmp_path: Path, overrides: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        cr.load_scored(*write(tmp_path, "r", ROUTER, **overrides), "valid")


def test_load_refuses_duplicate_ids(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="duplicate"):
        cr.load_scored(*write(tmp_path, "r", ROUTER + [ROUTER[0]], n_examples=6), "valid")


def test_main_writes_files_and_refuses_overwrite(tmp_path: Path) -> None:
    r, w = write(tmp_path, "router", ROUTER), write(tmp_path, "writer", WRITER, adapter={"path": "x"})
    argv = ["--split", "valid", "--run-name", "two_step", "--router", *map(str, r), "--writer", *map(str, w),
            "--results-dir", str(tmp_path / "out")]
    result_path, pred_path = cr.main(argv)
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result["n_correct"] == 1 and result["adapter"] == {"path": "x"} and result["step"] == "P5-offline"
    assert len(result["combined_from"]["router"]["predictions"]["sha256"]) == 64
    assert len(pred_path.read_text(encoding="utf-8").splitlines()) == 5
    with pytest.raises(SystemExit, match="overwrite"):
        cr.main(argv)


def test_main_refuses_test_without_flag(tmp_path: Path) -> None:
    r, w = write(tmp_path, "router", ROUTER, split="test"), write(tmp_path, "writer", WRITER, split="test")
    with pytest.raises(SystemExit, match="allow-test"):
        cr.main(["--split", "test", "--run-name", "x", "--router", *map(str, r), "--writer", *map(str, w),
                 "--results-dir", str(tmp_path)])


def test_main_refuses_bad_run_name(tmp_path: Path) -> None:
    r, w = write(tmp_path, "router", ROUTER), write(tmp_path, "writer", WRITER)
    with pytest.raises(SystemExit, match="run-name"):
        cr.main(["--split", "valid", "--run-name", "a/b", "--router", *map(str, r), "--writer", *map(str, w),
                 "--results-dir", str(tmp_path)])


def test_real_files_reproduce_spec() -> None:
    p = PROJECT_ROOT / "results"
    router = (p / "predictions/stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid_scorer_v2.jsonl",
              p / "2026-12-12_stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid_scorer_v2.json")
    writer = (p / "predictions/stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_valid.jsonl",
              p / "2026-12-13_stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_valid.json")
    if not all(x.exists() for x in (*router, *writer)):
        pytest.skip("result files not present")
    s = cr.summarize(cr.combine(cr.load_scored(*router, "valid")[0], cr.load_scored(*writer, "valid")[0]))
    assert (s["n_correct"], s["n_answerable"]) == (506, 760)
    assert s["n_unsafe_answers"] == 140
    assert s["n_correct_abstentions"] == 222
    assert s["n_unnecessary_abstentions"] == 64
