"""Phase 3b: ``generate_sql_with_confidence`` on a real (tiny, randomly initialised) Hugging Face model.

Needs torch + transformers, so it is skipped locally and run on Kaggle in the code-check cell:
    python -m pytest -q finetuning/harness/test_generate_confidence.py
No download: the model is built from a config.
"""

from __future__ import annotations

import math

import pytest

torch = pytest.importorskip("torch")
transformers = pytest.importorskip("transformers")

from finetuning.harness.generate import generate_sql, generate_sql_with_confidence  # noqa: E402


VOCAB = list("\0^$abcdefghijklmnopqrstuvwxyz ;*=")
PAD, EOS = 0, 2


class CharTokenizer:
    """Character tokenizer with left padding, enough for ``generate_sql``."""

    chat_template = None
    pad_token_id = PAD
    eos_token_id = EOS

    def __call__(self, texts: list[str], return_tensors: str = "pt", padding: bool = True) -> dict:
        rows = [[VOCAB.index(char) for char in text] for text in texts]
        width = max(len(row) for row in rows)
        ids = [[PAD] * (width - len(row)) + row for row in rows]
        mask = [[0] * (width - len(row)) + [1] * len(row) for row in rows]
        return {"input_ids": torch.tensor(ids), "attention_mask": torch.tensor(mask)}

    def batch_decode(self, ids: torch.Tensor, skip_special_tokens: bool = True) -> list[str]:
        return ["".join(VOCAB[i] for i in row if not (skip_special_tokens and i in (PAD, EOS))) for row in ids.tolist()]


@pytest.fixture(scope="module")
def model():
    torch.manual_seed(0)
    config = transformers.GPT2Config(vocab_size=len(VOCAB), n_positions=64, n_embd=16, n_layer=1, n_head=2,
                                     bos_token_id=EOS, eos_token_id=EOS)
    return transformers.GPT2LMHeadModel(config).eval()


PROMPTS = ["select a", "count b;", "where x = y"]


def test_text_matches_generate_sql(model) -> None:
    tokenizer = CharTokenizer()
    plain = generate_sql(PROMPTS, model, tokenizer, batch_size=1, max_new_tokens=8)
    texts, confidences = generate_sql_with_confidence(PROMPTS, model, tokenizer, batch_size=1, max_new_tokens=8)
    assert texts == plain
    assert len(confidences) == len(PROMPTS)


def test_confidence_matches_teacher_forced_recompute(model) -> None:
    tokenizer = CharTokenizer()
    for prompt in PROMPTS:
        _, (confidence,) = generate_sql_with_confidence([prompt], model, tokenizer, max_new_tokens=8)
        inputs = tokenizer([prompt])
        with torch.inference_mode():
            sequence = model.generate(**inputs, do_sample=False, max_new_tokens=8, pad_token_id=PAD)
            logits = model(sequence).logits[0].float()
        prompt_len = inputs["input_ids"].shape[1]
        generated = sequence[0, prompt_len:].tolist()
        kept = next((i + 1 for i, token in enumerate(generated) if token == EOS), len(generated))
        log_probs = torch.log_softmax(logits[prompt_len - 1 : prompt_len - 1 + kept], dim=-1)
        chosen = [log_probs[step, token].item() for step, token in enumerate(generated[:kept])]
        entropies = (-(log_probs.exp() * log_probs).sum(dim=-1)).tolist()
        assert all(log_probs[step].argmax().item() == token for step, token in enumerate(generated[:kept]))  # greedy
        assert confidence["n_tokens"] == kept
        assert confidence["max_token_entropy"] == pytest.approx(max(entropies), rel=1e-4)
        assert confidence["mean_token_logprob"] == pytest.approx(sum(chosen) / kept, rel=1e-4)
        assert confidence["min_token_prob"] == pytest.approx(math.exp(min(chosen)), rel=1e-4)
        assert 0.0 <= confidence["max_token_entropy"] <= math.log(len(VOCAB)) + 1e-6
