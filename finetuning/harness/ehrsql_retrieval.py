"""Phase 4 context model: example store and BM25 word-overlap retrieval.

Spec: docs/PHASE4_CONTEXT_SPEC.md (approved 2026-12-13).

The store holds EHRSQL train question/SQL pairs: answerable train records minus
the 359 SFT length-dropped IDs minus the 500-record held-out slice (8,459, the
same records the adapter trains on). Retrieval ranks store records by BM25 on
the question text only; ties are broken by ID, so results are deterministic.
Standard library only: no model, tokenizer or download.

`q_tag` (EHRSQL's question template) is kept in each store record for
measuring only (`template_recall`); it is never used to rank.

Example (local):
    store = load_store(Path("data/raw/ehrsql/dataset/ehrsql"),
                       Path("results/2026-11-10_stageb3_ehrsql_mimic_iii_sft_prep.json"),
                       Path("results/2026-12-09_stageb3_ehrsql_train_slice.json"))
    index = BM25Index(store)
    examples = index.top_k("what is the intake method of aspirin?", 5)
"""

from __future__ import annotations

from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import re
from typing import Any, Iterable, Sequence

from common.datasets.ehrsql import load_ehrsql_split
from finetuning.train.make_ehrsql_train_slice import sft_ids

STORE_SIZE = 8459
BM25_K1 = 1.2
BM25_B = 0.75
_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Lowercase words and numbers; everything else separates them."""
    return _TOKEN.findall(text.lower())


def store_ids(answerable_ids: Iterable[str], dropped_ids: Iterable[str], slice_ids: Iterable[str]) -> set[str]:
    """Return the store IDs: SFT IDs (answerable minus length-dropped) minus the slice."""
    sft = sft_ids(answerable_ids, dropped_ids)
    held_out = {str(value) for value in slice_ids}
    missing = held_out - sft
    if missing:
        raise ValueError(f"{len(missing)} slice IDs are not SFT IDs.")
    return sft - held_out


def build_store(
    train_examples: Sequence[dict[str, Any]],
    dropped_ids: Iterable[str],
    slice_ids: Iterable[str],
    expected: int | None = STORE_SIZE,
) -> list[dict[str, Any]]:
    """Build the store from train records only, sorted by ID; check its size."""
    wrong_split = sorted({str(example.get("split")) for example in train_examples} - {"train"})
    if wrong_split:
        raise ValueError(f"The store takes train records only; found split(s) {wrong_split}.")
    answerable = [str(example["id"]) for example in train_examples if not example["is_impossible"]]
    keep = store_ids(answerable, dropped_ids, slice_ids)
    store = [
        {"id": str(example["id"]), "question": example["question"], "query": example["query"],
         "q_tag": example.get("q_tag")}
        for example in train_examples
        if str(example["id"]) in keep
    ]
    store.sort(key=lambda record: record["id"])
    if expected is not None and len(store) != expected:
        raise ValueError(f"Store has {len(store)} records, expected {expected}.")
    return store


def load_store(data_root: Path, sft_report: Path, slice_file: Path, expected: int | None = STORE_SIZE) -> list[dict[str, Any]]:
    """Load the official train split and the two result files, then build the store."""
    train = load_ehrsql_split(data_root, "train")
    dropped = json.loads(sft_report.read_text(encoding="utf-8"))["dropped_ids"]
    held_out = json.loads(slice_file.read_text(encoding="utf-8"))["slice_ids"]
    return build_store(train, dropped, held_out, expected)


class BM25Index:
    """BM25 over store questions (k1 1.2, b 0.75; idf = ln(1 + (N - n + 0.5) / (n + 0.5)))."""

    def __init__(self, records: Sequence[dict[str, Any]], k1: float = BM25_K1, b: float = BM25_B) -> None:
        if not records:
            raise ValueError("Cannot index an empty store.")
        self.records = list(records)
        self.k1, self.b = k1, b
        docs = [tokenize(record["question"]) for record in self.records]
        self.lengths = [len(doc) for doc in docs]
        self.avg_length = sum(self.lengths) / len(docs)
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for position, doc in enumerate(docs):
            for word, count in Counter(doc).items():
                self.postings[word].append((position, count))
        n_docs = len(docs)
        self.idf = {word: math.log(1 + (n_docs - len(hits) + 0.5) / (len(hits) + 0.5))
                    for word, hits in self.postings.items()}

    def scores(self, question: str) -> dict[int, float]:
        """Score every store record that shares a word with the question (a repeated word counts again)."""
        out: dict[int, float] = defaultdict(float)
        for word in tokenize(question):
            for position, count in self.postings.get(word, ()):
                norm = self.k1 * (1 - self.b + self.b * self.lengths[position] / self.avg_length)
                out[position] += self.idf[word] * count * (self.k1 + 1) / (count + norm)
        return out

    def top_k(self, question: str, k: int) -> list[dict[str, Any]]:
        """Return the k best store records: highest score first, ties by ID."""
        if k < 1:
            raise ValueError("k must be at least 1.")
        scores = self.scores(question)
        ranked = sorted(range(len(self.records)), key=lambda i: (-scores.get(i, 0.0), self.records[i]["id"]))
        return [self.records[i] for i in ranked[:k]]


def template_recall(index: BM25Index, queries: Sequence[dict[str, Any]], ks: Sequence[int]) -> dict[int, int]:
    """Measuring only: per k, how many queries get a same-template (`q_tag`) record in their top k."""
    hits = {k: 0 for k in ks}
    for query in queries:
        top = index.top_k(query["question"], max(ks))
        for k in ks:
            hits[k] += any(record["q_tag"] == query["q_tag"] for record in top[:k])
    return hits
