"""Tests for Phase 3b's offline confidence threshold (docs/PHASE3B_CONFIDENCE_SPEC.md)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from finetuning.harness import apply_confidence as ac


def conf(entropy: float, prob: float = 0.5, logprob: float = -0.2) -> dict:
    return {"min_token_prob": prob, "mean_token_logprob": logprob, "max_token_entropy": entropy, "n_tokens": 9}


def line(qid: str, impossible: bool, sql: str, correct: bool, confidence: dict | None, **extra) -> dict:
    abst = sql == "ABSTAIN"
    return {"id": qid, "question": f"q {qid}", "gold_sql": None if impossible else f"gold {qid}",
            "predicted_sql": sql, "is_impossible": impossible, "correct": correct,
            "valid": (not impossible) and (not abst) and correct,
            "error_type": None if correct else ("unsafe_answer" if impossible else
                                                ("unnecessary_abstention" if abst else "wrong_result")),
            "gold_failed": False, "unsafe_answer": impossible and not abst,
            "unnecessary_abstention": (not impossible) and abst, "latency_ms": 5.0,
            "confidence": confidence, **extra}


VALID = [
    line("a1", False, "SELECT 1", True, conf(0.01)),     # sure, right    -> kept
    line("a2", False, "SELECT 2", True, conf(0.90)),     # unsure, right  -> held back (correct lost)
    line("a3", False, "SELECT 3", False, conf(0.70)),    # unsure, wrong  -> held back
    line("i1", True, "SELECT 4", False, conf(0.80)),     # unsure, impossible -> correct abstention
    line("i2", True, "SELECT 5", False, conf(0.02)),     # sure, impossible   -> still unsafe
    line("i3", True, "ABSTAIN", True, None, route="abstain"),  # router abstained: unchanged
]


def write(tmp_path: Path, name: str, lines: list[dict], split: str, **overrides) -> list[Path]:
    pred, res = tmp_path / f"{name}.jsonl", tmp_path / f"{name}.json"
    pred.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    result = {"run_name": name, "split": split, "scorer_version": 2, "n_examples": len(lines), "prompt": "B",
              "model": "m", "dataset": "d", "adapter": {"path": "ad"}, "settings": {"seed": 42}}
    result.update(overrides)
    res.write_text(json.dumps(result), encoding="utf-8")
    return [pred, res]


# ---------------------------------------------------------------- compute_threshold
def test_threshold_refuses_at_most_x_percent() -> None:
    values = [i / 100 for i in range(100)]              # 0.00 .. 0.99
    found = ac.compute_threshold(values, "max_token_entropy", 0.05)
    assert found["allowed_refusals"] == 5 and found["n_refused"] == 5
    assert found["threshold"] == 0.94                   # 0.95..0.99 refused
    assert found["refusal_rate"] == 0.05


def test_threshold_lower_is_unsure_statistics() -> None:
    values = [i / 100 for i in range(1, 101)]
    found = ac.compute_threshold(values, "min_token_prob", 0.05)
    assert found["threshold"] == 0.06 and found["n_refused"] == 5   # 0.01..0.05 refused


def test_threshold_ties_never_exceed_budget() -> None:
    found = ac.compute_threshold([1.0] * 10 + [0.0] * 90, "max_token_entropy", 0.05)
    assert found["n_refused"] == 0                       # 10 tied values would exceed 5: none refused
    found = ac.compute_threshold([0.3] * 100, "max_token_entropy", 0.0)
    assert found["n_refused"] == 0


def test_threshold_500_slice_budget() -> None:
    found = ac.compute_threshold([float(i) for i in range(500)], "max_token_entropy", 0.05)
    assert found["allowed_refusals"] == 25 and found["n_refused"] == 25


@pytest.mark.parametrize("values, x", [([], 0.05), ([1.0], 1.0), ([1.0], -0.1)])
def test_threshold_refuses_bad_input(values: list[float], x: float) -> None:
    with pytest.raises(ValueError):
        ac.compute_threshold(values, "max_token_entropy", x)


# ---------------------------------------------------------------- apply_threshold
def test_apply_rescores_lines() -> None:
    out = {x["id"]: x for x in ac.apply_threshold(VALID, "max_token_entropy", 0.5)}
    assert out["a1"]["predicted_sql"] == "SELECT 1" and out["a1"]["confidence_abstained"] is False
    for qid in ("a2", "a3"):
        assert out[qid]["predicted_sql"] == "ABSTAIN" and out[qid]["original_sql"] == f"SELECT {qid[1]}"
        assert out[qid]["correct"] is False and out[qid]["unnecessary_abstention"] is True
        assert out[qid]["error_type"] == "unnecessary_abstention" and out[qid]["valid"] is False
    assert out["i1"]["correct"] is True and out["i1"]["unsafe_answer"] is False and out["i1"]["error_type"] is None
    assert out["i2"]["unsafe_answer"] is True and out["i2"]["confidence_abstained"] is False
    assert out["i3"] == {**VALID[5], "confidence_abstained": False}
    assert out["a2"]["latency_ms"] == 5.0 and out["a2"]["confidence"] == conf(0.90)


def test_apply_keeps_gold_failure() -> None:
    failed = line("a9", False, "SELECT 9", False, conf(0.9), gold_failed=True)
    failed["error_type"] = "gold_failed"
    (out,) = ac.apply_threshold([failed], "max_token_entropy", 0.5)
    assert out["gold_failed"] and out["error_type"] == "gold_failed" and out["unnecessary_abstention"] is False


def test_apply_lower_is_unsure() -> None:
    lines = [line("a1", False, "SELECT 1", True, conf(0.0, prob=0.9)), line("a2", False, "SELECT 2", True, conf(0.0, prob=0.1))]
    out = ac.apply_threshold(lines, "min_token_prob", 0.5)
    assert [x["predicted_sql"] for x in out] == ["SELECT 1", "ABSTAIN"]


def test_apply_needs_confidence() -> None:
    plain = [{k: v for k, v in x.items() if k != "confidence"} for x in VALID[:2]]
    with pytest.raises(ValueError, match="save-confidence"):
        ac.apply_threshold(plain, "max_token_entropy", 0.5)


def test_summary_counts() -> None:
    summary = ac.summarize(ac.apply_threshold(VALID, "max_token_entropy", 0.5))
    assert summary["n_correct"] == 1 and summary["n_scored"] == 3
    assert summary["n_correct_abstentions"] == 2 and summary["n_unsafe_answers"] == 1
    assert summary["n_unnecessary_abstentions"] == 2 and summary["n_confidence_abstentions"] == 3
    assert "n_routed_to_writer" not in summary


# ---------------------------------------------------------------- sweep
def test_sweep_counts_shares() -> None:
    rows = {row["threshold"]: row for row in ac.sweep(VALID, "max_token_entropy", n_points=5)}
    assert rows[0.9]["answerable_refused"] == 0 and rows[0.9]["impossible_refused"] == 0
    assert rows[0.01]["answerable_refused"] == 2 and rows[0.01]["impossible_refused"] == 2
    assert rows[0.01]["answerable_refused_share"] == pytest.approx(2 / 3)
    assert rows[0.01]["impossible_refused_share"] == pytest.approx(2 / 3)
    assert rows[0.01]["correct_answers_lost"] == 1


# ---------------------------------------------------------------- main
def test_main_threshold_then_apply(tmp_path: Path) -> None:
    slice_lines = [line(f"t{i}", False, f"SELECT {i}", True, conf(i / 100)) for i in range(100)]
    slice_files = write(tmp_path, "slice_run", slice_lines, "train_slice")
    results = tmp_path / "results"
    (threshold_path,) = ac.main(["threshold", "--run-name", "thr", "--scored", *map(str, slice_files),
                                 "--results-dir", str(results)])
    found = json.loads(threshold_path.read_text(encoding="utf-8"))
    assert found["threshold"] == 0.94 and found["n_refused"] == 5 and found["split"] == "train_slice"
    assert found["source"]["predictions"]["sha256"] == ac.sha256(slice_files[0])

    valid_files = write(tmp_path, "valid_run", VALID, "valid", router={"prompt": "B"})
    result_path, predictions_path = ac.main(["apply", "--split", "valid", "--run-name", "applied",
                                             "--scored", *map(str, valid_files), "--threshold-file", str(threshold_path),
                                             "--results-dir", str(results)])
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result["confidence_threshold"]["value"] == 0.94 and result["confidence_threshold"]["set_on"] == "train_slice"
    assert result["router"] == {"prompt": "B"} and result["step"] == "P3b-apply"
    assert result["n_confidence_abstentions"] == 0              # nothing in VALID is above 0.94
    lines = [json.loads(t) for t in predictions_path.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == len(VALID)
    with pytest.raises(SystemExit, match="overwrite"):
        ac.main(["apply", "--split", "valid", "--run-name", "applied", "--scored", *map(str, valid_files),
                 "--threshold", "0.5", "--results-dir", str(results)])


def test_main_refuses_test_and_impossible_slice(tmp_path: Path) -> None:
    files = write(tmp_path, "t", VALID, "test")
    with pytest.raises(SystemExit, match="allow-test"):
        ac.main(["apply", "--split", "test", "--run-name", "x", "--scored", *map(str, files), "--threshold", "0.5"])
    bad_slice = write(tmp_path, "s", VALID[:4], "train_slice")
    with pytest.raises(SystemExit, match="answerable"):
        ac.main(["threshold", "--run-name", "x", "--scored", *map(str, bad_slice), "--results-dir", str(tmp_path)])


def test_main_refuses_statistic_mismatch(tmp_path: Path) -> None:
    threshold_file = tmp_path / "thr.json"
    threshold_file.write_text(json.dumps({"statistic": "min_token_prob", "threshold": 0.1}), encoding="utf-8")
    files = write(tmp_path, "v", VALID, "valid")
    with pytest.raises(SystemExit, match="min_token_prob"):
        ac.main(["apply", "--split", "valid", "--run-name", "x", "--scored", *map(str, files),
                 "--threshold-file", str(threshold_file), "--results-dir", str(tmp_path / "r")])


def test_main_sweep_prints(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    files = write(tmp_path, "v", VALID, "valid")
    assert ac.main(["sweep", "--split", "valid", "--scored", *map(str, files), "--points", "3"]) == []
    assert "impossible refused" in capsys.readouterr().out
