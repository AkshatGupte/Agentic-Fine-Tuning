"""The local model calls of E1: text generation and question embeddings.

The only E1 file that needs torch, transformers or sentence-transformers; they are imported when a
model is loaded, so everything else runs and is tested without them. No external API is used.

Example (Kaggle GPU):
    model = LocalModel(settings["model"])
    replies = model.generate(["Write one query ..."], samples=1, max_new_tokens=1024, seed=42)
"""

from __future__ import annotations

import gc
import logging
from pathlib import Path
from typing import Any, Mapping, Sequence

from finetuning.harness.generate import load_model_and_tokenizer

LOGGER = logging.getLogger(__name__)


def cached_revision(name: str) -> str | None:
    """Return the commit of the downloaded model, from its folder ``snapshots/<commit>/config.json``."""
    from huggingface_hub import try_to_load_from_cache

    path = try_to_load_from_cache(name, "config.json")
    return Path(path).parent.name if isinstance(path, str) else None


def set_compute_dtype(model: Any, dtype: Any) -> None:
    """Let every 4-bit layer of a loaded model calculate in ``dtype``.

    The shared loader is frozen and leaves this at float32, which bitsandbytes warns is slow for a
    float16 model. Its layers read ``compute_dtype`` on each call, so it can be set after loading.
    """
    layers = [module for module in model.modules() if hasattr(module, "compute_dtype")]
    if not layers:
        raise ValueError("compute_dtype is set, but the model has no 4-bit layers.")
    for layer in layers:
        layer.compute_dtype = dtype
        layer.compute_type_is_set = True
    LOGGER.info("%d 4-bit layers calculate in %s", len(layers), dtype)


class LocalModel:
    """A Hugging Face chat model that samples several replies per prompt."""

    def __init__(self, options: Mapping[str, Any]) -> None:
        self.name = options["name"]
        self.sampling = dict(options["sampling"])
        self.chat_options = dict(options.get("chat_options", {}))
        self.model, self.tokenizer = load_model_and_tokenizer(self.name, options["load_in_4bit"])
        if options.get("compute_dtype"):
            import torch

            set_compute_dtype(self.model, getattr(torch, options["compute_dtype"]))
        self.revision = cached_revision(self.name)

    def generate(self, prompts: Sequence[str], samples: int, max_new_tokens: int, seed: int) -> list[list[str]]:
        """OmniSQL's ``llm_inference``: return ``samples`` replies for each prompt.

        If the GPU runs out of memory, the work is halved and tried again: first fewer prompts at a
        time, then fewer replies at a time.
        """
        import torch

        try:
            return self._generate(prompts, samples, max_new_tokens, seed)
        except torch.OutOfMemoryError:
            if len(prompts) == 1 and samples == 1:
                raise
        # Outside the except block, so the failed call's memory can be freed.
        gc.collect()
        torch.cuda.empty_cache()
        LOGGER.warning("GPU out of memory with %d prompts x %d replies; halving", len(prompts), samples)
        if len(prompts) > 1:
            half = len(prompts) // 2
            return (self.generate(prompts[:half], samples, max_new_tokens, seed)
                    + self.generate(prompts[half:], samples, max_new_tokens, seed + 1))
        half = samples // 2
        first = self.generate(prompts, half, max_new_tokens, seed)
        second = self.generate(prompts, samples - half, max_new_tokens, seed + 1)
        return [first[0] + second[0]]

    def _chat(self, prompt: str) -> str:
        """Stage B's chat format for one prompt, plus the model's own options (such as thinking off)."""
        return self.tokenizer.apply_chat_template(
            [{"role": "user", "content": prompt}], tokenize=False, add_generation_prompt=True, **self.chat_options)

    def _generate(self, prompts: Sequence[str], samples: int, max_new_tokens: int, seed: int) -> list[list[str]]:
        import torch

        torch.manual_seed(seed)
        inputs = self.tokenizer([self._chat(prompt) for prompt in prompts], return_tensors="pt", padding=True)
        inputs = {name: value.to(self.model.device) for name, value in inputs.items()}
        with torch.inference_mode():
            output = self.model.generate(
                **inputs, do_sample=True, **self.sampling, num_return_sequences=samples,
                max_new_tokens=max_new_tokens, pad_token_id=self.tokenizer.pad_token_id,
            )
        texts = self.tokenizer.batch_decode(output[:, inputs["input_ids"].shape[1]:], skip_special_tokens=True)
        return [texts[start : start + samples] for start in range(0, len(texts), samples)]


class Embedder:
    """Sentence embeddings on the CPU, so the GPU stays free for the generator."""

    def __init__(self, name: str) -> None:
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(name, device="cpu")

    def __call__(self, texts: list[str]) -> list[list[float]]:
        return self.model.encode(texts, show_progress_bar=False).tolist()
