"""Let the local model write SQL from questions alone, for the round-trip check (docs/V2_SPEC.md).

The only version 2 step that needs a GPU. The input is a list of EHRSQL ``train`` IDs, so no question
has to be uploaded; questions are read from the split. Prompt, model and settings are those of the
Data Generation agent. For each question, its own record and every example with the same SQL pattern
are hidden. Run the same command again to resume a stopped run.

Example (Kaggle, from the repository root):
    python -m agentic_pipeline.agents.validation.run_round_trip \
        --data-root <ehrsql folder> --questions results/<file>.json --out /kaggle/working/attempts

The output holds MIMIC-III values and stays git-ignored; ``summary.json`` and the terminal show counts only.
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from agentic_pipeline.agents.data_generation import prompts as P
from agentic_pipeline.agents.data_generation.run_generation import Model, model_replies, saved
from agentic_pipeline.agents.data_generation.sql_filter import extract_sql
from agentic_pipeline.agents.validation import adapters
from agentic_pipeline.agents.validation.leakage import sql_keys
from agentic_pipeline.agents.validation.run_leakage import SFT_REPORT, SLICE_FILE, git_commit, sha256
from common.datasets.ehrsql import database_path
from common.sql.schema import get_schema
from finetuning.harness.ehrsql_retrieval import load_store
from finetuning.harness.measurement import gpu_info, library_versions, peak_gpu_memory_mb

STEP = "validation_v2"
PREFIX = "ehrsql_train_"  # added to the source IDs by adapters.py


def build_items(
    question_ids: Sequence[str], train: Sequence[Mapping[str, Any]], store: Sequence[Mapping[str, Any]],
    schema: str, settings: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Return one prompt per question ID, in the given order."""
    by_id = {record["id"]: record for record in train}
    missing = [value for value in question_ids if value not in by_id]
    if missing or len(set(question_ids)) != len(question_ids):
        raise ValueError(f"Question IDs must be different train IDs; {len(missing)} are unknown.")
    styles = P.StylePool(store)
    return [
        P.build_round_trip_prompt(
            by_id[value]["question"], index, schema, styles, settings,
            exclude_id=value.removeprefix(PREFIX), hidden_pattern=sql_keys(by_id[value]["sql"])[1])
        for index, value in enumerate(question_ids)
    ]


def run(out: Path, question_ids: Sequence[str], items: Sequence[Mapping[str, Any]], settings: Mapping[str, Any],
        inputs: Mapping[str, str], load_model: Callable[[], Model]) -> dict[str, Any]:
    """Run or resume the model calls in ``out`` and return the summary."""
    out.mkdir(parents=True, exist_ok=True)
    plan = {"question_ids": list(question_ids), "inputs": dict(inputs), "seed": settings["seed"],
            "model": settings["model"], "round_trip": settings["stages"]["round_trip"],
            "examples": settings["prompts"]["round_trip_examples"]}
    if saved(out / "plan.json", lambda: plan) != json.loads(json.dumps(plan)):
        raise ValueError(f"{out} belongs to a run with other questions or settings; use a new folder.")
    model = load_model()
    replies = model_replies(out / "replies.jsonl", items, model, settings["stages"]["round_trip"], settings["seed"], STEP)
    lines = (out / "replies.jsonl").read_text(encoding="utf-8").splitlines()
    summary = {
        "component": "validation_v2_round_trip", "git_commit": git_commit(), "model": settings["model"]["name"],
        "model_revision": model.revision, "questions": len(question_ids), "inputs": dict(inputs),
        "attempts": sum(map(len, replies.values())),
        "attempts_without_sql": sum(extract_sql(reply) is None for group in replies.values() for reply in group),
        "model_seconds": round(sum(json.loads(line)["seconds"] for line in lines), 1),
        "gpu": gpu_info(), "peak_gpu_memory_mb_this_session": peak_gpu_memory_mb(), "versions": library_versions(),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def load_attempts(out: Path) -> dict[str, list[str]]:
    """Return ``{question ID: replies}`` of a run; questions without replies are left out."""
    ids = json.loads((out / "plan.json").read_text(encoding="utf-8"))["question_ids"]
    with (out / "replies.jsonl").open(encoding="utf-8") as file:
        return {ids[line["index"]]: line["replies"] for line in map(json.loads, file)}


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data-root", type=Path, required=True, help="EHRSQL folder with the database and train.json")
    parser.add_argument("--questions", type=Path, required=True, help="JSON file with question_ids")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int, help="Only the first N questions (trial run; use another --out)")
    args = parser.parse_args(argv)
    settings = {key: value for key, value in P.load_settings().items() if key != "other_models"}
    ids = json.loads(args.questions.read_text(encoding="utf-8"))["question_ids"][: args.limit]
    db_path = database_path(args.data_root)
    store = load_store(args.data_root, SFT_REPORT, SLICE_FILE)
    train = [record for record in adapters.load_ehrsql(args.data_root, "train") if not record["is_impossible"]]
    items = build_items(ids, train, store, get_schema(db_path), settings)
    inputs = {"database": sha256(db_path), "questions": sha256(args.questions)}

    from agentic_pipeline.agents.data_generation.llm import LocalModel

    print(json.dumps(run(args.out, ids, items, settings, inputs, lambda: LocalModel(settings["model"])), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
