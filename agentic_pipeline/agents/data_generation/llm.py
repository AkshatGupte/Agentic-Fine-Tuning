"""The local model calls of E1: text generation and question embeddings.

The only E1 file that needs torch, transformers or sentence-transformers; they are imported when a
model is loaded, so everything else runs and is tested without them. No external API is used.

Example (Kaggle GPU):
    model = LocalModel(settings["model"])
    replies = model.generate(["Write one query ..."], samples=1, max_new_tokens=1024, seed=42)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

from finetuning.harness.generate import _chat_prompts, load_model_and_tokenizer


def cached_revision(name: str) -> str | None:
    """Return the commit of the downloaded model, from its folder ``snapshots/<commit>/config.json``."""
    from huggingface_hub import try_to_load_from_cache

    path = try_to_load_from_cache(name, "config.json")
    return Path(path).parent.name if isinstance(path, str) else None


class LocalModel:
    """A Hugging Face chat model that samples several replies per prompt."""

    def __init__(self, options: Mapping[str, Any]) -> None:
        self.name = options["name"]
        self.sampling = dict(options["sampling"])
        self.model, self.tokenizer = load_model_and_tokenizer(self.name, options["load_in_4bit"])
        self.revision = cached_revision(self.name)

    def generate(self, prompts: Sequence[str], samples: int, max_new_tokens: int, seed: int) -> list[list[str]]:
        """OmniSQL's ``llm_inference``: return ``samples`` replies for each prompt."""
        import torch

        torch.manual_seed(seed)
        inputs = self.tokenizer(_chat_prompts(prompts, self.tokenizer), return_tensors="pt", padding=True)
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
