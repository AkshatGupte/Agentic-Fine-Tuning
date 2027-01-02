"""Run E1 steps 1-5: write SQL, filter it, write questions, round-trip check (docs/SPEC.md §3).

Everything is saved in ``<output-dir>/<run-name>/``. Run the same command again to resume a
stopped run: finished model calls are read from disk, and each remaining call has its own seed.
The output holds MIMIC-III values and stays git-ignored; ``summary.json`` and the terminal show
counts only.

Example (Kaggle, from the repository root):
    python -m agentic_pipeline.agents.data_generation.run_generation \
        --data-root <ehrsql folder> --run-name pilot --smoke
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import time
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Collection, Mapping, Protocol, Sequence

from agentic_pipeline.agents.data_generation import prompts as P
from agentic_pipeline.agents.data_generation.questions import Embed, parse_reply, pick_question
from agentic_pipeline.agents.data_generation.round_trip import count_matches, draw_check_records, measure_check
from agentic_pipeline.agents.data_generation.sql_filter import filter_sqls, reason_counts, repair_problem
from agentic_pipeline.agents.validation.leakage import sql_keys
from agentic_pipeline.agents.validation.run_leakage import REPO_ROOT, SFT_REPORT, SLICE_FILE, git_commit, sha256
from common.datasets.ehrsql import _split_path, database_path
from finetuning.harness.ehrsql_retrieval import load_store
from finetuning.harness.measurement import gpu_info, library_versions, peak_gpu_memory_mb, reset_peak_gpu_memory

LOGGER = logging.getLogger(__name__)
SMOKE_COUNT = 5
Item = dict[str, Any]


class Model(Protocol):
    """What the run needs from a model; tests pass a fake."""

    revision: str | None

    def generate(self, prompts: Sequence[str], samples: int, max_new_tokens: int, seed: int) -> list[list[str]]: ...


def _write(path: Path, text: str) -> None:
    """Write a whole file at once, so a stopped run never leaves half of it."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def _lines(items: Sequence[Mapping[str, Any]]) -> str:
    return "".join(json.dumps(item) + "\n" for item in items)


def _read_lines(path: Path) -> list[Item]:
    """Read JSON lines; stop at a line that was cut off when the run was stopped."""
    items: list[Item] = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError:
                break
    return items


def saved(path: Path, compute: Callable[[], Any]) -> Any:
    """Return a step's saved result, or compute and save it."""
    if not path.is_file():
        _write(path, json.dumps(compute()))
    return json.loads(path.read_text(encoding="utf-8"))


def model_replies(
    path: Path, items: Sequence[Mapping[str, Any]], model: Model, options: Mapping[str, int], seed: int, step: str
) -> dict[int, list[str]]:
    """Return ``{index: replies}``, calling the model only for batches that are not saved yet."""
    size = options["batch"]
    batches = [items[start : start + size] for start in range(0, len(items), size)]
    lines = {line["index"]: line for line in _read_lines(path)}
    done = 0
    while done < len(batches) and all(item["index"] in lines for item in batches[done]):
        done += 1
    finished = [lines[item["index"]] for batch in batches[:done] for item in batch]
    _write(path, _lines(finished))
    LOGGER.info("%s: %d prompts, %d already done", step, len(items), len(finished))
    with path.open("a", encoding="utf-8") as file:
        for number, batch in enumerate(batches[done:], start=done):
            began = time.perf_counter()
            batch_seed = P.rng_for(seed, f"{step}_batch", number).getrandbits(32)
            replies = model.generate(
                [item["prompt"] for item in batch], options["samples"], options["max_new_tokens"], batch_seed)
            if len(replies) != len(batch) or any(len(reply) != options["samples"] for reply in replies):
                raise ValueError(f"{step}: the model returned the wrong number of replies.")
            seconds = (time.perf_counter() - began) / len(batch)
            new = [{"index": item["index"], "replies": reply, "seconds": seconds} for item, reply in zip(batch, replies)]
            file.write(_lines(new))
            file.flush()
            finished += new
            if (number + 1) % 10 == 0 or number + 1 == len(batches):
                LOGGER.info("%s: %d/%d prompts", step, len(finished), len(items))
    return {line["index"]: line["replies"] for line in finished}


def _seconds(path: Path) -> float:
    return round(sum(line["seconds"] for line in _read_lines(path)), 1)


def _repaired_counts(items: Sequence[Item]) -> dict[str, int]:
    """Count repaired items per first reason."""
    return dict(Counter(item["repaired_from"] for item in items if "repaired_from" in item))


def _repair_sql(
    run_dir: Path, items: Sequence[Item], first: Mapping[str, list[Item]], model: Model, settings: Mapping[str, Any],
    db_path: Path, training_patterns: Collection[Any],
) -> tuple[dict[str, list[Item]], dict[str, Any]]:
    """Give each failed query one repair try (SPEC §10); return all kept and dropped queries, and counts.

    First-try queries come first, so they win over a repaired query with the same pattern. A repaired
    item, kept or dropped, has the first reason in ``repaired_from``.
    """
    timeout_s = settings["sql_filter"]["timeout_s"]
    first_reason, repair_items, by_index = {}, [], {item["index"]: item for item in items}
    for drop in first["dropped"]:
        item = by_index[drop["index"]]
        problem = repair_problem(drop, item["column_count"], timeout_s)
        if problem is not None:
            first_reason[drop["index"]] = drop["reason"]
            repair_items.append(P.build_repair_prompt(item, drop["sql"], problem))
    replies = model_replies(run_dir / "replies_sql_repair.jsonl", repair_items, model,
                            settings["stages"]["sql_repair"], settings["seed"], "sql_repair")

    def filter_step() -> dict[str, list[Item]]:
        with_reply = [{**item, "reply": replies[item["index"]][0], "repaired_from": first_reason[item["index"]]}
                      for item in repair_items]
        kept, dropped = filter_sqls(with_reply, db_path, timeout_s, training_patterns,
                                    {sql_keys(query["sql"])[1] for query in first["kept"]})
        return {"kept": kept,
                "dropped": [{**drop, "repaired_from": first_reason[drop["index"]]} for drop in dropped]}

    repaired = saved(run_dir / "step3_repair.json", filter_step)
    not_tried = [drop for drop in first["dropped"] if drop["index"] not in first_reason]
    queries = {"kept": first["kept"] + repaired["kept"], "dropped": not_tried + repaired["dropped"]}
    return queries, {"first_try_kept": len(first["kept"]), "tried": dict(Counter(first_reason.values())),
                     "passed_sql_filter": _repaired_counts(repaired["kept"])}


def _write_questions(
    kept: Sequence[Item], replies: Mapping[int, Sequence[str]], styles: Mapping[int, str], embed: Embed, seed: int
) -> dict[str, list[Item]]:
    """Step 4, second half: pick one question per query."""
    chosen, dropped = [], []
    for item in kept:
        index = item["index"]
        question = pick_question(replies[index], item["sql"], embed, P.rng_for(seed, "pick", index))
        if question is None:
            reason = "year_missing" if any(map(parse_reply, replies[index])) else "no_usable_question"
            dropped.append({"index": index, "step": "question", "reason": reason, "sql": item["sql"]})
        else:
            chosen.append({**item, **question, "question_style": styles[index]})
    return {"kept": chosen, "dropped": dropped}


def _round_trip(
    pairs: Sequence[Item], replies: Mapping[int, Sequence[str]], db_path: Path, timeout_s: float
) -> dict[str, list[Item]]:
    """Step 5, second half: keep the pairs with at least one matching attempt."""
    kept, dropped = [], []
    for pair in pairs:
        result = count_matches(pair["sql"], replies[pair["index"]], db_path, timeout_s)
        if result["matches"]:
            kept.append({**pair, "round_trip": result})
        else:
            dropped.append({"index": pair["index"], "step": "round_trip", "reason": "conditions_differ"
                            if result["same_answer"] else "no_match" if result["ran"] else "no_attempt_ran", "sql": pair["sql"], "question": pair["question"]})
    return {"kept": kept, "dropped": dropped}


def run(
    run_dir: Path, db_path: Path, records: Sequence[Mapping[str, Any]], settings: Mapping[str, Any],
    n_prompts: int, n_check: int, load_model: Callable[[], Model], load_embedder: Callable[[], Embed],
    inputs: Mapping[str, str], first_prompt: int = 0,
) -> dict[str, Any]:
    """Run or resume all steps in ``run_dir`` and return the summary.

    The run uses the prompts ``first_prompt`` to ``first_prompt + n_prompts - 1``.
    """
    run_dir.mkdir(parents=True, exist_ok=True)
    plan = {"first_prompt": first_prompt, "n_prompts": n_prompts, "n_check": n_check, "settings": settings, "inputs": dict(inputs)}
    if saved(run_dir / "plan.json", lambda: plan) != json.loads(json.dumps(plan)):
        raise ValueError(f"{run_dir} belongs to a run with other settings or inputs; use a new --run-name.")

    seed, stages, timeout_s = settings["seed"], settings["stages"], settings["sql_filter"]["timeout_s"]
    reset_peak_gpu_memory()
    model = load_model()
    styles = P.StylePool(records)

    builder = P.SqlPromptBuilder(db_path, styles, settings)
    items = [builder.build(index) for index in range(first_prompt, first_prompt + n_prompts)]
    sql_file = run_dir / "replies_sql.jsonl"
    replies = model_replies(sql_file, items, model, stages["sql"], seed, "sql")

    def filter_step() -> dict[str, list[Item]]:
        with_reply = [{**item, "reply": replies[item["index"]][0]} for item in items]
        kept, dropped = filter_sqls(with_reply, db_path, timeout_s, styles.patterns)
        return {"kept": kept, "dropped": dropped}

    queries, repair = saved(run_dir / "step3_sql.json", filter_step), None
    if settings["sql_filter"]["repair"]:
        queries, repair = _repair_sql(run_dir, items, queries, model, settings, db_path, styles.patterns)

    descriptions = P.load_column_descriptions()
    question_items = [P.build_question_prompt(q["sql"], q["index"], styles, descriptions, settings) for q in queries["kept"]]
    question_file = run_dir / "replies_question.jsonl"
    question_replies = model_replies(question_file, question_items, model, stages["question"], seed, "question")
    pairs = saved(run_dir / "step4_questions.json", lambda: _write_questions(
        queries["kept"], question_replies, {item["index"]: item["style"] for item in question_items},
        load_embedder(), seed))

    trip_items = [P.build_round_trip_prompt(p["question"], p["index"], builder.schema, styles, settings)
                  for p in pairs["kept"]]
    trip_file = run_dir / "replies_round_trip.jsonl"
    trip_replies = model_replies(trip_file, trip_items, model, stages["round_trip"], seed, "round_trip")
    final = saved(run_dir / "step5_round_trip.json", lambda: _round_trip(pairs["kept"], trip_replies, db_path, timeout_s))

    check, check_seconds = None, {}
    if n_check:
        check_items = saved(run_dir / "check_records.json", lambda: draw_check_records(
            records, n_check, settings["pilot"]["similar_from"], P.rng_for(seed, "check_records", 2), db_path, timeout_s))
        check = {}
        # Test the check twice: as used, and as it works for a query whose pattern is new.
        for name in ("all_examples", "pattern_hidden"):
            file = run_dir / f"replies_check_{name}.jsonl"
            check_prompts = [P.build_round_trip_prompt(
                c["question"], c["index"], builder.schema, styles, settings, exclude_id=c["id"],
                hidden_pattern=sql_keys(c["sql"])[1] if name == "pattern_hidden" else None) for c in check_items]
            check_replies = model_replies(file, check_prompts, model, stages["round_trip"], seed, f"check_{name}")
            check[name] = saved(run_dir / f"check_result_{name}.json",
                                lambda: measure_check(check_items, check_replies, db_path, timeout_s))
            check_seconds[f"check_{name}"] = _seconds(file)

    if repair is not None:
        repair["final_pairs"] = _repaired_counts(final["kept"])
    dropped = queries["dropped"] + pairs["dropped"] + final["dropped"]
    _write(run_dir / "generated.jsonl", _lines(final["kept"]))
    _write(run_dir / "dropped.jsonl", _lines(dropped))
    summary = {
        "component": "data_generation_e1",
        "git_commit": git_commit(),
        "model_revision": model.revision,
        **plan,
        "counts": {"prompts": n_prompts, "after_sql_filter": len(queries["kept"]),
                   "after_question": len(pairs["kept"]), "after_round_trip": len(final["kept"])},
        "dropped_by_step": {step: reason_counts([d for d in dropped if d["step"] == step])
                            for step in ("sql_filter", "question", "round_trip")},
        "repair": repair,
        "kept_new_pattern": sum(pair["new_pattern"] for pair in final["kept"]),
        "kept_by_difficulty": dict(Counter(pair["difficulty"] for pair in final["kept"])),
        "kept_by_result_columns": {str(k): v for k, v in Counter(p["result_columns"] for p in final["kept"]).items()},
        "round_trip_test": check,
        "model_seconds": {"sql": _seconds(sql_file), "sql_repair": _seconds(run_dir / "replies_sql_repair.jsonl"),
                          "question": _seconds(question_file),
                          "round_trip": _seconds(trip_file), **check_seconds},
        "gpu": gpu_info(),
        "peak_gpu_memory_mb_this_session": peak_gpu_memory_mb(),
        "versions": library_versions(),
    }
    _write(run_dir / "summary.json", json.dumps(summary, indent=2) + "\n")
    return summary


def choose_model(settings: Mapping[str, Any], key: str | None) -> dict[str, Any]:
    """Return the settings with the chosen model in ``model``; no key keeps the default model.

    The run saves these settings, so a run cannot be resumed with another model.
    """
    chosen = {name: value for name, value in settings.items() if name != "other_models"}
    if key is not None:
        if key not in settings["other_models"]:
            raise ValueError(f"Unknown --model {key!r}; choose from {sorted(settings['other_models'])}.")
        chosen["model"] = {**settings["model"], **settings["other_models"][key]}
    return chosen


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data-root", type=Path, required=True, help="EHRSQL folder with the database and train.json")
    parser.add_argument("--run-name", required=True, help="Folder name of this run")
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "data/generated")
    parser.add_argument("--prompts", type=int, help="Number of SQL prompts (default: pilot.prompts)")
    parser.add_argument("--first-prompt", type=int, default=0, help="Number of the first prompt (default: 0)")
    parser.add_argument("--check-records", type=int, help="Training pairs that test the round-trip check; 0 skips it")
    parser.add_argument("--model", help="Key from other_models in the settings (default: the approved model)")
    parser.add_argument("--smoke", action="store_true", help=f"{SMOKE_COUNT} prompts and {SMOKE_COUNT} check records")
    args = parser.parse_args(argv)
    if Path(args.run_name).name != args.run_name or args.run_name in ("", ".", ".."):
        parser.error("--run-name must be a plain folder name")
    if args.prompts is not None and args.prompts < 1:
        parser.error("--prompts must be at least 1")
    if args.first_prompt < 0:
        parser.error("--first-prompt must be 0 or more")
    if args.check_records is not None and (args.check_records < 0 or args.check_records == 1):
        parser.error("--check-records must be 0, or at least 2")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    settings = choose_model(P.load_settings(), args.model)
    n_prompts = settings["pilot"]["prompts"] if args.prompts is None else args.prompts
    n_check = settings["pilot"]["check_records"] if args.check_records is None else args.check_records
    if args.smoke:
        n_prompts = n_check = SMOKE_COUNT
    db_path = database_path(args.data_root)
    records = load_store(args.data_root, SFT_REPORT, SLICE_FILE)
    inputs = {"database": sha256(db_path), "train": sha256(_split_path(args.data_root, "train")),
              "sft_report": sha256(SFT_REPORT), "slice_file": sha256(SLICE_FILE)}

    from agentic_pipeline.agents.data_generation.llm import Embedder, LocalModel

    summary = run(
        args.output_dir / args.run_name, db_path, records, settings, n_prompts, n_check,
        lambda: LocalModel(settings["model"]), lambda: Embedder(settings["embedding_model"]), inputs,
        args.first_prompt,
    )
    shown = ("counts", "repair", "dropped_by_step", "kept_new_pattern", "round_trip_test", "model_seconds",
             "peak_gpu_memory_mb_this_session")
    print(json.dumps({key: summary[key] for key in shown}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
