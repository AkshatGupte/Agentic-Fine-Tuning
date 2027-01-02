"""Tests for run_noise.py and score_confidence.py: toy data, a fake scorer, no GPU."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from agentic_pipeline.agents.validation import noise, run_noise, score_confidence
from agentic_pipeline.agents.validation.tests.conftest import TOY_DB_ID

QUERIES = [
    ("How old is Ana?", "SELECT age FROM people WHERE name = 'Ana'"),
    ("How old is Ben?", "SELECT age FROM people WHERE name = 'Ben'"),
    ("Who is older than 40 with id above 2?", "SELECT name FROM people WHERE age > 40 AND id > 2"),
    ("What is the highest age?", "SELECT max(age) FROM people"),
    ("How many different ages are there?", "SELECT count(DISTINCT age) FROM people"),
    ("List all names.", "SELECT name FROM people"),
    ("Who is younger than 26?", "SELECT name FROM people WHERE age < 26"),
    ("How many people are there?", "SELECT count(*) FROM people"),
]


def toy_sources() -> dict[str, list[dict]]:
    return {"spider": [{"id": f"spider_toy_{i}", "question": question, "sql": sql, "db_id": TOY_DB_ID}
                       for i, (question, sql) in enumerate(QUERIES)]}


def fake_agent(pairs, db_root, run_dir):
    return [{"status": "rejected" if "#unknown" in pair["id"] else "accepted", "codes": []} for pair in pairs]


def fake_scorer(prompts, answers):
    return [(-float(len(answer)), len(answer)) for answer in answers]


@pytest.fixture
def run_dir(tmp_path: Path, db_root: Path) -> Path:
    out = tmp_path / "noise"
    run_noise.prepare(out, toy_sources(), {"spider": db_root}, base=6, calibration=2, review=3)
    return out


def test_prepare_writes_the_same_pairs_every_time(run_dir, tmp_path, db_root):
    plan = run_noise.prepare(tmp_path / "again", toy_sources(), {"spider": db_root}, base=6, calibration=2, review=3)
    assert plan == json.loads((run_dir / "plan.json").read_text())
    pairs = run_noise.read_lines(run_dir / "pairs.jsonl")
    assert len({pair["id"] for pair in pairs}) == len(pairs)
    assert sum(pair["error"] == "clean" for pair in pairs) == 6
    clean = {pair["base_id"]: pair for pair in pairs if pair["error"] == "clean"}
    assert not clean.keys() & {pair["base_id"] for pair in pairs if pair["error"] == "calibration"}
    for pair in pairs:
        if pair["error"] in noise.SQL_ERRORS:
            assert pair["question"] == clean[pair["base_id"]]["question"] and pair["sql"] != clean[pair["base_id"]]["sql"]
        if pair["error"] in noise.GROUPS["pairing"]:
            assert pair["question"] != clean[pair["base_id"]]["question"] and pair["sql"] == clean[pair["base_id"]]["sql"]
    with (run_dir / "review.csv").open(encoding="utf-8", newline="") as file:
        assert len(list(csv.reader(file))) == 4


def test_prepare_never_overwrites(run_dir, db_root):
    with pytest.raises(FileExistsError):
        run_noise.prepare(run_dir, toy_sources(), {"spider": db_root}, base=6, calibration=2)


def test_pairs_that_do_not_run_can_still_be_drawn(db_root):
    record = {"id": "x", "question": "q", "sql": "SELECT nothing FROM people", "db_id": TOY_DB_ID}
    drawn, skipped = run_noise.draw_pairs("spider", [record], db_root, 1)
    assert (len(drawn), skipped) == (1, 0)


def test_wrong_question_needs_another_answer(db_root):
    records = [{"id": str(i), "question": question, "sql": sql, "db_id": TOY_DB_ID} for i, (question, sql) in enumerate([
        ("What age does Ben have?", "SELECT age FROM people WHERE name = 'Ben'"),
        ("What age does Dan have?", "SELECT age FROM people WHERE name = 'Dan'"),  # same answer: 41
        ("What age does Cleo have?", "SELECT age FROM people WHERE name = 'Cleo'"),
    ])]
    questions = run_noise.WrongQuestions("spider", records, db_root)
    pair = {"base_id": "0", "db_id": TOY_DB_ID, "question": records[0]["question"], "sql": records[0]["sql"]}
    assert questions.similar(pair)["question"] == "What age does Cleo have?"
    assert questions.random(pair, run_noise.random.Random(0))["question"] == "What age does Cleo have?"


def test_filter_and_report(run_dir, db_root):
    run_noise.run_filters(run_dir, {"spider": db_root}, agent=fake_agent)
    result = run_noise.report(run_dir)
    numbers = result["sets"]["spider"]
    assert result["confidence"] is None
    assert result["cost"]["spider"]["agent_stops_clean"] == {"reformatted": 0, "as_written": 0, "different_status": 0}
    assert numbers["false_alarms"]["execution"]["stopped"] == 0
    for error in noise.GROUPS["structure"]:
        assert numbers["caught_by_error"][error]["execution"]["percent"] == 100.0
    assert numbers["caught_by_error"]["broken_syntax"]["validation_agent"]["stopped"] == 0
    assert numbers["caught_by_group"]["pairing"]["execution"]["stopped"] == 0
    assert numbers["wrong_share_left_percent"]["none"] == {"10%": 10.0, "20%": 20.0, "40%": 40.0}
    test = numbers["agent_vs_execution"]["structure"]
    assert test["agent_only"] == 0 and test["execution_only"] == 6
    assert run_noise.summary_lines(result)
    text = json.dumps(result)
    assert not any(question in text or sql in text for question, sql in QUERIES)


def test_report_with_confidence_and_resume(run_dir, db_root):
    roots = {"spider": db_root}
    run_noise.run_filters(run_dir, roots, agent=fake_agent)
    total = len(run_noise.read_lines(run_dir / "pairs.jsonl"))
    assert score_confidence.score(run_dir, roots, fake_scorer, batch_size=3, limit=4)["scored"] == 4
    with (run_dir / "confidence.jsonl").open("a") as file:
        file.write('{"id": "cut off')
    assert score_confidence.score(run_dir, roots, fake_scorer, batch_size=3)["scored"] == total - 4
    assert len(run_noise.read_lines(run_dir / "confidence.jsonl")) == total
    sha = json.loads((run_dir / "plan.json").read_text())["pairs_sha256"]
    (run_dir / "confidence.json").write_text(json.dumps({"pairs_sha256": sha}))
    result = run_noise.report(run_dir)
    assert "confidence" in result["sets"]["spider"]["false_alarms"]
    (run_dir / "confidence.json").write_text(json.dumps({"pairs_sha256": "other"}))
    with pytest.raises(ValueError, match="other pairs"):
        run_noise.report(run_dir)


def test_prompt_belongs_to_the_benchmark():
    pair = {"set": "ehrsql", "question": "How many?"}
    assert "ABSTAIN" in score_confidence.build_prompt(pair, "CREATE TABLE a (b)")
    assert "ABSTAIN" not in score_confidence.build_prompt({**pair, "set": "spider"}, "CREATE TABLE a (b)")


def test_statistics():
    assert run_noise.wilson(0, 0) is None
    assert run_noise.wilson(50, 100) == [40.4, 59.6]
    assert run_noise.mcnemar_two_sided(0, 0) == 1.0
    assert run_noise.mcnemar_two_sided(5, 0) == pytest.approx(0.0625)
    assert run_noise.mcnemar_two_sided(3, 3) == 1.0
    scores = [float(value) for value in range(200)]
    assert sum(score < run_noise.confidence_cutoff(scores) for score in scores) == 10


def test_real_agent_on_toy_pairs(run_dir, db_root):
    run_noise.run_filters(run_dir, {"spider": db_root})
    numbers = run_noise.report(run_dir)["sets"]["spider"]
    for error in noise.GROUPS["structure"]:
        assert numbers["caught_by_error"][error]["validation_agent"]["percent"] == 100.0


def test_database_can_be_nested_or_flat_but_not_missing(db_root, tmp_path):
    nested = db_root / TOY_DB_ID / f"{TOY_DB_ID}.sqlite"
    assert run_noise.database_path(db_root, TOY_DB_ID) == nested
    flat = tmp_path / f"{TOY_DB_ID}.sqlite"
    flat.write_bytes(nested.read_bytes())
    assert run_noise.database_path(tmp_path, TOY_DB_ID) == flat
    with pytest.raises(FileNotFoundError):
        run_noise.database_path(tmp_path, "other")
