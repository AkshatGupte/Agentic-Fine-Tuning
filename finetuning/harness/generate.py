"""Generate SQL completions from a Hugging Face causal language model.

Run a CPU smoke generation (downloads the tiny test model on first use):
    python finetuning/harness/generate.py --smoke
"""

from __future__ import annotations

import argparse
import logging
import math
from typing import Any, Sequence


LOGGER = logging.getLogger(__name__)
TINY_SMOKE_MODEL = "sshleifer/tiny-gpt2"


def load_model_and_tokenizer(model_name: str, load_in_4bit: bool = False) -> tuple[Any, Any]:
    """Load a causal model and left-padded tokenizer, optionally quantized to 4-bit."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    load_kwargs: dict[str, Any] = {"low_cpu_mem_usage": True}
    if torch.cuda.is_available():
        load_kwargs["device_map"] = "auto"
        load_kwargs["torch_dtype"] = torch.float16
    else:
        load_kwargs["torch_dtype"] = torch.float32
    if load_in_4bit:
        if not torch.cuda.is_available():
            raise ValueError("4-bit loading requires a CUDA-enabled environment.")
        load_kwargs["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True)
    model = AutoModelForCausalLM.from_pretrained(model_name, **load_kwargs)
    model.eval()
    return model, tokenizer


def _chat_prompts(prompts: Sequence[str], tokenizer: Any) -> list[str]:
    """Wrap each frozen text prompt as a user message when the tokenizer supports chat."""
    if getattr(tokenizer, "chat_template", None):
        return [
            tokenizer.apply_chat_template(
                [{"role": "user", "content": prompt}],
                tokenize=False,
                add_generation_prompt=True,
            )
            for prompt in prompts
        ]
    return list(prompts)


def generate_sql(
    prompts: Sequence[str], model: Any, tokenizer: Any, batch_size: int = 1, max_new_tokens: int = 256
) -> list[str]:
    """Generate one greedy completion per prompt with correct left-padding handling."""
    import torch

    completions: list[str] = []
    chat_prompts = _chat_prompts(prompts, tokenizer)
    for start in range(0, len(chat_prompts), batch_size):
        batch = chat_prompts[start : start + batch_size]
        inputs = tokenizer(batch, return_tensors="pt", padding=True)
        inputs = {name: value.to(model.device) for name, value in inputs.items()}
        with torch.inference_mode():
            generated_ids = model.generate(
                **inputs,
                do_sample=False,
                max_new_tokens=max_new_tokens,
                pad_token_id=tokenizer.pad_token_id,
            )
        completion_ids = generated_ids[:, inputs["input_ids"].shape[1] :]
        completions.extend(tokenizer.batch_decode(completion_ids, skip_special_tokens=True))
    return completions


CONFIDENCE_KEYS = ("min_token_prob", "mean_token_logprob", "max_token_entropy", "n_tokens")


def end_token_ids(model: Any, tokenizer: Any) -> set[int]:
    """Token ids that end a completion: the model's generation-config EOS ids plus the tokenizer's EOS id."""
    ids: set[int] = set()
    generation_config = getattr(model, "generation_config", None)
    for value in (getattr(generation_config, "eos_token_id", None), getattr(tokenizer, "eos_token_id", None)):
        if value is None:
            continue
        ids.update(int(item) for item in (value if isinstance(value, (list, tuple)) else [value]))
    return ids


def kept_token_count(token_ids: Sequence[int], end_ids: set[int]) -> int:
    """Number of generated tokens up to and including the first end token (all of them if none ends it).

    Same span as EHRSQL's ``T5/generate.py``: anything after the first end token is padding.
    """
    for position, token_id in enumerate(token_ids):
        if int(token_id) in end_ids:
            return position + 1
    return len(token_ids)


def summarize_confidence(token_logprobs: Sequence[float], token_entropies: Sequence[float]) -> dict[str, Any]:
    """Phase 3b confidence of one completion from its chosen-token log-probabilities and step entropies (nats)."""
    if len(token_logprobs) != len(token_entropies):
        raise ValueError("token_logprobs and token_entropies must have the same length.")
    n_tokens = len(token_logprobs)
    if n_tokens == 0:
        return {"min_token_prob": None, "mean_token_logprob": None, "max_token_entropy": None, "n_tokens": 0}
    return {
        "min_token_prob": math.exp(min(token_logprobs)),
        "mean_token_logprob": sum(token_logprobs) / n_tokens,
        "max_token_entropy": max(token_entropies),
        "n_tokens": n_tokens,
    }


def generate_sql_with_confidence(
    prompts: Sequence[str], model: Any, tokenizer: Any, batch_size: int = 1, max_new_tokens: int = 256
) -> tuple[list[str], list[dict[str, Any]]]:
    """``generate_sql`` plus each completion's token confidence (Phase 3b, ``docs/PHASE3B_CONFIDENCE_SPEC.md``).

    Same greedy call with ``output_scores=True, return_dict_in_generate=True``; the generated ids, and so the
    text, are the ones ``generate_sql`` returns. Per step, the scores ``generate`` used to pick the token are
    turned into a distribution over the whole vocabulary: entropy in nats, and the log-probability of the
    chosen token. Tokens counted: generated ones up to and including the first end token, before cleaning.
    """
    import torch

    completions: list[str] = []
    confidences: list[dict[str, Any]] = []
    end_ids = end_token_ids(model, tokenizer)
    chat_prompts = _chat_prompts(prompts, tokenizer)
    for start in range(0, len(chat_prompts), batch_size):
        batch = chat_prompts[start : start + batch_size]
        inputs = tokenizer(batch, return_tensors="pt", padding=True)
        inputs = {name: value.to(model.device) for name, value in inputs.items()}
        with torch.inference_mode():
            output = model.generate(
                **inputs,
                do_sample=False,
                max_new_tokens=max_new_tokens,
                pad_token_id=tokenizer.pad_token_id,
                output_scores=True,
                return_dict_in_generate=True,
            )
            completion_ids = output.sequences[:, inputs["input_ids"].shape[1] :]
            step_logprobs, step_entropies = [], []
            for step, scores in enumerate(output.scores):
                log_probs = torch.log_softmax(scores.float(), dim=-1)
                step_entropies.append(torch.special.entr(log_probs.exp()).sum(dim=-1))
                step_logprobs.append(log_probs.gather(-1, completion_ids[:, step : step + 1]).squeeze(-1))
            logprob_rows = torch.stack(step_logprobs, dim=1).tolist() if step_logprobs else [[] for _ in batch]
            entropy_rows = torch.stack(step_entropies, dim=1).tolist() if step_entropies else [[] for _ in batch]
        completions.extend(tokenizer.batch_decode(completion_ids, skip_special_tokens=True))
        for ids, logprobs, entropies in zip(completion_ids.tolist(), logprob_rows, entropy_rows, strict=True):
            kept = kept_token_count(ids, end_ids)
            confidences.append(summarize_confidence(logprobs[:kept], entropies[:kept]))
    return completions, confidences


def build_parser() -> argparse.ArgumentParser:
    """Build the standalone generation smoke-test parser."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=None, help="Hugging Face model id.")
    parser.add_argument("--smoke", action="store_true", help="Use a tiny model and five prompts on CPU.")
    parser.add_argument("--load-in-4bit", action="store_true")
    parser.add_argument("--batch-size", type=int, default=1)
    return parser


def main() -> None:
    """Run a small standalone generation check."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = build_parser().parse_args()
    if not args.model and not args.smoke:
        raise ValueError("Pass --model or --smoke.")
    model_name = TINY_SMOKE_MODEL if args.smoke else args.model
    model, tokenizer = load_model_and_tokenizer(model_name, args.load_in_4bit)
    prompts = ["Return only this SQL: SELECT 1;"] * (5 if args.smoke else 1)
    for completion in generate_sql(prompts, model, tokenizer, args.batch_size):
        print(completion)


if __name__ == "__main__":
    main()
