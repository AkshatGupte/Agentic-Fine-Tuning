"""Tests for the Phase 4 example store and BM25 retrieval (no GPU, no download)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from finetuning.harness.ehrsql_retrieval import (
    BM25Index, build_store, load_store, store_ids, template_recall, tokenize)

ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = ROOT / "data/raw/ehrsql/dataset/ehrsql"
SFT_REPORT = ROOT / "results/2026-11-10_stageb3_ehrsql_mimic_iii_sft_prep.json"
SLICE = ROOT / "results/2026-12-09_stageb3_ehrsql_train_slice.json"


def rec(id_: str, question: str, q_tag: str = "t", impossible: bool = False, split: str = "train") -> dict:
    return {"id": id_, "question": question, "query": None if impossible else f"select '{id_}'",
            "q_tag": q_tag, "is_impossible": impossible, "split": split}


def test_tokenize_lowercases_and_splits_on_punctuation() -> None:
    assert tokenize("What's the DOB of patient 10855?") == ["what", "s", "the", "dob", "of", "patient", "10855"]


def test_store_ids_drop_length_dropped_and_slice() -> None:
    assert store_ids(["a", "b", "c", "d"], ["b"], ["c"]) == {"a", "d"}


def test_store_ids_refuse_slice_outside_sft() -> None:
    with pytest.raises(ValueError, match="slice IDs are not SFT IDs"):
        store_ids(["a", "b"], ["b"], ["b"])


def test_build_store_keeps_answerable_train_only_sorted_by_id() -> None:
    train = [rec("z", "q z"), rec("a", "q a"), rec("m", "q m", impossible=True), rec("d", "q d"), rec("s", "q s")]
    store = build_store(train, dropped_ids=["d"], slice_ids=["s"], expected=2)
    assert [r["id"] for r in store] == ["a", "z"]
    assert set(store[0]) == {"id", "question", "query", "q_tag"}


def test_build_store_checks_size_and_split() -> None:
    with pytest.raises(ValueError, match="expected 3"):
        build_store([rec("a", "q"), rec("b", "q")], [], [], expected=3)
    with pytest.raises(ValueError, match="train records only"):
        build_store([rec("a", "q"), rec("b", "q", split="valid")], [], [], expected=None)


def test_best_overlap_ranks_first_and_rare_word_beats_common_word() -> None:
    store = [rec("1", "what is the dose of aspirin"), rec("2", "what is the route of heparin"),
             rec("3", "what is the dose of heparin"), rec("4", "count the patients")]
    index = BM25Index(store)
    assert index.top_k("dose of heparin", 1)[0]["id"] == "3"
    # "heparin" appears in 2 questions, "the" in 4: the rare word decides
    assert {r["id"] for r in index.top_k("the heparin", 2)} == {"2", "3"}


def test_ties_broken_by_id_and_results_repeat() -> None:
    store = [rec("b", "same words here"), rec("a", "same words here"), rec("c", "other text")]
    index = BM25Index(store)
    assert [r["id"] for r in index.top_k("same words", 3)] == ["a", "b", "c"]
    assert index.top_k("same words", 3) == index.top_k("same words", 3)


def test_q_tag_never_changes_ranking() -> None:
    questions = ["dose of aspirin", "route of heparin", "count patients", "dose of heparin"]
    one = BM25Index([rec(str(i), q, q_tag="x") for i, q in enumerate(questions)])
    two = BM25Index([rec(str(i), q, q_tag=f"y{i}") for i, q in enumerate(questions)])
    for query in ["heparin dose", "patients", "aspirin route"]:
        assert [r["id"] for r in one.top_k(query, 4)] == [r["id"] for r in two.top_k(query, 4)]


def test_top_k_fills_with_zero_scores_and_caps_at_store_size() -> None:
    index = BM25Index([rec("b", "alpha"), rec("a", "beta")])
    assert [r["id"] for r in index.top_k("gamma", 5)] == ["a", "b"]
    with pytest.raises(ValueError):
        index.top_k("alpha", 0)


def test_template_recall_counts_same_template_hits() -> None:
    index = BM25Index([rec("1", "dose of aspirin", "dose"), rec("2", "route of heparin", "route")])
    queries = [rec("q1", "aspirin dose please", "dose"), rec("q2", "aspirin route", "route")]
    assert template_recall(index, queries, [1, 2]) == {1: 1, 2: 2}


@pytest.mark.skipif(not (DATA_ROOT / "mimic_iii/train.json").is_file(), reason="EHRSQL data not present locally")
def test_real_store_and_slice_recall_match_spec() -> None:
    store = load_store(DATA_ROOT, SFT_REPORT, SLICE)
    assert len(store) == 8459
    assert len({r["q_tag"] for r in store}) == 167
    slice_ids = set(json.loads(SLICE.read_text())["slice_ids"])
    train = json.loads((DATA_ROOT / "mimic_iii/train.json").read_text())
    queries = [r for r in train if r["id"] in slice_ids]
    assert len(queries) == 500 and not slice_ids & {r["id"] for r in store}
    recall = template_recall(BM25Index(store), queries, [1, 3, 5, 10])
    assert recall == {1: 354, 3: 436, 5: 465, 10: 483}


# ---------------------------------------------------------------- retrieval_report.py
from finetuning.harness.retrieval_report import evaluate_queries, gate_answerable_ids  # noqa: E402


def test_evaluate_queries_counts_recall_exact_sql_and_time() -> None:
    store = [rec("1", "dose of aspirin", "dose"), rec("2", "route of heparin", "route")]
    store[0]["query"] = "select 'dose aspirin'"
    index = BM25Index(store)
    queries = [dict(rec("q1", "aspirin dose please", "dose"), query="select 'dose aspirin'"),
               dict(rec("q2", "aspirin route", "route"), query="select 'other'")]
    out = evaluate_queries(index, queries, [1, 2], k=2)
    assert out["n"] == 2 and out["template_recall_at"] == {"1": 1, "2": 2}
    assert out["exact_sql_in_top_k"] == {"k": 2, "n": 1, "ids": ["q1"]}
    assert out["retrieval_ms"] == {"n": 0, "warmup_excluded": 2, "median": None, "p95": None}   # 2 queries, all warm-up


def test_gate_answerable_ids_strip_prefix_and_refuse_other_ids() -> None:
    assert gate_answerable_ids({"answerable": ["ehrsql_valid_a", "ehrsql_valid_b"]}) == {"a", "b"}
    with pytest.raises(ValueError, match="ehrsql_valid_"):
        gate_answerable_ids({"answerable": ["ehrsql_test_a"]})
