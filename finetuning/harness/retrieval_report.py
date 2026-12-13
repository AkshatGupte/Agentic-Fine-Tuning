"""Phase 4 retrieval report: how well BM25 finds useful train examples (no model, no GPU).

Spec: docs/PHASE4_CONTEXT_SPEC.md §3 item 4. For each question set it reports:
- template recall@k: a top-k example has the same EHRSQL template (`q_tag`);
- exact-SQL hits: a top-k example has the identical gold SQL (answer could be looked up);
- retrieval time per question (median and p95, first 5 left out).

Question sets: the 500-record held-out train slice (tuning set) and, for reporting
only, the 741 answerable questions of the frozen `valid` gate set. k is frozen
(5, approved 2026-12-13) before this report is run; nothing here changes it.
`q_tag` and gold SQL are used only to measure; retrieval sees question text only.
`test` is never read.

Example (local):
    python finetuning/harness/retrieval_report.py
"""

from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import sys
import time
from typing import Any, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from common.datasets.ehrsql import load_ehrsql_split
from finetuning.harness.ehrsql_retrieval import BM25_B, BM25_K1, BM25Index, load_store
from finetuning.harness.measurement import latency_stats
from finetuning.harness.run_ehrsql_baseline import git_commit

GATE_PREFIX = "ehrsql_valid_"


def evaluate_queries(index: BM25Index, queries: Sequence[dict[str, Any]], ks: Sequence[int], k: int) -> dict[str, Any]:
    """Template recall@ks, exact-SQL hits in the top k, and retrieval time per question."""
    depth = max(max(ks), k)
    recall = {str(n): 0 for n in ks}
    exact_ids: list[str] = []
    times_ms: list[float] = []
    for query in queries:
        started = time.perf_counter()
        top = index.top_k(query["question"], depth)
        times_ms.append((time.perf_counter() - started) * 1000)
        for n in ks:
            recall[str(n)] += any(record["q_tag"] == query["q_tag"] for record in top[:n])
        if any(record["query"] == query["query"] for record in top[:k]):
            exact_ids.append(str(query["id"]))
    return {
        "n": len(queries),
        "template_recall_at": recall,
        "exact_sql_in_top_k": {"k": k, "n": len(exact_ids), "ids": sorted(exact_ids)},
        "retrieval_ms": latency_stats(times_ms),
    }


def gate_answerable_ids(gate_set: dict[str, Any]) -> set[str]:
    """Return raw `valid` IDs of the gate set's answerable questions."""
    ids = gate_set["answerable"]
    if not all(value.startswith(GATE_PREFIX) for value in ids):
        raise ValueError(f"Gate-set IDs must start with {GATE_PREFIX!r}.")
    return {value[len(GATE_PREFIX):] for value in ids}


def sha256(path: Path) -> str:
    """Return the SHA-256 hex digest of one file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-root", type=Path, default=Path("data/raw/ehrsql/dataset/ehrsql"))
    parser.add_argument("--sft-report", type=Path, default=Path("results/2026-11-10_stageb3_ehrsql_mimic_iii_sft_prep.json"))
    parser.add_argument("--slice", type=Path, default=Path("results/2026-12-09_stageb3_ehrsql_train_slice.json"))
    parser.add_argument("--gate-set", type=Path, default=Path("results/2026-12-08_gate_set_ehrsql_valid.json"))
    parser.add_argument("--k", type=int, default=5, help="The frozen k (approved 2026-12-13).")
    parser.add_argument("--ks", default="1,3,5,10", help="k values for template recall.")
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    return parser


def main() -> None:
    """Measure retrieval on the slice and the gate set; write one result JSON."""
    args = build_parser().parse_args()
    ks = sorted({int(value) for value in args.ks.split(",")})
    today = date.today().isoformat()
    output = args.results_dir / f"{today}_phase4_retrieval_report.json"
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite {output}.")

    store = load_store(args.data_root, args.sft_report, args.slice)
    index = BM25Index(store)
    slice_ids = set(json.loads(args.slice.read_text(encoding="utf-8"))["slice_ids"])
    train = load_ehrsql_split(args.data_root, "train")
    slice_queries = [example for example in train if example["id"] in slice_ids]
    if len(slice_queries) != len(slice_ids):
        raise ValueError(f"Found {len(slice_queries)} of {len(slice_ids)} slice records in train.")

    gate_ids = gate_answerable_ids(json.loads(args.gate_set.read_text(encoding="utf-8")))
    gate_queries = [example for example in load_ehrsql_split(args.data_root, "valid") if example["id"] in gate_ids]
    if len(gate_queries) != len(gate_ids):
        raise ValueError(f"Found {len(gate_queries)} of {len(gate_ids)} gate questions in valid.")
    store_ids = {record["id"] for record in store}
    if store_ids & ({example["id"] for example in gate_queries} | slice_ids):
        raise ValueError("A measured question is inside the store.")

    result = {
        "run_name": "phase4_retrieval_report",
        "date": today,
        "phase": 4,
        "method": "bm25_question_text",
        "bm25": {"k1": BM25_K1, "b": BM25_B},
        "k_frozen": args.k,
        "store": {"size": len(store), "templates": len({record["q_tag"] for record in store})},
        "slice": evaluate_queries(index, slice_queries, ks, args.k),
        "valid_gate_answerable": {
            **evaluate_queries(index, gate_queries, ks, args.k),
            "use": "reporting only; k was frozen before this measurement",
        },
        "inputs": {name: {"path": str(path), "sha256": sha256(path)} for name, path in
                   (("sft_report", args.sft_report), ("slice", args.slice), ("gate_set", args.gate_set))},
        "git_commit": git_commit(),
        "notes": "q_tag and gold SQL are used only to measure; retrieval sees question text only. test is never read.",
    }
    args.results_dir.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name in ("slice", "valid_gate_answerable"):
        part = result[name]
        print(f"{name}: n {part['n']}, template recall@{ks} {list(part['template_recall_at'].values())}, "
              f"exact SQL in top {args.k}: {part['exact_sql_in_top_k']['n']}, "
              f"retrieval median {part['retrieval_ms']['median']} ms (p95 {part['retrieval_ms']['p95']})")
    print(f"-> {output}")


if __name__ == "__main__":
    main()
