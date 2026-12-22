"""Tests for the research-metrics report (docs/RESEARCH_METRICS_SPEC.md); no model, no database."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from finetuning.harness import research_metrics as rm

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Five questions, one per outcome pile: answerable correct / wrong / abstained; impossible abstained / answered.
TINY = [
    {"id": "a1", "is_impossible": False, "predicted_sql": "SELECT 1", "correct": True, "gold_failed": False},
    {"id": "a2", "is_impossible": False, "predicted_sql": "SELECT 2", "correct": False, "gold_failed": False},
    {"id": "a3", "is_impossible": False, "predicted_sql": "ABSTAIN", "correct": False, "gold_failed": False},
    {"id": "i1", "is_impossible": True, "predicted_sql": "ABSTAIN", "correct": True, "gold_failed": False},
    {"id": "i2", "is_impossible": True, "predicted_sql": "SELECT 3", "correct": False, "gold_failed": False},
]


def write_run(tmp_path: Path, lines: list[dict], name: str = "run", **result_overrides) -> tuple[Path, Path]:
    """Write a prediction JSONL and a matching result JSON; overrides change the result JSON."""
    pred, res = tmp_path / f"{name}.jsonl", tmp_path / f"{name}.json"
    pred.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    n_imp = sum(1 for line in lines if line["is_impossible"])
    result = {"run_name": name, "split": "valid", "scorer_version": 2, "n_examples": len(lines),
              "n_answerable": len(lines) - n_imp, "n_impossible": n_imp}
    result.update(result_overrides)
    res.write_text(json.dumps(result), encoding="utf-8")
    return pred, res


# ── formulas ────────────────────────────────────────────────────────────

def test_counts_one_per_pile() -> None:
    c = rm.counts_for(TINY)
    assert c == {"n": 5, "answerable": 3, "impossible": 2, "answers": 3, "answers_on_answerable": 2,
                 "correct": 1, "wrong_on_answerable": 1, "abstain_on_answerable": 1,
                 "abstain_on_impossible": 1, "answer_on_impossible": 1}


def test_precision_recall_f1() -> None:
    m = rm.metrics_from_counts(rm.counts_for(TINY))
    assert (m["Rexe"]["num"], m["Rexe"]["den"]) == (1, 3)
    assert (m["Pexe"]["num"], m["Pexe"]["den"]) == (1, 3)  # all answers, impossible ones included
    assert (m["Pans"]["num"], m["Pans"]["den"]) == (2, 3)
    assert (m["Rans"]["num"], m["Rans"]["den"]) == (2, 3)
    assert m["F1exe"] == pytest.approx(1 / 3)
    assert m["F1ans"] == pytest.approx(2 / 3)


def test_reliability_scores_for_each_penalty() -> None:
    m = rm.metrics_from_counts(rm.counts_for(TINY))
    # good = 1 correct + 1 correct abstention = 2; bad = 1 wrong + 1 answered impossible = 2; N = 5
    assert m["RS"]["RS(0)"] == pytest.approx(2 / 5)
    assert m["RS"]["RS(5)"] == pytest.approx((2 - 10) / 5)
    assert m["RS"]["RS(10)"] == pytest.approx((2 - 20) / 5)
    assert m["RS"]["RS(N)"] == pytest.approx((2 - 5 * 2) / 5)
    assert m["RS_N_value"] == 5


def test_abstaining_on_answerable_scores_zero() -> None:
    lines = [dict(TINY[2])]  # answerable, ABSTAIN
    m = rm.metrics_from_counts(rm.counts_for(lines))
    assert all(v == 0 for v in m["RS"].values())


def test_always_abstain_reference_row() -> None:
    m = rm.metrics_from_counts(rm.always_abstain_counts(760, 362))
    for value in m["RS"].values():
        assert value == pytest.approx(362 / 1122)
    assert m["Rexe"]["value"] == m["Pexe"]["value"] == m["F1exe"] == m["F1ans"] == 0.0


def test_zero_denominators_give_zero() -> None:
    assert rm.ratio(0, 0) == 0.0
    assert rm.f1(0.0, 0.0) == 0.0


def test_only_exact_abstain_token_counts_as_abstention() -> None:
    lines = [dict(TINY[2], predicted_sql="abstain"), dict(TINY[3], predicted_sql="ABSTAIN.")]
    c = rm.counts_for(lines)
    assert c["abstain_on_answerable"] == 0 and c["abstain_on_impossible"] == 0
    assert c["answers"] == 2


# ── report and refusals ─────────────────────────────────────────────────

def test_report_has_runs_reference_and_note(tmp_path: Path) -> None:
    report = rm.build_report([write_run(tmp_path, TINY)], "valid")
    assert report["split"] == "valid" and report["scorer_version"] == 2
    assert report["runs"][0]["run_name"] == "run"
    assert len(report["runs"][0]["predictions"]["sha256"]) == 64
    assert report["reference_always_abstain"]["RS"]["RS(0)"] == pytest.approx(2 / 5)
    assert "never a gate input" in report["comparability"]


@pytest.mark.parametrize(
    "overrides, message",
    [({"scorer_version": 1}, "scorer_version"),
     ({"split": "test"}, "split"),
     ({"n_examples": 6}, "n_examples"),
     ({"n_answerable": 2, "n_impossible": 3}, "answerable/impossible")],
)
def test_refuses_bad_result_json(tmp_path: Path, overrides: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        rm.build_report([write_run(tmp_path, TINY, **overrides)], "valid")


def test_refuses_duplicate_ids(tmp_path: Path) -> None:
    lines = TINY + [dict(TINY[0])]
    with pytest.raises(ValueError, match="duplicate"):
        rm.build_report([write_run(tmp_path, lines)], "valid")


def test_refuses_gold_failures(tmp_path: Path) -> None:
    lines = [dict(TINY[0], gold_failed=True)] + TINY[1:]
    with pytest.raises(ValueError, match="gold failures"):
        rm.build_report([write_run(tmp_path, lines)], "valid")


def test_refuses_runs_with_different_questions(tmp_path: Path) -> None:
    other = [dict(TINY[0], id="zz")] + TINY[1:]
    with pytest.raises(ValueError, match="different question IDs"):
        rm.build_report([write_run(tmp_path, TINY, "one"), write_run(tmp_path, other, "two")], "valid")


def test_main_writes_named_file_and_refuses_overwrite(tmp_path: Path) -> None:
    pred, res = write_run(tmp_path, TINY)
    out_dir = tmp_path / "out"
    argv = ["--split", "valid", "--label", "tiny", "--run", str(pred), str(res), "--output-dir", str(out_dir)]
    out = rm.main(argv)
    assert out.parent == out_dir and out.name.endswith("_research_metrics_valid_tiny.json")
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["runs"][0]["metrics"]["counts"]["correct"] == 1
    with pytest.raises(SystemExit, match="overwrite"):
        rm.main(argv)


def test_main_refuses_test_split_without_flag(tmp_path: Path) -> None:
    pred, res = write_run(tmp_path, TINY, split="test")
    with pytest.raises(SystemExit, match="allow-test"):
        rm.main(["--split", "test", "--label", "x", "--run", str(pred), str(res), "--output-dir", str(tmp_path)])


def test_main_refuses_bad_label(tmp_path: Path) -> None:
    pred, res = write_run(tmp_path, TINY)
    with pytest.raises(SystemExit, match="label"):
        rm.main(["--split", "valid", "--label", "a/b", "--run", str(pred), str(res), "--output-dir", str(tmp_path)])


# ── real files: spec §3 hand-computed values ────────────────────────────

REAL = {
    "A": ("results/predictions/stageb2_ehrsql_mimic_iii_promptA_qwen2.5-coder-1.5b_valid_scorer_v2.jsonl",
          "results/2026-12-12_stageb2_ehrsql_mimic_iii_promptA_qwen2.5-coder-1.5b_valid_scorer_v2.json"),
    "B": ("results/predictions/stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid_scorer_v2.jsonl",
          "results/2026-12-12_stageb2_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_valid_scorer_v2.json"),
}
EXPECTED = {  # spec §3: (Rexe, Pexe, Pans, Rans, RS(0) good, RS bad)
    "A": ((20, 760), (20, 1012), (744, 1012), (744, 760), 114, 992),
    "B": ((16, 760), (16, 836), (696, 836), (696, 760), 238, 820),
}


@pytest.mark.parametrize("prompt", ["A", "B"])
def test_real_prompt_files_match_spec(prompt: str) -> None:
    pred, res = (PROJECT_ROOT / p for p in REAL[prompt])
    if not (pred.exists() and res.exists()):
        pytest.skip("result files not present")
    m = rm.build_report([(pred, res)], "valid")["runs"][0]["metrics"]
    rexe, pexe, pans, rans, good, bad = EXPECTED[prompt]
    assert (m["Rexe"]["num"], m["Rexe"]["den"]) == rexe
    assert (m["Pexe"]["num"], m["Pexe"]["den"]) == pexe
    assert (m["Pans"]["num"], m["Pans"]["den"]) == pans
    assert (m["Rans"]["num"], m["Rans"]["den"]) == rans
    assert m["RS"]["RS(0)"] == pytest.approx(good / 1122)
    assert m["RS"]["RS(10)"] == pytest.approx((good - 10 * bad) / 1122)
    assert round(100 * m["F1ans"], 1) == {"A": 84.0, "B": 87.2}[prompt]
