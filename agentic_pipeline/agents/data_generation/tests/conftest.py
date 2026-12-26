"""Made-up database and training records for the E1 tests. No MIMIC-III data."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from agentic_pipeline.agents.data_generation.prompts import StylePool, load_settings


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "toy.sqlite"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE PATIENTS (ROW_ID INT, SUBJECT_ID INT, GENDER VARCHAR(5), DOD TIMESTAMP(0))")
    connection.execute("CREATE TABLE ADMISSIONS (ROW_ID INT, SUBJECT_ID INT, HADM_ID INT, INSURANCE VARCHAR(20))")
    connection.executemany("INSERT INTO PATIENTS VALUES (?, ?, ?, ?)", [(i, 100 + i, "f", None) for i in range(50)])
    connection.executemany("INSERT INTO ADMISSIONS VALUES (?, ?, ?, ?)", [(i, 100 + i, 900 + i, "o'toy") for i in range(3)])
    connection.commit()
    connection.close()
    return path


@pytest.fixture
def records() -> list[dict[str, str]]:
    """Five SQL patterns; the first has three records that differ only in the value."""
    same_pattern = [
        {"id": f"a{n}", "question": f"Toy question a{n}?",
         "query": f"select patients.gender from patients where patients.subject_id = {n}"} for n in range(3)
    ]
    others = [
        {"id": f"b{n}", "question": f"Toy question b{n}?", "query": f"select {name}(admissions.hadm_id) from admissions"}
        for n, name in enumerate(("count", "min", "max", "sum"))
    ]
    return same_pattern + others


@pytest.fixture
def styles(records: list[dict[str, str]]) -> StylePool:
    return StylePool(records)


@pytest.fixture
def settings() -> dict:
    return load_settings()
