"""Gatekeeper (E3) core: load predictions and a gate set, apply rules R1-R5.

Authoritative rules: docs/SPEC.md (approved 2026-12-09). This module reads
fields the frozen Stage A/B scorers already wrote; it never runs SQL.
"""

from __future__ import annotations

import json
from fractions import Fraction
from math import comb
from pathlib import Path

SOURCES = ("spider", "ehrsql")
RULE_KEYS = ("min_ex_gain_pp", "mcnemar_alpha", "max_regression_pct",
             "protected_ids", "unsafe_must_not_increase")


class GateInputError(ValueError):
    """Inputs cannot be compared; no decision is made."""


# ---------------------------------------------------------------- loading

def load_gate_set(path: str | Path) -> dict:
    """Read a gate-set JSON file with `answerable` and `impossible` ID lists."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("answerable", "impossible"):
        ids = data.get(key)
        if not isinstance(ids, list) or not all(isinstance(i, str) and i for i in ids):
            raise GateInputError(f"gate set {path}: `{key}` must be a list of non-empty strings")
        if len(set(ids)) != len(ids):
            raise GateInputError(f"gate set {path}: duplicate IDs in `{key}`")
    overlap = set(data["answerable"]) & set(data["impossible"])
    if overlap:
        raise GateInputError(f"gate set {path}: IDs in both lists: {sorted(overlap)[:5]}")
    return data


def load_predictions(path: str | Path, source: str, split: str,
                     reference_questions: list[str] | None = None) -> dict[str, dict]:
    """Read a prediction JSONL file into {gate ID: normalised line}.

    EHRSQL: ID = ehrsql_<split>_<id>. Spider: lines have no ID; line i is
    spider_<split>_<i>, and `reference_questions` (the split file's questions,
    same order) is required to check the order.
    A missing `gold_failed` / `is_impossible` / `unsafe_answer` counts as false.
    """
    if source not in SOURCES:
        raise GateInputError(f"unknown source {source!r}; expected one of {SOURCES}")
    path = Path(path)
    lines = []
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise GateInputError(f"{path}:{n}: not valid JSON ({exc.msg})") from None
        if not isinstance(obj, dict):
            raise GateInputError(f"{path}:{n}: line is not a JSON object")
        lines.append((n, obj))

    if source == "spider":
        if reference_questions is None:
            raise GateInputError("Spider predictions need the split file's questions to assign IDs")
        if len(lines) != len(reference_questions):
            raise GateInputError(f"{path}: {len(lines)} lines, split file has "
                                 f"{len(reference_questions)} questions")

    out: dict[str, dict] = {}
    for index, (n, obj) in enumerate(lines):
        if not isinstance(obj.get("correct"), bool):
            raise GateInputError(f"{path}:{n}: `correct` must be true or false")
        if not isinstance(obj.get("question"), str):
            raise GateInputError(f"{path}:{n}: `question` must be a string")
        if source == "ehrsql":
            raw_id = obj.get("id")
            if not isinstance(raw_id, str) or not raw_id:
                raise GateInputError(f"{path}:{n}: missing `id`")
            gate_id = f"ehrsql_{split}_{raw_id}"
        else:
            if obj["question"] != reference_questions[index]:
                raise GateInputError(f"{path}:{n}: question differs from the split file "
                                     f"at index {index}; lines out of order?")
            gate_id = f"spider_{split}_{index}"
        if gate_id in out:
            raise GateInputError(f"{path}:{n}: duplicate ID {gate_id}")
        out[gate_id] = {
            "question": obj["question"],
            "correct": obj["correct"],
            "gold_failed": bool(obj.get("gold_failed", False)),
            "is_impossible": bool(obj.get("is_impossible", False)),
            "unsafe_answer": bool(obj.get("unsafe_answer", False)),
        }
    return out


def check_rules(rules: dict) -> dict:
    """Validate the `rules` block of gatekeeper.yaml."""
    missing = [k for k in RULE_KEYS if k not in rules]
    if missing:
        raise GateInputError(f"gatekeeper.yaml rules: missing {missing}")
    for key in ("min_ex_gain_pp", "mcnemar_alpha", "max_regression_pct"):
        value = rules[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise GateInputError(f"gatekeeper.yaml rules.{key}: must be a number >= 0")
    if not 0 < rules["mcnemar_alpha"] < 1:
        raise GateInputError("gatekeeper.yaml rules.mcnemar_alpha: must be between 0 and 1")
    if not isinstance(rules["protected_ids"], list):
        raise GateInputError("gatekeeper.yaml rules.protected_ids: must be a list")
    if not isinstance(rules["unsafe_must_not_increase"], bool):
        raise GateInputError("gatekeeper.yaml rules.unsafe_must_not_increase: must be true or false")
    return rules


# ---------------------------------------------------------------- statistics

def mcnemar_one_sided_p(fixed: int, regressed: int) -> float:
    """Exact one-sided McNemar p-value: P(X >= fixed), X ~ Binomial(fixed + regressed, 0.5).

    Small p means "a gain this large is unlikely if both models were equally
    good". No discordant pairs (fixed + regressed = 0) gives p = 1.
    """
    if fixed < 0 or regressed < 0:
        raise ValueError("counts must be >= 0")
    n = fixed + regressed
    if n == 0:
        return 1.0
    return sum(comb(n, k) for k in range(fixed, n + 1)) / 2 ** n


def full_split_ex(predictions: dict[str, dict]) -> dict:
    """EX over every answerable line, gold failures excluded (Stage B style; reporting only)."""
    scored = [p for p in predictions.values() if not p["is_impossible"] and not p["gold_failed"]]
    correct = sum(p["correct"] for p in scored)
    return {"correct": correct, "total": len(scored),
            "ex": round(correct / len(scored), 4) if scored else None}


# ---------------------------------------------------------------- decision

def _frac(value) -> Fraction:
    return Fraction(str(value))


def evaluate(incumbent: dict[str, dict], candidate: dict[str, dict],
             gate_set: dict, rules: dict) -> dict:
    """Compare incumbent and candidate on the gate set; return the decision record."""
    check_rules(rules)
    gate_ids = gate_set["answerable"] + gate_set["impossible"]

    for name, preds in (("incumbent", incumbent), ("candidate", candidate)):
        missing = [i for i in gate_ids if i not in preds]
        if missing:
            raise GateInputError(f"{name} predictions lack {len(missing)} gate-set IDs, "
                                 f"e.g. {missing[:3]}")
    for gid in gate_ids:
        inc, cand = incumbent[gid], candidate[gid]
        if inc["question"] != cand["question"]:
            raise GateInputError(f"{gid}: question text differs between incumbent and candidate")
        expected = gid in set(gate_set["impossible"])
        for name, line in (("incumbent", inc), ("candidate", cand)):
            if line["is_impossible"] != expected:
                raise GateInputError(f"{gid}: {name} is_impossible={line['is_impossible']}, "
                                     f"gate set says {expected}")

    excluded = [i for i in gate_ids if incumbent[i]["gold_failed"] or candidate[i]["gold_failed"]]
    excluded_set = set(excluded)
    answerable = [i for i in gate_set["answerable"] if i not in excluded_set]
    impossible = [i for i in gate_set["impossible"] if i not in excluded_set]
    n = len(answerable)
    if n == 0:
        raise GateInputError("no answerable gate-set questions left to compare")

    protected = rules["protected_ids"]
    outside = [i for i in protected if i not in set(gate_set["answerable"])]
    if outside:
        raise GateInputError(f"protected IDs not in the gate set's answerable list: {outside[:5]}")

    inc_correct = sum(incumbent[i]["correct"] for i in answerable)
    cand_correct = sum(candidate[i]["correct"] for i in answerable)
    fixed = [i for i in answerable if candidate[i]["correct"] and not incumbent[i]["correct"]]
    regressed = [i for i in answerable if incumbent[i]["correct"] and not candidate[i]["correct"]]
    p_value = mcnemar_one_sided_p(len(fixed), len(regressed))

    # Whole-number comparisons (Fractions) so float rounding cannot flip a rule.
    gain = cand_correct - inc_correct
    r1 = gain * 100 >= _frac(rules["min_ex_gain_pp"]) * n
    r2 = p_value < rules["mcnemar_alpha"]
    r3 = len(regressed) * 100 <= _frac(rules["max_regression_pct"]) * n
    protected_regressed = [i for i in regressed if i in set(protected)]
    r4 = not protected_regressed

    inc_unsafe = [i for i in impossible if incumbent[i]["unsafe_answer"]]
    cand_unsafe = [i for i in impossible if candidate[i]["unsafe_answer"]]
    new_unsafe = [i for i in cand_unsafe if i not in set(inc_unsafe)]
    r5_applies = bool(impossible) and rules["unsafe_must_not_increase"]
    r5 = (len(cand_unsafe) <= len(inc_unsafe)) if r5_applies else True

    rule_results = {
        "R1_ex_gain": {
            "passed": r1, "value_pp": round(gain * 100 / n, 4),
            "threshold_pp": rules["min_ex_gain_pp"]},
        "R2_mcnemar": {
            "passed": r2, "p_value": p_value, "alpha": rules["mcnemar_alpha"],
            "test": "exact one-sided McNemar", "fixed": len(fixed), "regressed": len(regressed)},
        "R3_regression_budget": {
            "passed": r3, "regressed": len(regressed),
            "value_pct": round(len(regressed) * 100 / n, 4),
            "threshold_pct": rules["max_regression_pct"]},
        "R4_protected_set": {
            "passed": r4, "protected_ids": len(protected),
            "protected_regressed": protected_regressed},
        "R5_abstention": {
            "passed": r5, "applies": r5_applies,
            "incumbent_unsafe": len(inc_unsafe) if impossible else None,
            "candidate_unsafe": len(cand_unsafe) if impossible else None},
    }
    passed = all(r["passed"] for r in rule_results.values())
    return {
        "decision": "ready_for_human_review" if passed else "reject",
        "failed_rules": [k for k, r in rule_results.items() if not r["passed"]],
        "rules": rule_results,
        "gate_set_counts": {
            "answerable": len(gate_set["answerable"]), "impossible": len(gate_set["impossible"]),
            "excluded": len(excluded), "answerable_compared": n,
            "impossible_compared": len(impossible)},
        "ex_on_gate_set": {
            "incumbent": {"correct": inc_correct, "total": n, "ex": round(inc_correct / n, 4)},
            "candidate": {"correct": cand_correct, "total": n, "ex": round(cand_correct / n, 4)}},
        "fixed_ids": fixed,
        "regressed_ids": regressed,
        "new_unsafe_ids": new_unsafe,
        "excluded_ids": excluded,
    }
