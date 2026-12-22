"""Tests for the final-exam comparison (docs/FINAL_EXAM_COMPARE_SPEC.md); no model, no database, no test data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from finetuning.harness import final_exam_compare as fc

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def ans(qid: str, correct: bool) -> dict:
    return {"id": qid, "is_impossible": False, "correct": correct, "unsafe_answer": False, "gold_failed": False}


def imp(qid: str, unsafe: bool) -> dict:
    return {"id": qid, "is_impossible": True, "correct": not unsafe, "unsafe_answer": unsafe, "gold_failed": False}


def pair(fixed: int, regressed: int, both_right: int = 1, both_wrong: int = 1,
         unsafe_inc: int = 1, unsafe_cand: int = 1, n_imp: int = 2) -> tuple[list[dict], list[dict]]:
    """Build incumbent/candidate lines with the given paired counts."""
    inc, cand = [], []
    for kind, n, a, b in (("f", fixed, False, True), ("r", regressed, True, False),
                          ("s", both_right, True, True), ("w", both_wrong, False, False)):
        for i in range(n):
            inc.append(ans(f"{kind}{i}", a))
            cand.append(ans(f"{kind}{i}", b))
    for i in range(n_imp):
        inc.append(imp(f"i{i}", i < unsafe_inc))
        cand.append(imp(f"i{i}", i < unsafe_cand))
    return inc, cand


def write_run(tmp_path: Path, lines: list[dict], name: str, split: str = "valid", **overrides) -> tuple[Path, Path]:
    pred, res = tmp_path / f"{name}.jsonl", tmp_path / f"{name}.json"
    pred.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    n_imp = sum(1 for line in lines if line["is_impossible"])
    result = {"run_name": name, "split": split, "scorer_version": 2, "n_examples": len(lines),
              "n_answerable": len(lines) - n_imp, "n_impossible": n_imp}
    result.update(overrides)
    res.write_text(json.dumps(result), encoding="utf-8")
    return pred, res


# ── counting and verdict ────────────────────────────────────────────────

def test_win() -> None:
    r = fc.compare_lines(*pair(fixed=10, regressed=1))
    assert (r["fixed"], r["regressed"]) == (10, 1)
    assert r["ex"]["incumbent"] == {"correct": 2, "of": 13} and r["ex"]["candidate"] == {"correct": 11, "of": 13}
    assert r["mcnemar"]["p"] == pytest.approx(12 / 2048)  # P(X >= 10), X ~ Bin(11, 0.5)
    assert r["verdict"] == "wins" and r["failed_conditions"] == []


def test_loss_on_p() -> None:
    r = fc.compare_lines(*pair(fixed=3, regressed=2))
    assert r["verdict"] == "does_not_win" and r["failed_conditions"] == ["mcnemar_p"]


def test_loss_on_unsafe() -> None:
    r = fc.compare_lines(*pair(fixed=10, regressed=0, unsafe_inc=0, unsafe_cand=1))
    assert r["unsafe"] == {"incumbent": 0, "candidate": 1, "candidate_not_more": False}
    assert r["new_unsafe_ids"] == ["i0"]
    assert r["verdict"] == "does_not_win" and r["failed_conditions"] == ["unsafe_answers"]


def test_p_at_the_edge() -> None:
    # 5 fixed, 0 regressed: p = 1/32 = 0.03125 < 0.05; 4 fixed: p = 1/16 = 0.0625.
    assert fc.compare_lines(*pair(fixed=5, regressed=0))["verdict"] == "wins"
    r = fc.compare_lines(*pair(fixed=4, regressed=0))
    assert r["mcnemar"]["p"] == pytest.approx(1 / 16) and r["verdict"] == "does_not_win"


def test_no_discordant_pairs() -> None:
    r = fc.compare_lines(*pair(fixed=0, regressed=0))
    assert r["mcnemar"]["p"] == 1.0 and r["verdict"] == "does_not_win"


def test_equal_unsafe_passes() -> None:
    r = fc.compare_lines(*pair(fixed=10, regressed=0, unsafe_inc=2, unsafe_cand=2))
    assert r["unsafe"]["candidate_not_more"] is True and r["verdict"] == "wins"


# ── refusals ────────────────────────────────────────────────────────────

def test_refuses_different_ids() -> None:
    inc, cand = pair(1, 1)
    cand[0] = dict(cand[0], id="other")
    with pytest.raises(ValueError, match="different question IDs"):
        fc.compare_lines(inc, cand)


def test_refuses_is_impossible_mismatch() -> None:
    inc, cand = pair(1, 1)
    cand[0] = dict(cand[0], is_impossible=True, unsafe_answer=False)
    with pytest.raises(ValueError, match="is_impossible differs"):
        fc.compare_lines(inc, cand)


def test_refuses_gold_failed() -> None:
    inc, cand = pair(1, 1)
    inc[0] = dict(inc[0], gold_failed=True)
    with pytest.raises(ValueError, match="gold_failed"):
        fc.compare_lines(inc, cand)


def test_refuses_duplicate_ids() -> None:
    inc, cand = pair(1, 1)
    with pytest.raises(ValueError, match="Duplicate"):
        fc.compare_lines(inc + [inc[0]], cand + [cand[0]])


def test_refuses_test_without_flag(tmp_path: Path) -> None:
    inc, cand = pair(1, 1)
    a, b = write_run(tmp_path, inc, "inc", "test"), write_run(tmp_path, cand, "cand", "test")
    with pytest.raises(SystemExit, match="allow-test"):
        fc.main(["--split", "test", "--label", "x", "--incumbent", *map(str, a), "--candidate", *map(str, b),
                 "--output-dir", str(tmp_path)])


def test_refuses_wrong_line_count(tmp_path: Path) -> None:
    inc, cand = pair(1, 1)
    a, b = write_run(tmp_path, inc, "inc"), write_run(tmp_path, cand, "cand")
    with pytest.raises(ValueError, match="split valid has 1122"):
        fc.build_report(a, b, "valid")


def test_refuses_scorer_v1(tmp_path: Path) -> None:
    inc, cand = pair(1, 1)
    a, b = write_run(tmp_path, inc, "inc", scorer_version=1), write_run(tmp_path, cand, "cand")
    with pytest.raises(ValueError, match="scorer_version"):
        fc.build_report(a, b, "valid")


def test_refuses_split_mismatch(tmp_path: Path) -> None:
    inc, cand = pair(1, 1)
    a, b = write_run(tmp_path, inc, "inc"), write_run(tmp_path, cand, "cand", split="test")
    with pytest.raises(ValueError, match="split"):
        fc.build_report(a, b, "valid")


def test_main_writes_once_and_refuses_overwrite(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    inc, cand = pair(10, 1)
    monkeypatch.setitem(fc.SPLIT_SIZES, "valid", len(inc))
    a, b = write_run(tmp_path, inc, "inc"), write_run(tmp_path, cand, "cand")
    argv = ["--split", "valid", "--label", "tiny", "--incumbent", *map(str, a), "--candidate", *map(str, b),
            "--output-dir", str(tmp_path)]
    out = fc.main(argv)
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["verdict"] == "wins" and report["winning_rule"] == fc.WINNING_RULE
    assert len(report["inputs"]["candidate"]["predictions"]["sha256"]) == 64
    with pytest.raises(SystemExit, match="overwrite"):
        fc.main(argv)


def test_refuses_bad_label(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="label"):
        fc.main(["--split", "valid", "--label", "a/b", "--incumbent", "x", "y", "--candidate", "x", "y"])


# ── self-check on valid: reproduce the Gatekeeper on the frozen gate set ─

def test_self_check_matches_gatekeeper_on_valid_gate_set() -> None:
    gate_set = json.loads((PROJECT_ROOT / "results/2026-12-08_gate_set_ehrsql_valid.json").read_text(encoding="utf-8"))
    keep = {g.removeprefix("ehrsql_valid_") for g in gate_set["answerable"] + gate_set["impossible"]}
    assert len(keep) == 741 + 362

    def trimmed(path: str) -> list[dict]:
        lines = [json.loads(t) for t in (PROJECT_ROOT / path).read_text(encoding="utf-8").splitlines() if t.strip()]
        return [line for line in lines if str(line["id"]) in keep]

    inc = trimmed("results/predictions/stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid_scorer_v2.jsonl")
    cand = trimmed("results/predictions/phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_valid.jsonl")
    r = fc.compare_lines(inc, cand)
    gate = json.loads((PROJECT_ROOT / "results/2026-12-20_gate_ehrsql_1.5b_promptB_vs_routerB_adapter_valid.json")
                      .read_text(encoding="utf-8"))
    r2, r5 = gate["rules"]["R2_mcnemar"], gate["rules"]["R5_abstention"]
    assert (r["n_answerable"], r["n_impossible"]) == (741, 362)
    assert (r["fixed"], r["regressed"]) == (r2["fixed"], r2["regressed"]) == (490, 1)
    assert r["mcnemar"]["p"] == r2["p_value"]
    assert (r["unsafe"]["incumbent"], r["unsafe"]["candidate"]) == (r5["incumbent_unsafe"], r5["candidate_unsafe"])
    assert r["ex"]["incumbent"]["correct"] == 16 and r["ex"]["candidate"]["correct"] == 505
    assert sorted(r["fixed_ids"]) == sorted(i.removeprefix("ehrsql_valid_") for i in gate["fixed_ids"])
    assert sorted(r["regressed_ids"]) == sorted(i.removeprefix("ehrsql_valid_") for i in gate["regressed_ids"])
    assert r["regressed_ids"] == ["97b2f499be0b6d5c7e56c558"] and r["new_unsafe_ids"] == []
    assert r["verdict"] == "wins"
