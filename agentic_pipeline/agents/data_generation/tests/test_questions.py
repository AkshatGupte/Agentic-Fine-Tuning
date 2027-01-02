"""Tests for reading and picking the model's questions."""

from __future__ import annotations

import random

import pytest

from agentic_pipeline.agents.data_generation.prompts import build_question_prompt, load_column_descriptions
from agentic_pipeline.agents.data_generation.questions import (
    mentions_years, most_typical, parse_reply, pick_question, sql_years,
)

# "how many?" lies between the other two counting questions; "which ones?" points elsewhere.
VECTORS = {"how many?": [1.0, 0.0, 0.0], "count them?": [1.0, 0.3, 0.0], "what number?": [1.0, -0.3, 0.0],
           "which ones?": [0.0, 0.0, 1.0]}


def reply(question: str, explanation: str = "It counts.") -> str:
    return (f"[EXPLANATION-START]\n{explanation}\n[EXPLANATION-END]\n\n"
            f"[QUESTION-START]\n{question}\n[QUESTION-END]")


def embed(texts):
    return [VECTORS[text] for text in texts]


def no_embedding(texts):
    raise AssertionError("not needed for one or two questions")


def test_parse_reply():
    assert parse_reply("Sure!\n" + reply("How  many\npatients?")) == {
        "question": "How many patients?", "explanation": "It counts."}


@pytest.mark.parametrize("text", [
    "", "How many patients?", reply(""), reply("How many?", explanation=" "),
    reply("(the question)"), reply("How many?").replace("[QUESTION-END]", ""),
])
def test_unusable_replies(text):
    assert parse_reply(text) is None


def test_prompt_echo_is_not_a_question(styles, settings):
    prompt = build_question_prompt("select 1", 0, styles, load_column_descriptions(), settings)["prompt"]
    assert parse_reply(prompt) is None


def test_the_odd_question_is_not_picked():
    replies = [reply("which ones?"), reply("count them?"), "broken", reply("how many?"), reply("what number?")]
    chosen = pick_question(replies, "select 1", embed, random.Random(0))
    assert chosen == {"question": "how many?", "explanation": "It counts.", "usable_questions": 4}


def test_most_typical_ignores_length_and_handles_zero_vectors():
    assert most_typical([[0.0, 1.0], [5.0, 0.0], [1.0, 0.0]]) == 1  # tie: the first one
    assert most_typical([[0.0, 0.0], [1.0, 0.0], [1.0, 0.0]]) == 1


def test_few_usable_questions():
    assert pick_question(["broken", ""], "select 1", no_embedding, random.Random(0)) is None
    assert pick_question([reply("how many?"), ""], "select 1", no_embedding, random.Random(0))["question"] == "how many?"
    two = [reply("how many?"), reply("which ones?")]
    picks = [pick_question(two, "select 1", no_embedding, random.Random(seed))["question"] for seed in range(20)]
    assert set(picks) == {"how many?", "which ones?"}
    assert picks == [pick_question(two, "select 1", no_embedding, random.Random(seed))["question"] for seed in range(20)]


def test_wrong_number_of_vectors_stops():
    with pytest.raises(ValueError, match="1 vectors for 3"):
        pick_question([reply("how many?")] * 3, "select 1", lambda texts: [[1.0]], random.Random(0))


def test_sql_years():
    sql = "select 1 where a = '2104' and b >= '2103-05' and c < '2102-01-31 10:00:00' and d = 2101 and e = '2105x'"
    assert sql_years(sql) == {"2104", "2103", "2102"}


@pytest.mark.parametrize("question, expected", [
    ("How many in 2104?", True), ("How many in 05/2104?", True), ("How many on 2104-05-09?", True),
    ("How many in April 2021?", False), ("How many for patient 21045?", False), ("How many?", False),
])
def test_mentions_years(question, expected):
    assert mentions_years(question, "select 1 where strftime('%y',x) = '2104'") is expected
    assert mentions_years(question, "select 1")


def test_questions_with_a_wrong_year_have_no_vote():
    sql = "select 1 where strftime('%y',x) = '2104'"
    replies = [reply("In April 2021?")] * 4 + [reply("In 2104?")]
    chosen = pick_question(replies, sql, no_embedding, random.Random(0))
    assert chosen["question"] == "In 2104?" and chosen["usable_questions"] == 1
    assert pick_question(replies[:4], sql, no_embedding, random.Random(0)) is None
