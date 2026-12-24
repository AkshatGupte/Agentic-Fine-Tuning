"""Run one Stage B EHRSQL prompt-only baseline and save reproducible artifacts.

Example Kaggle command:
    python finetuning/harness/run_ehrsql_baseline.py --config finetuning/configs/ehrsql.yaml --prompt A \
      --data-root /kaggle/input/ehrsql-mimic-iii-stage-b --load-in-4bit

Stage B3 adapter evaluation (same prompt, generation, scoring and output format):
    python finetuning/harness/run_ehrsql_baseline.py --config finetuning/configs/ehrsql.yaml --prompt B \
      --data-root /kaggle/input/ehrsql-mimic-iii-stage-b --load-in-4bit --adapter <adapter dir>

Phase 4 context model (Prompt C: Prompt B + k retrieved train examples; docs/PHASE4_CONTEXT_SPEC.md):
    python finetuning/harness/run_ehrsql_baseline.py --config finetuning/configs/ehrsql.yaml --prompt C \
      --data-root /kaggle/input/ehrsql-mimic-iii-stage-b --load-in-4bit

Phase 5 two-step run (Prompt B with the adapter off decides; if it answers, the adapter writes the SQL;
docs/PHASE5_ROUTER_SPEC.md):
    python finetuning/harness/run_ehrsql_baseline.py --config finetuning/configs/ehrsql.yaml --prompt B \
      --data-root /kaggle/input/ehrsql-mimic-iii-stage-b --load-in-4bit --adapter <adapter dir> --router B

Phase 3b step 1 (docs/PHASE3B_CONFIDENCE_SPEC.md): add --save-confidence to any run above to save each answer's
token confidence; --split train_slice runs the 500 held-out train questions (the threshold is set on them):
    python finetuning/harness/run_ehrsql_baseline.py --config finetuning/configs/ehrsql.yaml --prompt B \
      --data-root /kaggle/input/ehrsql-mimic-iii-stage-b --load-in-4bit --adapter <adapter dir> \
      --split train_slice --save-confidence
"""

from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
import logging
import os
from pathlib import Path
import random
import subprocess
import sys
import time
from typing import Any, Callable

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from common.datasets.ehrsql import database_path, load_ehrsql_split
from finetuning.harness.ehrsql_output import clean_ehrsql_output
from finetuning.harness.ehrsql_prompts import build_ehrsql_prompt_a, build_ehrsql_prompt_b, build_ehrsql_prompt_c
from finetuning.harness.ehrsql_retrieval import BM25_B, BM25_K1, STORE_SIZE, BM25Index, load_store
from finetuning.harness.ehrsql_scorer import is_abstention, score_ehrsql_dataset
from finetuning.harness import measurement
from finetuning.harness.generate import (
    CONFIDENCE_KEYS, generate_sql, generate_sql_with_confidence, load_model_and_tokenizer,
)
from common.sql.schema import get_schema


LOGGER = logging.getLogger(__name__)
CONTEXT_STORE_SIZE = STORE_SIZE   # tests shrink this for tiny fake stores
DEFAULT_STORE_K = 5               # approved 2026-12-13
TRAIN_SLICE = "train_slice"       # Phase 3b: 500 held-out train questions (results/2026-12-09_stageb3_ehrsql_train_slice.json)


def set_seed(seed: int) -> None:
    """Set available Python, NumPy, and PyTorch random seeds."""
    random.seed(seed)
    try:
        import numpy as np

        np.random.seed(seed)
    except ModuleNotFoundError:
        pass
    try:
        import torch

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    except ModuleNotFoundError:
        pass


def load_config(path: Path) -> dict[str, Any]:
    """Load the Stage B YAML configuration."""
    import yaml

    with path.open(encoding="utf-8") as file:
        return yaml.safe_load(file)


def scorer_version_from_config(config: dict[str, Any]) -> int:
    """Return the configured EHRSQL scorer version (a config without the key is v1)."""
    return int(config["evaluation"].get("scorer_version", 1))


def gold_failure_ids_for_split(config: dict[str, Any], split: str, scorer_version: int | None = None) -> set[str]:
    """Return the fixed gold-query exclusions for one official split and scorer version."""
    configured = scorer_version_from_config(config)
    version = configured if scorer_version is None else scorer_version
    key = "gold_failure_ids_by_split" if version == configured else f"gold_failure_ids_by_split_v{version}"
    try:
        return set(config["evaluation"][key][split])
    except KeyError as error:
        raise ValueError(f"No fixed gold-failure IDs configured for split {split!r}, scorer v{version}") from error


def git_commit() -> str | None:
    """Return the short Git revision if available."""
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=PROJECT_ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def load_adapter_info(adapter_dir: Path, model_name: str, prompt: str) -> dict[str, Any]:
    """Read ``adapter_info.json`` and refuse an adapter trained for another model or prompt."""
    info_path = adapter_dir / "adapter_info.json"
    if not info_path.is_file():
        raise FileNotFoundError(f"adapter_info.json not found in {adapter_dir}")
    info = json.loads(info_path.read_text(encoding="utf-8"))
    if info.get("model") != model_name:
        raise ValueError(f"Adapter was trained for model {info.get('model')!r}, run uses {model_name!r}.")
    if info.get("prompt") != prompt:
        raise ValueError(f"Adapter was trained with Prompt {info.get('prompt')!r}, run uses Prompt {prompt!r}.")
    return info


def attach_adapter(model: Any, adapter_dir: Path) -> Any:
    """Attach a LoRA adapter to the loaded base model, as Stage A's eval_adapter.py does."""
    from peft import PeftModel

    model = PeftModel.from_pretrained(model, str(adapter_dir))
    model.eval()
    return model


def run_identity(
    prompt: str, model_name: str, split: str, smoke: bool, adapter_dir: Path | None, adapter_info: dict[str, Any] | None,
    store_k: int | None = None, router: str | None = None,
) -> tuple[str, str, dict[str, Any] | None]:
    """Return run name, Stage B step, and the result's ``adapter`` field.

    Without an adapter these are exactly the Stage B2 baseline values. Prompt C is Phase 4; a router is Phase 5.
    """
    short_model = model_name.rsplit("/", maxsplit=1)[-1].lower().replace("-instruct", "")
    if router is not None and (adapter_dir is None or prompt != "B" or router != "B"):
        raise ValueError("The Phase 5 router needs --router B, --prompt B and --adapter.")
    if prompt == "C":
        if adapter_dir is not None:
            raise ValueError("Prompt C with an adapter is Phase 5 (hybrid) and not built yet.")
        run_name = f"phase4_ehrsql_mimic_iii_promptC_k{store_k}_{short_model}_{split}"
        step, adapter_field = "P4", None
    elif adapter_dir is None:
        run_name = f"stageb2_ehrsql_mimic_iii_prompt{prompt}_{short_model}_{split}"
        step, adapter_field = "B2", None
    else:
        info = adapter_info or {}
        if router is None:
            run_name = f"stageb3_ehrsql_mimic_iii_prompt{prompt}_{short_model}_adapter_{split}"
            step = "B3"
        else:
            run_name = f"phase5_ehrsql_mimic_iii_router{router}_adapter_{short_model}_{split}"
            step = "P5"
        adapter_field = {
            "path": str(adapter_dir),
            "n_training_examples": info.get("n_training_examples"),
            "data_file": info.get("data_file"),
            "git_commit": info.get("git_commit"),
        }
    if smoke:
        run_name += "_smoke"
    return run_name, step, adapter_field


def _select_smoke_examples(examples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Choose five answerable records plus one impossible record when available."""
    selected = [example for example in examples if not example["is_impossible"]][:5]
    impossible = next((example for example in examples if example["is_impossible"]), None)
    if impossible is not None:
        selected.append(impossible)
    return selected


def sha256_file(path: Path) -> str:
    """Return the SHA-256 hex digest of one file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_train_slice(data_root: Path, slice_file: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Phase 3b: the held-out slice's ``train`` records in ``slice_ids`` order, and the result's ``slice`` field.

    The slice is kept out of adapter training and the retrieval store. Refuses a slice whose IDs are missing,
    repeated, or not answerable.
    """
    slice_info = json.loads(slice_file.read_text(encoding="utf-8"))
    slice_ids = [str(item) for item in slice_info["slice_ids"]]
    if len(set(slice_ids)) != len(slice_ids):
        raise ValueError("The slice file repeats question IDs.")
    by_id = {str(example["id"]): example for example in load_ehrsql_split(data_root, "train")}
    missing = [item for item in slice_ids if item not in by_id]
    if missing:
        raise ValueError(f"{len(missing)} slice IDs are not in train.json.")
    examples = [by_id[item] for item in slice_ids]
    if any(example["is_impossible"] for example in examples):
        raise ValueError("The slice must hold answerable questions only.")
    field = {"path": str(slice_file), "sha256": sha256_file(slice_file), "source_split": "train", "n": len(examples)}
    return examples, field


def writer_confidences(
    confidence_calls: list[list[dict[str, Any]]], writer_ms: list[float | None]
) -> list[dict[str, Any] | None]:
    """Phase 3b, two-step run: put the writer call's confidences on the questions the writer answered.

    ``confidence_calls`` holds one list per generation call in call order: the router first, then the writer
    (absent when the router abstained on every question). Router-only questions get ``None``.
    """
    positions = [position for position, latency in enumerate(writer_ms) if latency is not None]
    writer = confidence_calls[1] if len(confidence_calls) > 1 else []
    if len(confidence_calls) > 2 or len(writer) != len(positions):
        raise ValueError("Writer confidences do not match the questions the writer answered.")
    result: list[dict[str, Any] | None] = [None] * len(writer_ms)
    for position, confidence in zip(positions, writer, strict=True):
        result[position] = confidence
    return result


def build_context(
    examples: list[dict[str, Any]], data_root: Path, sft_report: Path, slice_file: Path, store_k: int
) -> tuple[list[list[dict[str, Any]]], dict[str, Any]]:
    """Phase 4: retrieve ``store_k`` train examples per question; return them and the result's ``context`` field."""
    store = load_store(data_root, sft_report, slice_file, expected=CONTEXT_STORE_SIZE)
    overlap = {str(example["id"]) for example in examples} & {record["id"] for record in store}
    if overlap:
        raise ValueError(f"{len(overlap)} evaluated question IDs are in the retrieval store.")
    index = BM25Index(store)
    retrieved = [index.top_k(example["question"], store_k) for example in examples]
    context = {
        "method": "bm25_question_text",
        "k": store_k,
        "bm25": {"k1": BM25_K1, "b": BM25_B},
        "store_size": len(store),
        "example_order": "best match first",
        "sft_report": {"path": str(sft_report), "sha256": sha256_file(sft_report)},
        "slice": {"path": str(slice_file), "sha256": sha256_file(slice_file)},
    }
    return retrieved, context


def prompt_token_stats(prompts: list[str], tokenizer: Any) -> dict[str, Any]:
    """Prompt length in tokens as the model receives it (chat template applied)."""
    from finetuning.harness.generate import _chat_prompts

    lengths = sorted(len(tokenizer(text)["input_ids"]) for text in _chat_prompts(prompts, tokenizer))
    return {"min": lengths[0], "median": lengths[len(lengths) // 2], "max": lengths[-1], "n": len(lengths)}


def two_step_generate(
    prompts: list[str], model: Any, run_batches: Callable[[list[str]], tuple[list[str], list[float]]]
) -> tuple[list[str], list[str], list[float], list[float | None]]:
    """Phase 5: Prompt B with the adapter switched off decides; if it answers, the adapter writes the SQL.

    ``run_batches`` generates for a list of prompts and returns raw outputs and per-query milliseconds.
    Returns final cleaned predictions, the router's cleaned outputs, router latencies, and writer latencies
    (``None`` where the router abstained and the writer did not run).
    """
    with model.disable_adapter():
        router_raw, router_ms = run_batches(prompts)
    router_sql = [clean_ehrsql_output(text) for text in router_raw]
    to_writer = [position for position, sql in enumerate(router_sql) if not is_abstention(sql)]
    writer_raw, writer_ms = run_batches([prompts[position] for position in to_writer]) if to_writer else ([], [])
    predictions = list(router_sql)
    writer_latencies: list[float | None] = [None] * len(prompts)
    for position, text, latency in zip(to_writer, writer_raw, writer_ms, strict=True):
        predictions[position] = clean_ehrsql_output(text)
        writer_latencies[position] = latency
    return predictions, router_sql, router_ms, writer_latencies


def build_parser() -> argparse.ArgumentParser:
    """Build the Stage B EHRSQL baseline command-line parser."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("finetuning/configs/ehrsql.yaml"))
    parser.add_argument("--prompt", choices=("A", "B", "C"), required=True,
                        help="A, B (frozen Stage B), or C (Phase 4: Prompt B + retrieved train examples).")
    parser.add_argument("--model", default=None, help="Override model_name in the YAML config.")
    parser.add_argument("--data-root", type=Path, default=None)
    parser.add_argument("--split", choices=("valid", "test", TRAIN_SLICE), default="valid",
                        help=f"{TRAIN_SLICE}: Phase 3b, the 500 held-out train questions in --slice.")
    parser.add_argument("--results-dir", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--load-in-4bit", action="store_true")
    parser.add_argument("--smoke", action="store_true", help="Generate six tiny CPU-test examples.")
    parser.add_argument(
        "--adapter",
        type=Path,
        default=None,
        help="LoRA adapter directory with adapter_info.json; attached to the base model (Stage B3).",
    )
    parser.add_argument("--store-k", type=int, default=None, help=f"Prompt C only: examples per question (default {DEFAULT_STORE_K}).")
    parser.add_argument("--sft-report", type=Path,
                        default=Path("results/2026-11-10_stageb3_ehrsql_mimic_iii_sft_prep.json"),
                        help="Prompt C only: SFT prep result (length-dropped IDs).")
    parser.add_argument("--slice", type=Path, default=Path("results/2026-12-09_stageb3_ehrsql_train_slice.json"),
                        help=f"Held-out slice: kept out of the Prompt C store; the questions of --split {TRAIN_SLICE}.")
    parser.add_argument("--router", choices=("B",), default=None,
                        help="Phase 5: Prompt B with the adapter off decides answer/ABSTAIN; the adapter writes the SQL. "
                             "Needs --prompt B and --adapter.")
    parser.add_argument("--save-confidence", action="store_true",
                        help="Phase 3b: save each answer's token confidence (with --router B: the writer step's).")
    return parser


def main() -> None:
    """Generate, score, and save one EHRSQL baseline run."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    run_started = time.perf_counter()
    args = build_parser().parse_args()
    if args.prompt != "C" and args.store_k is not None:
        raise ValueError("--store-k applies to Prompt C only.")
    store_k = (args.store_k or DEFAULT_STORE_K) if args.prompt == "C" else None
    if store_k is not None and store_k < 1:
        raise ValueError("--store-k must be at least 1.")
    if args.prompt == "C" and args.adapter:
        raise ValueError("Prompt C with an adapter is Phase 5 (hybrid) and not built yet.")
    if args.router and (args.prompt != "B" or args.adapter is None):
        raise ValueError("--router B needs --prompt B and --adapter.")
    config = load_config(args.config)
    model_name = args.model or config["model_name"]
    if not model_name:
        raise ValueError("Set model_name in the config or pass --model.")
    data_root = args.data_root or Path(os.environ.get("DATA_ROOT", config["paths"]["data_root"]))
    results_dir = args.results_dir or Path(config["paths"]["results_dir"])
    timeout_s = float(config["sql"]["timeout_seconds"])
    generation = config["generation"]
    scorer_version = scorer_version_from_config(config)
    gold_failure_ids = gold_failure_ids_for_split(config, args.split)
    adapter_info = load_adapter_info(args.adapter, model_name, args.prompt) if args.adapter else None
    set_seed(int(config["seed"]))

    slice_field: dict[str, Any] | None = None
    if args.split == TRAIN_SLICE:
        examples, slice_field = load_train_slice(data_root, args.slice)
    else:
        examples = load_ehrsql_split(data_root, args.split)
    if args.smoke:
        examples = _select_smoke_examples(examples)
    elif args.limit is not None:
        examples = examples[: args.limit]
    if not examples:
        raise ValueError("No EHRSQL examples selected for baseline scoring.")

    prompt_builders: dict[str, Callable[[str, str], str]] = {
        "A": build_ehrsql_prompt_a,
        "B": build_ehrsql_prompt_b,
    }
    schema = get_schema(database_path(data_root))
    retrieved: list[list[dict[str, Any]]] | None = None
    context_field: dict[str, Any] | None = None
    if args.prompt == "C":
        retrieved, context_field = build_context(examples, data_root, args.sft_report, args.slice, store_k)
        prompts = [build_ehrsql_prompt_c(schema, example["question"], shots)
                   for example, shots in zip(examples, retrieved, strict=True)]
    else:
        prompts = [prompt_builders[args.prompt](schema, example["question"]) for example in examples]
    measurement.reset_peak_gpu_memory()
    model, tokenizer = load_model_and_tokenizer(model_name, args.load_in_4bit)
    if context_field is not None:
        context_field["prompt_tokens"] = prompt_token_stats(prompts, tokenizer)
    if args.adapter:
        model = attach_adapter(model, args.adapter)

    confidence_calls: list[list[dict[str, Any]]] = []

    def run_batches(batch_prompts: list[str]) -> tuple[list[str], list[float]]:
        if args.save_confidence:
            pairs, milliseconds = measurement.timed_batches(
                batch_prompts,
                args.batch_size,
                lambda batch: list(zip(*generate_sql_with_confidence(
                    batch,
                    model,
                    tokenizer,
                    batch_size=args.batch_size,
                    max_new_tokens=int(generation["max_new_tokens"]),
                ), strict=True)),
            )
            confidence_calls.append([confidence for _, confidence in pairs])
            return [text for text, _ in pairs], milliseconds
        return measurement.timed_batches(
            batch_prompts,
            args.batch_size,
            lambda batch: generate_sql(
                batch,
                model,
                tokenizer,
                batch_size=args.batch_size,
                max_new_tokens=int(generation["max_new_tokens"]),
            ),
        )

    router_sql: list[str] | None = None
    router_ms: list[float] = []
    writer_ms: list[float | None] = []
    if args.router:
        predictions, router_sql, router_ms, writer_ms = two_step_generate(prompts, model, run_batches)
        latencies_ms = [r + (w or 0.0) for r, w in zip(router_ms, writer_ms, strict=True)]
    else:
        raw_predictions, latencies_ms = run_batches(prompts)
        predictions = [clean_ehrsql_output(text) for text in raw_predictions]
    peak_memory = measurement.peak_gpu_memory_mb()
    confidences: list[dict[str, Any] | None] | None = None
    confidence_field: dict[str, Any] | None = None
    if args.save_confidence:
        confidences = writer_confidences(confidence_calls, writer_ms) if args.router else confidence_calls[0]
        confidence_field = {
            "statistics": list(CONFIDENCE_KEYS),
            "threshold_statistic": "max_token_entropy",
            "step": "writer (adapter on); null where the router abstained" if args.router else "the run's model",
            "tokens": "generated tokens up to and including the first end token, before output cleaning",
            "scores": "generate()'s output_scores, log-softmax over the full vocabulary; entropy in nats",
            "n_with_confidence": sum(confidence is not None for confidence in confidences),
            "spec": "docs/PHASE3B_CONFIDENCE_SPEC.md",
        }
    summary = score_ehrsql_dataset(
        examples,
        predictions,
        database_path(data_root),
        timeout_s,
        known_gold_failure_ids=gold_failure_ids,
        scorer_version=scorer_version,
    )

    run_name, step, adapter_field = run_identity(
        args.prompt, model_name, args.split, args.smoke, args.adapter, adapter_info, store_k, args.router
    )
    router_field: dict[str, Any] | None = None
    if args.router:
        router_field = {
            "prompt": args.router,
            "adapter_in_router_step": "disabled",
            "writer": "adapter",
            "n_routed_to_writer": sum(w is not None for w in writer_ms),
        }
    today = date.today().isoformat()
    result = {
        "run_name": run_name,
        "date": today,
        "stage": "B",
        "step": step,
        "dataset": "EHRSQL v1.5.0 MIMIC-III",
        "model": model_name,
        "adapter": adapter_field,
        "prompt": args.prompt,
        "split": args.split,
        "gold_failure_ids": sorted(gold_failure_ids),
        **{key: value for key, value in summary.items() if key != "outcomes"},
        "settings": {
            "seed": config["seed"],
            "max_new_tokens": generation["max_new_tokens"],
            "greedy": generation["greedy"],
            "batch_size": args.batch_size,
            "load_in_4bit": args.load_in_4bit,
            "timeout_s": timeout_s,
            "fixed_gold_failure_count": len(gold_failure_ids),
            "scorer_version": scorer_version,
        },
        "measurement": {
            "gpu": measurement.gpu_info(),
            "versions": measurement.library_versions(),
            "latency_ms": measurement.latency_stats(latencies_ms),
            "latency_scope": (
                "router + writer (tokenize + generate + decode) per query; SQL execution excluded"
                if args.router else "tokenize + generate + decode per query; SQL execution excluded"
            ),
            **({
                "latency_router_ms": measurement.latency_stats(router_ms),
                "latency_writer_ms": measurement.latency_stats([w for w in writer_ms if w is not None]),
            } if args.router else {}),
            "peak_gpu_memory_mb": peak_memory,
            "wall_time_s": round(time.perf_counter() - run_started, 1),
        },
        **({"context": context_field} if context_field is not None else {}),
        **({"router": router_field} if router_field is not None else {}),
        **({"slice": slice_field} if slice_field is not None else {}),
        **({"confidence": confidence_field} if confidence_field is not None else {}),
        "git_commit": git_commit(),
        "notes": (
            "Smoke run; fixed gold failures excluded."
            if args.smoke
            else "Fixed EHRSQL gold-query preflight failures excluded from EX."
        ),
    }
    results_dir.mkdir(parents=True, exist_ok=True)
    result_path = results_dir / f"{today}_{run_name}.json"
    with result_path.open("w", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
        file.write("\n")

    predictions_path = results_dir / "predictions" / f"{run_name}.jsonl"
    predictions_path.parent.mkdir(parents=True, exist_ok=True)
    with predictions_path.open("w", encoding="utf-8") as file:
        for position, (example, prediction, outcome, latency) in enumerate(zip(
            examples, predictions, summary["outcomes"], latencies_ms, strict=True
        )):
            line = {
                "id": example["id"],
                "question": example["question"],
                "gold_sql": example.get("query"),
                "predicted_sql": prediction,
                "is_impossible": example["is_impossible"],
                "correct": outcome["correct"],
                "valid": outcome["valid"],
                "error_type": outcome["error_type"],
                "gold_failed": outcome["gold_failed"],
                "unsafe_answer": outcome["unsafe_answer"],
                "unnecessary_abstention": outcome["unnecessary_abstention"],
                "latency_ms": round(latency, 1),
            }
            if retrieved is not None:
                line["retrieved_ids"] = [record["id"] for record in retrieved[position]]
            if router_sql is not None:
                writer_latency = writer_ms[position]
                line["route"] = "abstain" if writer_latency is None else "writer"
                line["router_sql"] = router_sql[position]
                line["latency_router_ms"] = round(router_ms[position], 1)
                line["latency_writer_ms"] = None if writer_latency is None else round(writer_latency, 1)
            if confidences is not None:
                line["confidence"] = confidences[position]
            file.write(json.dumps(line, ensure_ascii=False) + "\n")

    print(
        f"{run_name}: answerable EX {summary['answerable_ex']:.1%} "
        f"({summary['n_correct']}/{summary['n_scored']}), valid SQL "
        f"{summary['valid_sql_rate']:.1%}, abstention accuracy "
        f"{summary['impossible_abstention_accuracy']:.1%} "
        f"({summary['n_correct_abstentions']}/{summary['n_impossible']}), "
        f"unsafe answers {summary['n_unsafe_answers']}, unnecessary abstentions "
        f"{summary['n_unnecessary_abstentions']}"
        + (f", routed to writer {router_field['n_routed_to_writer']}" if router_field else "")
    )
    LOGGER.info("Saved result to %s", result_path)


if __name__ == "__main__":
    main()
