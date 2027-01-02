"""Tests for api_model.py with a fake server: no network, no real key."""

from __future__ import annotations

import pytest

from agentic_pipeline.agents.data_generation import prompts as P
from agentic_pipeline.agents.validation import api_model, run_round_trip

KEY = "secret-test-key"
OK = {"candidates": [{"content": {"parts": [{"text": "hidden", "thought": True}, {"text": "SELECT 1"}]}, "finishReason": "STOP"}],
      "modelVersion": "fake-1", "usageMetadata": {"promptTokenCount": 7}}


def limit(quota: str) -> dict:
    return {"error": {"details": [{"violations": [{"quotaId": quota}]}, {"retryDelay": "3s"}]}}


def make(tmp_path, answers):
    key_file = tmp_path / "key"
    key_file.write_text(KEY + "\n")
    sent, waits, queue = [], [], list(answers)

    def send(url, key, body):
        sent.append((url, key, body))
        return queue.pop(0)

    return api_model.GeminiModel("m", key_file, 60, send, waits.append), sent, waits


def test_one_request_per_reply_with_different_seeds(tmp_path):
    model, sent, _ = make(tmp_path, [(200, OK)] * 3)
    assert model.generate(["q"], 3, 2048, 5) == [["SELECT 1"] * 3]
    assert len({body["generationConfig"]["seed"] for _, _, body in sent}) == 3
    assert all(KEY not in url and key == KEY for url, key, _ in sent)
    assert model.revision == "fake-1" and model.usage["promptTokenCount"] == 21


def test_waits_as_asked_and_tries_again(tmp_path):
    model, _, waits = make(tmp_path, [(429, limit("PerMinute")), (503, {}), (0, {}), (200, OK)])
    assert model.generate(["q"], 1, 10, 0) == [["SELECT 1"]]
    assert 3.0 in waits


def test_daily_limit_and_bad_request_stop_the_run(tmp_path):
    model, _, _ = make(tmp_path, [(429, limit("RequestsPerDayPerProject"))])
    with pytest.raises(api_model.DailyLimitReached):
        model.generate(["q"], 1, 10, 0)
    model, sent, _ = make(tmp_path, [(400, {"error": {"message": "private prompt text"}})])
    with pytest.raises(RuntimeError, match="status 400") as error:
        model.generate(["q"], 1, 10, 0)
    assert len(sent) == 1 and "private" not in str(error.value) and KEY not in str(error.value)


def test_blocked_reply_is_an_empty_attempt(tmp_path):
    model, _, _ = make(tmp_path, [(200, {"promptFeedback": {"blockReason": "OTHER"}})])
    assert model.generate(["q"], 1, 10, 0) == [[""]]


def test_daily_limit_keeps_finished_questions(tmp_path):
    settings = run_round_trip.api_settings(P.load_settings(), "m")
    assert settings["stages"]["round_trip"]["samples"] == 1 and "other" not in settings["model"]
    items = [{"index": i, "prompt": str(i)} for i in range(2)]
    first, _, _ = make(tmp_path, [(200, OK)] + [(429, limit("PerDay"))])
    with pytest.raises(api_model.DailyLimitReached):
        run_round_trip.run(tmp_path / "out", ["a", "b"], items, settings, {}, lambda: first)
    assert list(run_round_trip.load_attempts(tmp_path / "out")) == ["a"]
    second, sent, _ = make(tmp_path, [(200, OK)])
    run_round_trip.run(tmp_path / "out", ["a", "b"], items, settings, {}, lambda: second)
    assert len(sent) == 1 and set(run_round_trip.load_attempts(tmp_path / "out")) == {"a", "b"}
    with pytest.raises(ValueError, match="other questions or settings"):  # the local model needs its own folder
        run_round_trip.run(tmp_path / "out", ["a", "b"], items, P.load_settings(), {}, lambda: second)
