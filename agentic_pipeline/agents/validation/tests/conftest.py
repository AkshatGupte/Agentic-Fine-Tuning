"""Shared fixtures: a tiny SQLite database in the analyzer's layout, built in tmp_path."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

TOY_DB_ID = "toy"


@pytest.fixture
def db_root(tmp_path: Path) -> Path:
    """Create ``<tmp>/databases/toy/toy.sqlite`` with one small table and return the root."""
    root = tmp_path / "databases"
    db_dir = root / TOY_DB_ID
    db_dir.mkdir(parents=True)
    with sqlite3.connect(db_dir / f"{TOY_DB_ID}.sqlite") as connection:
        connection.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL, age INTEGER)")
        connection.executemany(
            "INSERT INTO people (id, name, age) VALUES (?, ?, ?)",
            [(1, "Ana", 30), (2, "Ben", 41), (3, "Cleo", 25)],
        )
    return root
