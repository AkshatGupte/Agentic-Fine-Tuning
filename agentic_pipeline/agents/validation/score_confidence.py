"""Confidence filter of the noise experiment: how likely does a small model find the given SQL?

Spec: docs/NOISE_EXPERIMENT_SPEC.md, section 4. The model writes nothing. It reads Prompt B with the
question, then the pair's SQL, and the mean log-probability of the SQL tokens is saved (closer to 0 =
more likely). Base model only; the adapter was trained on these questions.

Run on Kaggle after ``run_noise prepare`` (resumable: scored IDs are skipped):
    python -m agentic_pipeline.agents.validation.score_confidence --out data/noise/v1
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence

from agentic_pipeline.agents.validation import run_noise
from common.sql.schema import get_schema
from finetuning.harness.ehrsql_prompts import build_ehrsql_prompt_b
from finetuning.harness.prompts import build_prompt_b

LOGGER = logging.getLogger("confidence")
MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
BATCH_SIZE = 8


class Scorer(Protocol):
    def __call__(self, prompts: Sequence[str], answers: Sequence[str]) -> list[tuple[float, int]]:
        """Return (mean log-probability, number of tokens) for each answer after its prompt."""


class ModelScorer:
    """Scores given answers with a local 4-bit model."""

    def __init__(self, name: str = MODEL) -> None:
        import torch

        from agentic_pipeline.agents.data_generation.llm import cached_revision, set_compute_dtype
        from finetuning.harness.generate import load_model_and_tokenizer

        self.model, self.tokenizer = load_model_and_tokenizer(name, load_in_4bit=True)
        set_compute_dtype(self.model, torch.float16)
        self.revision = cached_revision(name)

    def __call__(self, prompts: Sequence[str], answers: Sequence[str]) -> list[tuple[float, int]]:
        import torch

        from finetuning.harness.generate import _chat_prompts

        # Prompt and answer are tokenized apart, so the answer's tokens are known exactly.
        fronts = [self.tokenizer(text, add_special_tokens=False)["input_ids"] for text in _chat_prompts(prompts, self.tokenizer)]
        backs = [self.tokenizer(text, add_special_tokens=False)["input_ids"] for text in answers]
        longest = max(len(front) + len(back) for front, back in zip(fronts, backs))
        device = self.model.device
        ids = torch.full((len(fronts), longest), self.tokenizer.pad_token_id, device=device)
        mask = torch.zeros_like(ids)
        for row, (front, back) in enumerate(zip(fronts, backs)):  # padding on the right
            tokens = torch.tensor(front + back, device=device)
            ids[row, : len(tokens)], mask[row, : len(tokens)] = tokens, 1
        output = []
        with torch.inference_mode():
            hidden = self.model.model(input_ids=ids, attention_mask=mask, use_cache=False).last_hidden_state
            for row, (front, back) in enumerate(zip(fronts, backs)):
                # Only the SQL positions go through the output layer: the full table would not fit in memory.
                start = len(front) - 1
                logits = self.model.lm_head(hidden[row, start : start + len(back)]).float()
                chosen = torch.tensor(back, device=logits.device).unsqueeze(1)
                values = torch.log_softmax(logits, dim=-1).gather(1, chosen)
                output.append((values.mean().item(), len(back)))
        return output


def build_prompt(pair: Mapping[str, Any], schema: str) -> str:
    """Prompt B of the pair's own benchmark."""
    return (build_ehrsql_prompt_b if pair["set"] == "ehrsql" else build_prompt_b)(schema, pair["question"])


def score(out: Path, db_roots: Mapping[str, Path], scorer: Scorer, batch_size: int = BATCH_SIZE,
          limit: int | None = None) -> dict[str, Any]:
    """Score every pair that has no score yet and append it to ``confidence.jsonl``."""
    target = out / "confidence.jsonl"
    if target.exists():  # drop a half-written last line after a cut-off run
        text = target.read_text(encoding="utf-8")
        target.write_text(text[: text.rfind("\n") + 1], encoding="utf-8")
    done = {item["id"] for item in run_noise.read_lines(target)} if target.exists() else set()
    pairs = run_noise.read_lines(out / "pairs.jsonl")
    todo = [pair for pair in pairs if pair["id"] not in done]
    todo.sort(key=lambda pair: (pair["set"], pair["db_id"], len(pair["sql"]), pair["id"]))  # similar lengths together
    todo = todo[:limit]
    LOGGER.info("%d pairs, %d already done, %d to score", len(pairs), len(done), len(todo))
    schemas: dict[tuple[str, str], str] = {}
    started = time.perf_counter()
    with target.open("a", encoding="utf-8") as file:
        for start in range(0, len(todo), batch_size):
            batch = todo[start : start + batch_size]
            for pair in batch:
                key = (pair["set"], pair["db_id"])
                if key not in schemas:
                    schemas[key] = get_schema(run_noise.database_path(db_roots[pair["set"]], pair["db_id"]))
            results = scorer([build_prompt(pair, schemas[pair["set"], pair["db_id"]]) for pair in batch],
                             [pair["sql"] for pair in batch])
            for pair, (value, tokens) in zip(batch, results, strict=True):
                file.write(json.dumps({"id": pair["id"], "mean_logprob": value, "tokens": tokens}) + "\n")
            file.flush()
            if start // batch_size % 50 == 0:
                LOGGER.info("%d of %d, %.0f s", start + len(batch), len(todo), time.perf_counter() - started)
    return {"scored": len(todo), "seconds": round(time.perf_counter() - started, 1)}


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ehrsql-root", type=Path, default=run_noise.EHRSQL_ROOT)
    parser.add_argument("--spider-dbs", type=Path, default=run_noise.SPIDER_DBS)
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    parser.add_argument("--limit", type=int, help="Score only this many pairs (trial run)")
    args = parser.parse_args(argv)
    from finetuning.harness.measurement import gpu_info, peak_gpu_memory_mb

    scorer = ModelScorer()
    info_file = args.out / "confidence.json"
    runs = json.loads(info_file.read_text(encoding="utf-8"))["runs"] if info_file.exists() else []
    runs.append(score(args.out, {"ehrsql": args.ehrsql_root, "spider": args.spider_dbs}, scorer, args.batch_size, args.limit))
    info = {"model": MODEL, "revision": scorer.revision, "load_in_4bit": True, "compute_dtype": "float16",
            "batch_size": args.batch_size, "pairs_sha256": run_noise.sha256(args.out / "pairs.jsonl"),
            "gpu": gpu_info(), "peak_gpu_memory_mb": peak_gpu_memory_mb(), "runs": runs}
    info_file.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(info, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
