"""Tests for the whole generation run with a fake model on the made-up database."""

from __future__ import annotations

import json
import random

import pytest

from agentic_pipeline.agents.data_generation import run_generation
from agentic_pipeline.agents.data_generation.run_generation import _read_lines, choose_model, parse_args, run

SQLS = [
    "SELECT count(*)\nFROM patients;",
    "select count(*) from admissions",
    "select max(admissions.hadm_id) from admissions",
    "select patients.dod from patients",
    "select broken",
]
MARKER = "zebra"


class Stop(Exception):
    """Stands for a session that ends in the middle."""


class FakeModel:
    """Replies depend only on the prompts and the seed, like a seeded real model."""

    revision = "fake"

    def __init__(self, stop_after=None):
        self.calls, self.stop_after = 0, stop_after

    def generate(self, prompts, samples, max_new_tokens, seed):
        if self.calls == self.stop_after:
            raise Stop
        self.calls += 1
        rng = random.Random(seed)
        return [[self._reply(prompt, rng) for _ in range(samples)] for prompt in prompts]

    @staticmethod
    def _reply(prompt, rng):
        if "Write the question" in prompt:
            sql = prompt.split("```sql\n")[1].split("\n```")[0]
            return (f"[EXPLANATION-START]\nx\n[EXPLANATION-END]\n"
                    f"[QUESTION-START]\n{MARKER} {SQL_IDS[sql]} v{rng.randint(1, 9)}?\n[QUESTION-END]")
        if "Write one SQLite query that answers" in prompt:
            question = prompt.split("**Question**\n")[1].split("\n")[0]
            if question.startswith(MARKER) and question.split()[1] != "2":  # query 2 never comes back
                return f"```sql\n{SQLS[int(question.split()[1])]}\n```"
            return "I do not know."
        return f"```sql\n{rng.choice(SQLS)}\n```"


SQL_IDS = {"select count(*) from patients": 0, SQLS[1]: 1, SQLS[2]: 2}


def embed(texts):
    return [[1.0, len(text)] for text in texts]


@pytest.fixture
def start(db_path, tmp_path, records, settings, monkeypatch):
    monkeypatch.setattr(run_generation, "git_commit", lambda: "test")

    def _start(name="run", model=None, n_prompts=20, n_check=0, first_prompt=0, **changes):
        model = model or FakeModel()
        folder = tmp_path / name
        with_repair = {**settings, "sql_filter": {**settings["sql_filter"], "repair": True}}
        summary = run(folder, db_path, records, {**with_repair, **changes}, n_prompts, n_check,
                      lambda: model, lambda: embed, {"database": "hash"}, first_prompt)
        return folder, summary, model

    return _start


def test_full_run(start):
    folder, summary, _ = start()
    kept, dropped = _read_lines(folder / "generated.jsonl"), _read_lines(folder / "dropped.jsonl")
    assert {item["sql"] for item in kept} == {"select count(*) from patients", SQLS[1]}  # tidied text
    for item in kept:
        assert item["question"].startswith(MARKER) and item["new_pattern"] is True
        assert item["usable_questions"] == 5 and item["round_trip"] == {"attempts": 3, "ran": 3, "same_answer": 3, "matches": 3}
        assert item["result_columns"] == 1 and item["example_ids"] and item["difficulty"]
    assert summary["counts"] == {"prompts": 20, "after_sql_filter": 3, "after_question": 3, "after_round_trip": 2}
    assert len(kept) + len(dropped) == 20 and {item["index"] for item in kept + dropped} == set(range(20))
    assert set(summary["dropped_by_step"]["sql_filter"]) == {"duplicate_pattern", "blank_result", "no_such_column"}
    assert summary["dropped_by_step"]["round_trip"] == {"no_attempt_ran": 1}


def test_summary_holds_no_questions_or_sql(start):
    folder, summary, _ = start(n_check=2)
    assert summary["repair"]["tried"]
    text = (folder / "summary.json").read_text(encoding="utf-8").lower()
    for secret in (MARKER, "from patients", "from admissions", "toy question", str(folder).lower()):
        assert secret not in text


@pytest.mark.parametrize("stop_after", [0, 2, 5, 6, 7, 8, 9, 10])
def test_resumed_run_equals_one_run(start, stop_after):
    whole, summary, model = start("whole", n_check=2)
    with pytest.raises(Stop):
        start("parts", FakeModel(stop_after), n_check=2)
    parts, resumed, second = start("parts", n_check=2)
    assert second.calls == model.calls - stop_after  # no finished call is repeated
    for name in ("generated.jsonl", "dropped.jsonl", "check_result_all_examples.json",
                 "check_result_pattern_hidden.json"):
        assert (parts / name).read_bytes() == (whole / name).read_bytes()
    assert resumed["counts"] == summary["counts"]


def test_half_written_line_is_generated_again(start):
    whole, _, _ = start("whole")
    parts, _, _ = start("parts")
    for name in ("step3_sql.json", "step4_questions.json", "step5_round_trip.json"):
        (parts / name).unlink()
    path = parts / "replies_sql.jsonl"
    path.write_text(path.read_text()[:-30])
    _, _, model = start("parts")
    assert model.calls == 1
    assert (parts / "generated.jsonl").read_bytes() == (whole / "generated.jsonl").read_bytes()


def test_choosing_a_model_changes_only_the_model(settings):
    default, other = choose_model(settings, None), choose_model(settings, "qwen3.5-9b")
    assert default["model"] == settings["model"] and other["model"]["name"] == "Qwen/Qwen3.5-9B"
    assert other["model"]["sampling"] == default["model"]["sampling"] and other["model"]["load_in_4bit"] is True
    assert "other_models" not in default
    assert {k: v for k, v in other.items() if k != "model"} == {k: v for k, v in default.items() if k != "model"}
    with pytest.raises(ValueError, match="Unknown --model"):
        choose_model(settings, "typo")


def test_a_run_cannot_change_its_model(db_path, tmp_path, records, settings, monkeypatch):
    monkeypatch.setattr(run_generation, "git_commit", lambda: "test")

    def go(key):
        return run(tmp_path / "run", db_path, records, choose_model(settings, key), 2, 0,
                   FakeModel, lambda: embed, {"database": "hash"})

    assert go("qwen3.5-9b")["settings"]["model"]["name"] == "Qwen/Qwen3.5-9B"
    with pytest.raises(ValueError, match="other settings"):
        go(None)


def test_other_settings_cannot_resume_a_run(start):
    start()
    with pytest.raises(ValueError, match="other settings"):
        start(seed=7)
    with pytest.raises(ValueError, match="other settings"):
        start(n_prompts=21)


def test_nothing_survives(start):
    class Silent(FakeModel):
        def generate(self, prompts, samples, max_new_tokens, seed):
            return [["no idea"] * samples for _ in prompts]

    folder, summary, _ = start(model=Silent())
    assert summary["counts"]["after_round_trip"] == 0
    assert summary["dropped_by_step"]["sql_filter"] == {"no_sql_block": 20}
    assert (folder / "generated.jsonl").read_text() == ""


class Repairer(FakeModel):
    """Writes ``first`` in turn, and ``second`` in turn when asked to repair."""

    def __init__(self, first, second):
        super().__init__()
        self.first, self.second, self.repair_prompts = iter(first), iter(second), []

    def _reply(self, prompt, rng):
        if "**Previous Query**" in prompt:
            self.repair_prompts.append(prompt)
            return f"```sql\n{next(self.second)}\n```"
        if "Write one new, executable" in prompt:
            return f"```sql\n{next(self.first)}\n```"
        return FakeModel._reply(prompt, rng)


def test_a_failed_query_gets_one_repair_try(start):
    model = Repairer(["select broken", "select patients.dod from patients", SQLS[1], SQLS[1]],
                     [SQLS[0], "select still_broken"])
    folder, summary, _ = start(model=model, n_prompts=4)
    assert len(model.repair_prompts) == 2  # not the repeated pattern, and no second repair
    assert "no such column: broken" in model.repair_prompts[0] and "finds nothing" in model.repair_prompts[1]
    assert summary["repair"] == {
        "first_try_kept": 1, "tried": {"no_such_column": 1, "blank_result": 1},
        "passed_sql_filter": {"no_such_column": 1}, "final_pairs": {"no_such_column": 1}}
    assert summary["counts"]["after_sql_filter"] == 2
    kept = {item["index"]: item for item in _read_lines(folder / "generated.jsonl")}
    assert kept[0]["repaired_from"] == "no_such_column" and "repaired_from" not in kept[2]
    dropped = {item["index"]: item for item in _read_lines(folder / "dropped.jsonl")}
    assert set(dropped) == {1, 3}
    assert (dropped[1]["reason"], dropped[1]["repaired_from"]) == ("no_such_column", "blank_result")
    assert dropped[3]["reason"] == "duplicate_pattern" and "repaired_from" not in dropped[3]


def test_a_first_try_query_wins_over_a_repaired_one(start):
    model = Repairer(["select broken", SQLS[1]], [SQLS[1]])
    folder, summary, _ = start(model=model, n_prompts=2)
    assert [item["index"] for item in _read_lines(folder / "generated.jsonl")] == [1]
    assert summary["dropped_by_step"]["sql_filter"] == {"duplicate_pattern": 1}


def test_a_run_can_start_at_a_later_prompt(start):
    model = Repairer(["select broken", SQLS[1]], [SQLS[0]])
    folder, summary, _ = start(model=model, n_prompts=2, first_prompt=300)
    assert {item["index"] for item in _read_lines(folder / "generated.jsonl")} == {300, 301}
    assert summary["first_prompt"] == 300 and summary["counts"]["prompts"] == 2
    with pytest.raises(ValueError, match="other settings"):
        start(n_prompts=2)


def test_a_question_that_loses_a_condition_is_dropped(start):
    sql = "select count(*) from admissions where admissions.hadm_id > 1"  # true for every stay

    class Forgetful(FakeModel):
        @staticmethod
        def _reply(prompt, rng):
            if "Write the question" in prompt:
                return f"[EXPLANATION-START]\nx\n[EXPLANATION-END]\n[QUESTION-START]\n{MARKER} 1?\n[QUESTION-END]"
            return f"```sql\n{SQLS[1] if 'that answers' in prompt else sql}\n```"

    _, summary, _ = start(model=Forgetful(), n_prompts=1)
    assert summary["dropped_by_step"]["round_trip"] == {"conditions_differ": 1}


def test_repair_can_be_switched_off(start, settings):
    model = Repairer(["select broken", SQLS[1]], [])
    _, summary, _ = start(model=model, n_prompts=2, sql_filter={**settings["sql_filter"], "repair": False})
    assert summary["repair"] is None and model.repair_prompts == []
    assert summary["dropped_by_step"]["sql_filter"] == {"no_such_column": 1}


def test_wrong_number_of_replies_stops(start):
    class Short(FakeModel):
        def generate(self, prompts, samples, max_new_tokens, seed):
            return [["x"] * samples for _ in prompts][:-1]

    with pytest.raises(ValueError, match="wrong number"):
        start(model=Short())


def test_check_result_is_in_the_summary(start):
    _, summary, _ = start(n_check=2)
    assert set(summary["round_trip_test"]) == {"all_examples", "pattern_hidden"}
    for result in summary["round_trip_test"].values():
        assert result["correct"] == {"passed": 0, "total": 2}  # the fake cannot answer these
    assert {"check_all_examples", "check_pattern_hidden"} < set(summary["model_seconds"])


@pytest.mark.parametrize("extra", [["--run-name", "../x"], ["--run-name", "a", "--prompts", "0"],
                                   ["--run-name", "a", "--check-records", "1"], ["--run-name", "a", "--first-prompt", "-1"]])
def test_bad_arguments(extra):
    with pytest.raises(SystemExit):
        parse_args(["--data-root", "x", *extra])


def test_settings_file_has_every_stage(settings):
    json.dumps(settings)
    assert set(settings["stages"]) == {"sql", "sql_repair", "question", "round_trip"}
    assert all(set(stage) == {"samples", "max_new_tokens", "batch"} for stage in settings["stages"].values())
