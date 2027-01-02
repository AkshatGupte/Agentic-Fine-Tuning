"""Google Gemini in place of the local model, for the comparison run of docs/V2_SPEC.md section 10 only.

The working system stays local. Only public EHRSQL text may be sent: never database rows, original
MIMIC-III data or generated pairs. ``run_round_trip.py`` is the only user, and it reads EHRSQL's
``train`` split only. The key is read from a file outside the repository and is never printed.

Example:
    model = GeminiModel("gemini-3.5-flash-lite", Path("~/.config/aft/gemini_key").expanduser(), 10)
    model.generate(["Write one query ..."], samples=3, max_new_tokens=2048, seed=42)
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

LOGGER = logging.getLogger(__name__)
URL = "https://generativelanguage.googleapis.com/v1beta/models/{name}:generateContent"
DEFAULT_KEY_FILE = Path.home() / ".config/aft/gemini_key"
MAX_TRIES = 6
TIMEOUT_S = 120


class DailyLimitReached(RuntimeError):
    """The free requests of today are used up; the same command continues the run later."""


def post(url: str, key: str, body: Mapping[str, Any]) -> tuple[int, dict[str, Any]]:
    """Send one request; return the HTTP status and the JSON reply. The key goes in a header, not the URL."""
    request = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read())
        except ValueError:
            return error.code, {}
    except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError):
        return 0, {}  # no usable answer: try again


def reply_text(answer: Mapping[str, Any]) -> str:
    """Return the text of the first candidate without thoughts; empty if there is none."""
    candidates = answer.get("candidates") or [{}]
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "".join(part.get("text", "") for part in parts if not part.get("thought"))


def limit_details(answer: Mapping[str, Any]) -> tuple[bool, float | None]:
    """Read a 429 reply: is it a daily limit, and how many seconds does the server ask to wait?"""
    daily, wait = False, None
    for detail in (answer.get("error") or {}).get("details") or []:
        daily |= any("PerDay" in str(item.get("quotaId", "")) for item in detail.get("violations") or [])
        if str(detail.get("retryDelay", "")).endswith("s"):
            wait = float(detail["retryDelay"][:-1])
    return daily, wait


class GeminiModel:
    """Same interface as the Data Generation agent's ``LocalModel``; one request per reply."""

    def __init__(self, name: str, key_file: Path, requests_per_minute: float,
                 send: Callable[[str, str, Mapping[str, Any]], tuple[int, dict[str, Any]]] = post,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self._key = key_file.read_text(encoding="utf-8").strip()
        if not self._key:
            raise ValueError(f"{key_file} is empty.")
        self.name, self.revision = name, None
        self.pause_s, self._send, self._sleep = 60 / requests_per_minute, send, sleep
        self._last = float("-inf")
        self.usage: Counter[str] = Counter()

    def generate(self, prompts: Sequence[str], samples: int, max_new_tokens: int, seed: int) -> list[list[str]]:
        return [[self._ask(prompt, max_new_tokens, (seed + sample) % 2**31) for sample in range(samples)]
                for prompt in prompts]

    def _ask(self, prompt: str, max_new_tokens: int, seed: int) -> str:
        # Temperature is left out: this model family ignores it.
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"maxOutputTokens": max_new_tokens, "seed": seed}}
        status = 0
        for number in range(MAX_TRIES):
            self._sleep(max(0.0, self._last + self.pause_s - time.monotonic()))
            self._last = time.monotonic()
            status, answer = self._send(URL.format(name=self.name), self._key, body)
            self.usage["requests"] += 1
            if status == 200:
                self.revision = answer.get("modelVersion", self.revision)
                for key, value in (answer.get("usageMetadata") or {}).items():
                    if isinstance(value, int):
                        self.usage[key] += value
                reason = (answer.get("candidates") or [{}])[0].get("finishReason", "no_candidate")
                self.usage[f"finish_{reason}"] += 1
                return reply_text(answer)
            daily, wait = limit_details(answer) if status == 429 else (False, None)
            if daily:
                raise DailyLimitReached("Daily limit reached. Run the same command again after the reset.")
            if status not in (0, 408, 429) and status < 500:
                break
            LOGGER.warning("request failed with status %d; trying again", status)
            self._sleep(wait if wait is not None else min(60.0, 2.0 ** (number + 1)))
        raise RuntimeError(f"Gemini request failed with status {status}.")  # the reply may repeat the prompt: not shown
