"""Tests for gate.py on tiny made-up prediction files (no real data)."""

import json

import pytest

from agentic_pipeline.agents.gatekeeper.gate import (
    GateInputError, check_rules, evaluate, full_split_ex, load_gate_set,
    load_predictions, mcnemar_one_sided_p)

RULES = {"min_ex_gain_pp": 1.0, "mcnemar_alpha": 0.05, "max_regression_pct": 5.0,
         "protected_ids": [], "unsafe_must_not_increase": True}


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def ehr(i, correct, impossible=False, unsafe=False, gold_failed=False):
    return {"id": f"q{i}", "question": f"question {i}", "correct": correct,
            "is_impossible": impossible, "unsafe_answer": unsafe, "gold_failed": gold_failed}


def preds(rows):
    """In-memory equivalent of load_predictions for EHRSQL lines."""
    return {f"ehrsql_valid_{r['id']}": {
        "question": r["question"], "correct": r["correct"], "gold_failed": r["gold_failed"],
        "is_impossible": r["is_impossible"], "unsafe_answer": r["unsafe_answer"]} for r in rows}


def make_case(n, inc_correct, fixed, regressed):
    """n answerable questions: incumbent right on the first inc_correct; candidate
    fixes `fixed` of the wrong ones and breaks `regressed` of the right ones."""
    inc, cand = [], []
    for i in range(n):
        inc_ok = i < inc_correct
        if inc_ok:
            cand_ok = i >= regressed
        else:
            cand_ok = i - inc_correct < fixed
        inc.append(ehr(i, inc_ok))
        cand.append(ehr(i, cand_ok))
    gate = {"answerable": [f"ehrsql_valid_q{i}" for i in range(n)], "impossible": []}
    return preds(inc), preds(cand), gate


# ---------------------------------------------------------------- McNemar

@pytest.mark.parametrize("fixed, regressed, expected", [
    (0, 0, 1.0),
    (1, 0, 0.5),
    (5, 0, 1 / 32),
    (10, 2, 79 / 4096),            # (C(12,10)+C(12,11)+C(12,12)) / 2^12
    (0, 4, 1.0),
    (3, 1, 5 / 16),
])
def test_mcnemar_exact_values(fixed, regressed, expected):
    assert mcnemar_one_sided_p(fixed, regressed) == pytest.approx(expected, abs=1e-12)


def test_mcnemar_rejects_negative_counts():
    with pytest.raises(ValueError):
        mcnemar_one_sided_p(-1, 2)


# ---------------------------------------------------------------- decisions

def test_all_rules_pass_gives_ready_for_human_review():
    inc, cand, gate = make_case(n=100, inc_correct=50, fixed=10, regressed=2)
    result = evaluate(inc, cand, gate, RULES)
    assert result["decision"] == "ready_for_human_review"
    assert result["failed_rules"] == []
    assert result["ex_on_gate_set"]["incumbent"] == {"correct": 50, "total": 100, "ex": 0.5}
    assert result["ex_on_gate_set"]["candidate"]["correct"] == 58
    assert len(result["fixed_ids"]) == 10 and len(result["regressed_ids"]) == 2
    assert result["rules"]["R5_abstention"]["applies"] is False


def test_r1_boundary_exactly_one_point_passes():
    # +1 question out of 100 = exactly 1.0 pp
    inc, cand, gate = make_case(n=100, inc_correct=50, fixed=1, regressed=0)
    assert evaluate(inc, cand, gate, RULES)["rules"]["R1_ex_gain"]["passed"] is True


def test_r1_below_one_point_fails():
    # +1 question out of 200 = 0.5 pp
    inc, cand, gate = make_case(n=200, inc_correct=50, fixed=1, regressed=0)
    result = evaluate(inc, cand, gate, RULES)
    assert result["rules"]["R1_ex_gain"]["passed"] is False
    assert result["decision"] == "reject"


def test_r2_gain_not_beyond_chance_rejects():
    # gain 2 pp passes R1, but 3 fixed vs 1 regressed: p = 5/16
    inc, cand, gate = make_case(n=100, inc_correct=50, fixed=3, regressed=1)
    result = evaluate(inc, cand, gate, RULES)
    assert result["rules"]["R1_ex_gain"]["passed"] is True
    assert result["rules"]["R2_mcnemar"]["passed"] is False
    assert result["failed_rules"] == ["R2_mcnemar"]


@pytest.mark.parametrize("regressed, passed", [(5, True), (6, False)])
def test_r3_regression_budget_boundary(regressed, passed):
    inc, cand, gate = make_case(n=100, inc_correct=50, fixed=30, regressed=regressed)
    assert evaluate(inc, cand, gate, RULES)["rules"]["R3_regression_budget"]["passed"] is passed


def test_r4_protected_regression_rejects():
    inc, cand, gate = make_case(n=100, inc_correct=50, fixed=10, regressed=1)
    rules = dict(RULES, protected_ids=["ehrsql_valid_q0"])   # q0 is the regressed one
    result = evaluate(inc, cand, gate, rules)
    assert result["rules"]["R4_protected_set"]["protected_regressed"] == ["ehrsql_valid_q0"]
    assert result["failed_rules"] == ["R4_protected_set"]


def test_protected_id_outside_gate_set_is_an_error():
    inc, cand, gate = make_case(n=10, inc_correct=5, fixed=1, regressed=0)
    with pytest.raises(GateInputError, match="protected IDs"):
        evaluate(inc, cand, gate, dict(RULES, protected_ids=["ehrsql_valid_nope"]))


def _with_impossible(inc_unsafe, cand_unsafe):
    inc, cand, gate = make_case(n=100, inc_correct=50, fixed=10, regressed=0)
    inc_rows = [ehr(f"x{i}", not (i < inc_unsafe), impossible=True, unsafe=i < inc_unsafe)
                for i in range(4)]
    cand_rows = [ehr(f"x{i}", not (i >= 4 - cand_unsafe), impossible=True,
                     unsafe=i >= 4 - cand_unsafe) for i in range(4)]
    inc.update(preds(inc_rows))
    cand.update(preds(cand_rows))
    gate["impossible"] = [f"ehrsql_valid_qx{i}" for i in range(4)]
    return evaluate(inc, cand, gate, RULES)


def test_r5_more_unsafe_answers_rejects_and_lists_new_ones():
    result = _with_impossible(inc_unsafe=1, cand_unsafe=2)
    assert result["rules"]["R5_abstention"] == {
        "passed": False, "applies": True, "incumbent_unsafe": 1, "candidate_unsafe": 2}
    assert result["new_unsafe_ids"] == ["ehrsql_valid_qx2", "ehrsql_valid_qx3"]
    assert result["failed_rules"] == ["R5_abstention"]


def test_r5_equal_unsafe_answers_pass():
    result = _with_impossible(inc_unsafe=2, cand_unsafe=2)
    assert result["rules"]["R5_abstention"]["passed"] is True
    assert result["decision"] == "ready_for_human_review"


def test_impossible_questions_do_not_count_as_regressions():
    # incumbent abstains correctly on x0, candidate answers it with SQL (unsafe)
    result = _with_impossible(inc_unsafe=0, cand_unsafe=1)
    assert result["regressed_ids"] == []
    assert result["new_unsafe_ids"] == ["ehrsql_valid_qx3"]


def test_gold_failure_in_either_file_is_excluded_from_both():
    inc_rows = [ehr(i, i < 5) for i in range(10)]
    cand_rows = [ehr(i, i < 5) for i in range(10)]
    cand_rows[0]["gold_failed"] = True       # incumbent right, candidate "wrong" only because gold failed
    cand_rows[0]["correct"] = False
    gate = {"answerable": [f"ehrsql_valid_q{i}" for i in range(10)], "impossible": []}
    result = evaluate(preds(inc_rows), preds(cand_rows), gate, RULES)
    assert result["excluded_ids"] == ["ehrsql_valid_q0"]
    assert result["regressed_ids"] == []
    assert result["gate_set_counts"]["answerable_compared"] == 9
    assert result["ex_on_gate_set"]["incumbent"]["correct"] == 4


# ---------------------------------------------------------------- input errors

def test_missing_gate_id_is_an_error():
    inc, cand, gate = make_case(n=5, inc_correct=2, fixed=1, regressed=0)
    del cand["ehrsql_valid_q3"]
    with pytest.raises(GateInputError, match="candidate predictions lack 1"):
        evaluate(inc, cand, gate, RULES)


def test_question_mismatch_is_an_error():
    inc, cand, gate = make_case(n=5, inc_correct=2, fixed=1, regressed=0)
    cand["ehrsql_valid_q1"]["question"] = "something else"
    with pytest.raises(GateInputError, match="question text differs"):
        evaluate(inc, cand, gate, RULES)


def test_impossible_flag_must_match_gate_set():
    inc, cand, gate = make_case(n=5, inc_correct=2, fixed=1, regressed=0)
    inc["ehrsql_valid_q1"]["is_impossible"] = True
    with pytest.raises(GateInputError, match="is_impossible"):
        evaluate(inc, cand, gate, RULES)


def test_no_answerable_questions_left_is_an_error():
    rows = [ehr(0, True, gold_failed=True)]
    gate = {"answerable": ["ehrsql_valid_q0"], "impossible": []}
    with pytest.raises(GateInputError, match="no answerable"):
        evaluate(preds(rows), preds(rows), gate, RULES)


@pytest.mark.parametrize("bad", [
    {"mcnemar_alpha": 0}, {"mcnemar_alpha": 1.5}, {"max_regression_pct": -1},
    {"min_ex_gain_pp": True}, {"protected_ids": "x"}, {"unsafe_must_not_increase": "yes"}])
def test_bad_rules_are_errors(bad):
    with pytest.raises(GateInputError):
        check_rules(dict(RULES, **bad))


def test_missing_rule_is_an_error():
    rules = dict(RULES)
    del rules["mcnemar_alpha"]
    with pytest.raises(GateInputError, match="missing"):
        check_rules(rules)


# ---------------------------------------------------------------- loading

def test_load_ehrsql_predictions(tmp_path):
    path = write_jsonl(tmp_path / "p.jsonl", [ehr(1, True), ehr(2, False, impossible=True, unsafe=True)])
    out = load_predictions(path, "ehrsql", "valid")
    assert set(out) == {"ehrsql_valid_q1", "ehrsql_valid_q2"}
    assert out["ehrsql_valid_q2"]["unsafe_answer"] is True


def test_load_ehrsql_predictions_with_stage_b3_latency_field(tmp_path):
    """Stage B3 prediction lines carry `latency_ms`; the gate reads the same fields as before."""
    rows = [dict(ehr(1, True), latency_ms=812.4), dict(ehr(2, False), latency_ms=901.0)]
    out = load_predictions(write_jsonl(tmp_path / "p.jsonl", rows), "ehrsql", "valid")
    assert out == preds([ehr(1, True), ehr(2, False)])


def test_load_spider_assigns_ids_by_order_and_defaults_missing_fields(tmp_path):
    rows = [{"question": "a", "correct": True}, {"question": "b", "correct": False, "gold_failed": True}]
    out = load_predictions(write_jsonl(tmp_path / "s.jsonl", rows), "spider", "dev_eval",
                           reference_questions=["a", "b"])
    assert out["spider_dev_eval_0"] == {"question": "a", "correct": True, "gold_failed": False,
                                        "is_impossible": False, "unsafe_answer": False}
    assert out["spider_dev_eval_1"]["gold_failed"] is True


def test_spider_order_or_length_mismatch_is_an_error(tmp_path):
    path = write_jsonl(tmp_path / "s.jsonl", [{"question": "a", "correct": True},
                                              {"question": "b", "correct": True}])
    with pytest.raises(GateInputError, match="out of order"):
        load_predictions(path, "spider", "dev_eval", reference_questions=["b", "a"])
    with pytest.raises(GateInputError, match="2 lines"):
        load_predictions(path, "spider", "dev_eval", reference_questions=["a"])
    with pytest.raises(GateInputError, match="need the split file"):
        load_predictions(path, "spider", "dev_eval")


@pytest.mark.parametrize("line, message", [
    ("not json", "not valid JSON"),
    ('["a"]', "not a JSON object"),
    ('{"id": "q1", "question": "x", "correct": "yes"}', "`correct`"),
    ('{"id": "q1", "correct": true}', "`question`"),
    ('{"question": "x", "correct": true}', "missing `id`"),
])
def test_bad_prediction_lines_are_errors(tmp_path, line, message):
    path = tmp_path / "p.jsonl"
    path.write_text(line + "\n", encoding="utf-8")
    with pytest.raises(GateInputError, match=message):
        load_predictions(path, "ehrsql", "valid")


def test_duplicate_prediction_id_is_an_error(tmp_path):
    path = write_jsonl(tmp_path / "p.jsonl", [ehr(1, True), ehr(1, False)])
    with pytest.raises(GateInputError, match="duplicate ID"):
        load_predictions(path, "ehrsql", "valid")


def test_unknown_source_is_an_error(tmp_path):
    with pytest.raises(GateInputError, match="unknown source"):
        load_predictions(tmp_path / "p.jsonl", "bird", "dev")


def test_load_gate_set_checks_lists(tmp_path):
    good = tmp_path / "g.json"
    good.write_text(json.dumps({"answerable": ["a", "b"], "impossible": ["c"]}))
    assert load_gate_set(good)["impossible"] == ["c"]
    for bad, message in [({"answerable": ["a", "a"], "impossible": []}, "duplicate"),
                         ({"answerable": ["a"], "impossible": ["a"]}, "both lists"),
                         ({"answerable": ["a"]}, "`impossible`")]:
        good.write_text(json.dumps(bad))
        with pytest.raises(GateInputError, match=message):
            load_gate_set(good)


def test_full_split_ex_excludes_impossible_and_gold_failures():
    rows = preds([ehr(1, True), ehr(2, False), ehr(3, True, gold_failed=True),
                  ehr(4, True, impossible=True)])
    assert full_split_ex(rows) == {"correct": 1, "total": 2, "ex": 0.5}
