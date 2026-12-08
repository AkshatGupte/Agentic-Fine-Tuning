"""Shared fixtures: tiny SQLite databases in the analyzer's layout, built in tmp_path."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

TOY_DB_ID = "toy"
EMPTY_DB_ID = "empty"


def make_toy_db(path: Path) -> Path:
    """Create a small ``people`` table at ``path`` (Ben and Dan tie on age 41)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL, age INTEGER)")
        connection.executemany(
            "INSERT INTO people (id, name, age) VALUES (?, ?, ?)",
            [(1, "Ana", 30), (2, "Ben", 41), (3, "Cleo", 25), (4, "Dan", 41)],
        )
    connection.close()
    return path


@pytest.fixture
def db_root(tmp_path: Path) -> Path:
    """``<tmp>/databases/toy/toy.sqlite`` (one table) and ``empty/empty.sqlite`` (no tables)."""
    root = tmp_path / "databases"
    make_toy_db(root / TOY_DB_ID / f"{TOY_DB_ID}.sqlite")
    empty = root / EMPTY_DB_ID / f"{EMPTY_DB_ID}.sqlite"
    empty.parent.mkdir(parents=True)
    sqlite3.connect(empty).close()
    return root
