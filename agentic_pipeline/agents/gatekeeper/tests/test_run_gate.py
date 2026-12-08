"""Tests for run_gate.py: command line, refusals, output file (tiny made-up files)."""

import datetime as dt
import hashlib
import json

import pytest

from agentic_pipeline.agents.gatekeeper.gate import GateInputError
from agentic_pipeline.agents.gatekeeper.run_gate import DEFAULT_CONFIG, main, parse_args, run

TODAY = dt.date(2026, 12, 9)


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def ehr_line(i, correct, impossible=False, unsafe=False):
    return {"id": f"q{i}", "question": f"question {i}", "correct": correct,
            "is_impossible": impossible, "unsafe_answer": unsafe, "gold_failed": False}


@pytest.fixture
def ehrsql_files(tmp_path):
    """20 answerable + 2 impossible. Candidate fixes 5, breaks 0 -> passes every rule."""
    inc = [ehr_line(i, i < 10) for i in range(20)] + [ehr_line(f"x{i}", True, impossible=True)
                                                       for i in range(2)]
    cand = [ehr_line(i, i < 15) for i in range(20)] + [ehr_line(f"x{i}", True, impossible=True)
                                                        for i in range(2)]
    gate = {"name": "toy_gate", "source_split": "valid",
            "answerable": [f"ehrsql_valid_q{i}" for i in range(20)],
            "impossible": ["ehrsql_valid_qx0", "ehrsql_valid_qx1"]}
    (tmp_path / "gate.json").write_text(json.dumps(gate))
    return {"inc": write_jsonl(tmp_path / "inc.jsonl", inc),
            "cand": write_jsonl(tmp_path / "cand.jsonl", cand),
            "gate": tmp_path / "gate.json", "out": tmp_path / "out"}


def argv(files, split="valid", run_name="toy", source="ehrsql", extra=()):
    return ["--source", source, "--split", split, "--incumbent", str(files["inc"]),
            "--candidate", str(files["cand"]), "--gate-set", str(files["gate"]),
            "--run-name", run_name, "--output-dir", str(files["out"]), *extra]


def test_run_writes_decision_file(ehrsql_files):
    path = run(parse_args(argv(ehrsql_files)), today=TODAY)
    assert path.name == "2026-12-09_gate_toy.json"
    record = json.loads(path.read_text())
    assert record["decision"] == "ready_for_human_review"
    assert record["human_review"] == "pending"
    assert record["ex_on_gate_set"]["candidate"] == {"correct": 15, "total": 20, "ex": 0.75}
    assert len(record["fixed_ids"]) == 5 and record["regressed_ids"] == []
    assert record["inputs"]["incumbent"]["sha256"] == hashlib.sha256(
        ehrsql_files["inc"].read_bytes()).hexdigest()
    assert record["inputs"]["gate_set"]["name"] == "toy_gate"
    assert record["thresholds"]["max_regression_pct"] == 5.0
    assert record["ex_on_full_split_reporting_only"]["incumbent"]["total"] == 20
    assert record["command"].endswith("--output-dir " + str(ehrsql_files["out"]))
    assert record["git_commit"]


def test_rejected_candidate_needs_no_review(ehrsql_files):
    path = run(parse_args(argv({**ehrsql_files, "inc": ehrsql_files["cand"],
                                "cand": ehrsql_files["inc"]})), today=TODAY)
    record = json.loads(path.read_text())
    assert record["decision"] == "reject"
    assert record["human_review"] == "not_needed"
    assert "R3_regression_budget" in record["failed_rules"]


def test_test_split_is_refused(ehrsql_files):
    with pytest.raises(GateInputError, match="final reporting only"):
        run(parse_args(argv(ehrsql_files, split="test")), today=TODAY)
    assert not ehrsql_files["out"].exists()


def test_gate_set_split_must_match(ehrsql_files):
    with pytest.raises(GateInputError, match="gate set is from split 'valid'"):
        run(parse_args(argv(ehrsql_files, split="dev")), today=TODAY)


def test_never_overwrites(ehrsql_files):
    path = run(parse_args(argv(ehrsql_files)), today=TODAY)
    before = path.read_text()
    with pytest.raises(FileExistsError, match="never overwrites"):
        run(parse_args(argv(ehrsql_files)), today=TODAY)
    assert path.read_text() == before


def test_bad_run_name_is_refused(ehrsql_files):
    with pytest.raises(GateInputError, match="run-name"):
        run(parse_args(argv(ehrsql_files, run_name="../escape")), today=TODAY)


def test_missing_prediction_file_is_an_error(ehrsql_files, tmp_path):
    files = {**ehrsql_files, "cand": tmp_path / "nope.jsonl"}
    with pytest.raises(GateInputError, match="not found"):
        run(parse_args(argv(files)), today=TODAY)


def test_bad_config_is_an_error(ehrsql_files, tmp_path):
    config = tmp_path / "bad.yaml"
    config.write_text("rules: {min_ex_gain_pp: 1.0}\nrunner: {}\n")
    with pytest.raises(GateInputError, match="missing"):
        run(parse_args(argv(ehrsql_files, extra=["--config", str(config)])), today=TODAY)
    config.write_text("just text\n")
    with pytest.raises(GateInputError, match="needs `rules`"):
        run(parse_args(argv(ehrsql_files, extra=["--config", str(config)])), today=TODAY)


def test_spider_uses_split_file_order(tmp_path):
    split = tmp_path / "dev_eval.json"
    split.write_text(json.dumps([{"question": f"s{i}"} for i in range(4)]))
    inc = write_jsonl(tmp_path / "inc.jsonl", [{"question": f"s{i}", "correct": i < 2} for i in range(4)])
    cand = write_jsonl(tmp_path / "cand.jsonl", [{"question": f"s{i}", "correct": True} for i in range(4)])
    gate = tmp_path / "gate.json"
    gate.write_text(json.dumps({"source_split": "dev_eval", "impossible": [],
                                "answerable": [f"spider_dev_eval_{i}" for i in range(4)]}))
    files = {"inc": inc, "cand": cand, "gate": gate, "out": tmp_path / "out"}
    record = json.loads(run(parse_args(argv(files, source="spider", split="dev_eval",
                                            extra=["--split-file", str(split)])),
                            today=TODAY).read_text())
    assert record["fixed_ids"] == ["spider_dev_eval_2", "spider_dev_eval_3"]
    assert record["rules"]["R5_abstention"]["applies"] is False


def test_main_returns_2_and_writes_nothing_on_input_error(ehrsql_files, capsys):
    assert main(argv(ehrsql_files, split="test")) == 2
    assert "no decision made" in capsys.readouterr().err
    assert not ehrsql_files["out"].exists()


def test_main_prints_summary(ehrsql_files, capsys):
    assert main(argv(ehrsql_files)) == 0
    out = capsys.readouterr().out
    assert "decision: ready_for_human_review" in out
    assert "gate-set EX: incumbent 10/20, candidate 15/20" in out


def test_shipped_config_matches_agreed_rules():
    from agentic_pipeline.agents.gatekeeper.run_gate import load_config
    rules = load_config(DEFAULT_CONFIG)["rules"]
    assert rules == {"min_ex_gain_pp": 1.0, "mcnemar_alpha": 0.05, "max_regression_pct": 5.0,
                     "protected_ids": [], "unsafe_must_not_increase": True}
    assert load_config(DEFAULT_CONFIG)["runner"]["refused_splits"] == ["test"]
