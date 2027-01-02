"""Evaluate one model of the small-organization test on the answerable ``valid`` questions.

Spec: docs/SMALL_ORG_SPEC.md, section 4. Resumable: answered questions are skipped. float16 and batches
are used for speed, so scores are compared only with the other models of this test.

    python -m finetuning.harness.run_small_org --name draw1_A --adapter <dir> --data-root <EHRSQL> --out <dir>
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
import time
from typing import Any, Callable, Mapping, Sequence

from common.datasets.ehrsql import database_path, load_ehrsql_split
from common.sql.schema import get_schema
from finetuning.harness.ehrsql_output import clean_ehrsql_output
from finetuning.harness.ehrsql_prompts import build_ehrsql_prompt_b
from finetuning.harness.ehrsql_scorer import score_ehrsql_example

LOGGER = logging.getLogger("small_org")
MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
MAX_NEW_TOKENS = 256
TIMEOUT_S = 10.0
BATCH_SIZE = 4


def evaluate(target: Path, examples: Sequence[Mapping[str, Any]], schema: str, db_path: Path,
             generate: Callable[[list[str]], list[str]], batch_size: int = BATCH_SIZE) -> dict[str, Any]:
    """Answer and score every question without a line in ``target``; append one line per question."""
    if target.exists():  # drop a half-written last line after a cut-off run
        text = target.read_text(encoding="utf-8")
        target.write_text(text[: text.rfind("\n") + 1], encoding="utf-8")
    done = {json.loads(line)["id"] for line in target.read_text(encoding="utf-8").splitlines()} if target.exists() else set()
    todo = [example for example in examples if str(example["id"]) not in done]
    LOGGER.info("%s: %d questions, %d already done", target.stem, len(examples), len(done))
    started = time.perf_counter()
    with target.open("a", encoding="utf-8") as file:
        for start in range(0, len(todo), batch_size):
            batch = todo[start : start + batch_size]
            replies = generate([build_ehrsql_prompt_b(schema, example["question"]) for example in batch])
            for example, reply in zip(batch, replies, strict=True):
                sql = clean_ehrsql_output(reply)
                outcome = score_ehrsql_example(db_path, example, sql, TIMEOUT_S)
                if outcome["gold_failed"]:
                    raise ValueError(f"The reference SQL of {example['id']} failed; it ran in every earlier check.")
                file.write(json.dumps({"id": str(example["id"]), "correct": outcome["correct"], "valid": outcome["valid"],
                                       "error_type": outcome["error_type"], "predicted_sql": sql}, ensure_ascii=False) + "\n")
            file.flush()
            if start // batch_size % 25 == 0:
                LOGGER.info("%s: %d of %d, %.0f s", target.stem, start + len(batch), len(todo), time.perf_counter() - started)
    return {"answered": len(todo), "seconds": round(time.perf_counter() - started, 1)}


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--name", required=True, help="Model name from plan.json, for example draw1_A")
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    parser.add_argument("--limit", type=int, help="Only the first questions (trial run)")
    args = parser.parse_args(argv)

    import torch

    from agentic_pipeline.agents.data_generation.llm import cached_revision, set_compute_dtype
    from finetuning.harness import measurement
    from finetuning.harness.generate import generate_sql, load_model_and_tokenizer
    from finetuning.harness.run_ehrsql_baseline import attach_adapter, load_adapter_info

    info = load_adapter_info(args.adapter, MODEL, "B")
    if Path(info["data_file"]).stem != args.name:
        raise ValueError(f"The adapter was trained on {Path(info['data_file']).stem}, not {args.name}.")
    examples = [example for example in load_ehrsql_split(args.data_root, "valid") if not example["is_impossible"]][: args.limit]
    db_path = database_path(args.data_root)
    model, tokenizer = load_model_and_tokenizer(MODEL, load_in_4bit=True)
    model = attach_adapter(model, args.adapter)
    set_compute_dtype(model, torch.float16)
    args.out.mkdir(parents=True, exist_ok=True)
    run = evaluate(args.out / f"{args.name}.jsonl", examples, get_schema(db_path), db_path,
                   lambda prompts: generate_sql(prompts, model, tokenizer, len(prompts), MAX_NEW_TOKENS), args.batch_size)
    info_file = args.out / f"{args.name}.json"
    runs = json.loads(info_file.read_text(encoding="utf-8"))["runs"] if info_file.exists() else []
    info_file.write_text(json.dumps({
        "name": args.name, "model": MODEL, "revision": cached_revision(MODEL), "batch_size": args.batch_size,
        "compute_dtype": "float16", "training": info, "gpu": measurement.gpu_info(),
        "versions": measurement.library_versions(), "peak_gpu_memory_mb": measurement.peak_gpu_memory_mb(),
        "runs": [*runs, run]}, indent=1) + "\n", encoding="utf-8")
    print(args.name, run)


if __name__ == "__main__":
    main()
