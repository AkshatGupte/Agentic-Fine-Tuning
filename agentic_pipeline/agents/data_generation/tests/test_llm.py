"""Test the model call with stand-ins for torch and the model (neither is installed locally)."""

from __future__ import annotations

import contextlib
import sys
from types import SimpleNamespace

import pytest

from agentic_pipeline.agents.data_generation import llm
from agentic_pipeline.agents.data_generation.run_generation import choose_model


class Grid(list):
    """A list of rows with the two tensor features the code uses: ``shape`` and ``[:, start:]``."""

    @property
    def shape(self):
        return (len(self), len(self[0]))

    def to(self, device):
        return self

    def __getitem__(self, key):
        return Grid(row[key[1]] for row in self) if isinstance(key, tuple) else super().__getitem__(key)


class Tokenizer:
    pad_token_id = 0

    def __init__(self):
        self.chat_options, self.seen = [], []

    def apply_chat_template(self, messages, tokenize, add_generation_prompt, **options):
        assert tokenize is False and add_generation_prompt is True
        self.chat_options.append(options)
        return f"<{messages[0]['role']}>{messages[0]['content']}"

    def __call__(self, prompts, return_tensors, padding):
        self.seen += prompts
        return {"input_ids": Grid([[1, 1, 1] for _ in prompts])}

    def batch_decode(self, rows, skip_special_tokens):
        return [f"reply {row[0]}" for row in rows]


@pytest.mark.parametrize("key, name, chat_options", [
    (None, "Qwen/Qwen2.5-Coder-7B-Instruct", {}),
    ("qwen3.5-9b", "Qwen/Qwen3.5-9B", {"enable_thinking": False}),
])
def test_generate_groups_replies_by_prompt_and_drops_the_prompt(monkeypatch, settings, key, name, chat_options):
    seeds, calls, loaded, tokenizer = [], [], [], Tokenizer()

    class Model:
        device = "cpu"
        layers = [SimpleNamespace(compute_dtype="float32"), SimpleNamespace(weight=1)]

        def modules(self):
            return self.layers

        def generate(self, input_ids, **options):
            calls.append(options)
            total = len(input_ids) * options["num_return_sequences"]
            return Grid([[1, 1, 1, 100 + n] for n in range(total)])

    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(
        manual_seed=seeds.append, inference_mode=contextlib.nullcontext, OutOfMemoryError=MemoryError, float16="half"))
    monkeypatch.setattr(llm, "load_model_and_tokenizer", lambda *args: loaded.append(args) or (Model(), tokenizer))
    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(
        try_to_load_from_cache=lambda name, file: f"/cache/snapshots/abc/{file}"))
    model = llm.LocalModel(choose_model(settings, key)["model"])
    assert model.generate(["a", "b"], samples=3, max_new_tokens=9, seed=5) == [
        ["reply 100", "reply 101", "reply 102"], ["reply 103", "reply 104", "reply 105"]]
    assert model.revision == "abc" and seeds == [5] and loaded == [(name, True)]
    assert Model.layers[0].compute_dtype == "half" and not hasattr(Model.layers[1], "compute_dtype")
    assert tokenizer.seen == ["<user>a", "<user>b"] and tokenizer.chat_options == [chat_options] * 2
    assert calls == [{"do_sample": True, "temperature": 0.8, "top_p": 1.0, "top_k": 0, "repetition_penalty": 1.0,
                      "num_return_sequences": 3, "max_new_tokens": 9, "pad_token_id": 0}]


def test_compute_dtype_needs_4bit_layers():
    with pytest.raises(ValueError, match="no 4-bit layers"):
        llm.set_compute_dtype(SimpleNamespace(modules=lambda: [SimpleNamespace(weight=1)]), "half")


@pytest.mark.parametrize("fits, expected_calls", [
    (6, [(2, 3)]),                                       # everything at once
    (3, [(2, 3), (1, 3), (1, 3)]),                       # one prompt at a time
    (2, [(2, 3), (1, 3), (1, 1), (1, 2), (1, 3), (1, 1), (1, 2)]),  # and fewer replies at a time
])
def test_low_memory_halves_the_work(monkeypatch, fits, expected_calls):
    class OutOfMemory(Exception):
        pass

    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(
        OutOfMemoryError=OutOfMemory, cuda=SimpleNamespace(empty_cache=lambda: None)))
    model, calls, seeds = object.__new__(llm.LocalModel), [], []

    def attempt(prompts, samples, max_new_tokens, seed):
        calls.append((len(prompts), samples))
        if len(prompts) * samples > fits:
            raise OutOfMemory
        seeds.append(seed)
        return [[f"{prompt} {seed} {n}" for n in range(samples)] for prompt in prompts]

    model._generate = attempt
    replies = model.generate(["a", "b"], 3, 9, 10)
    assert calls == expected_calls
    assert [len(reply) for reply in replies] == [3, 3]
    assert [reply[0][0] for reply in replies] == ["a", "b"]
    assert all(len(set(reply)) == 3 for reply in replies)  # the parts are different samples


def test_memory_error_is_reported_when_nothing_can_be_halved(monkeypatch):
    class OutOfMemory(Exception):
        pass

    def attempt(*args):
        raise OutOfMemory

    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(
        OutOfMemoryError=OutOfMemory, cuda=SimpleNamespace(empty_cache=lambda: None)))
    model = object.__new__(llm.LocalModel)
    model._generate = attempt
    with pytest.raises(OutOfMemory):
        model.generate(["a"], 1, 9, 10)


def test_settings_name_the_approved_model(settings):
    assert settings["model"]["name"] == "Qwen/Qwen2.5-Coder-7B-Instruct" and settings["model"]["load_in_4bit"] is True


@pytest.mark.parametrize("module", ["torch", "sentence_transformers"])
def test_importing_the_run_needs_no_model_library(module):
    import agentic_pipeline.agents.data_generation.run_generation  # noqa: F401

    assert module not in sys.modules
