"""Convert Spider and EHRSQL source records into Validation Agent input records.

The input record format is defined in ``docs/DATA_CONTRACT.md`` section 1. These
functions never raise on a single bad record: a record that is not an object or
lacks keys still becomes an input record, with the missing fields left out, so
the integrity check can report ``MISSING_FIELD`` or ``INVALID_FIELD_TYPE``.
They raise only for file-level problems (unknown file name or split, a file that
is not a JSON list). The source record is deep-copied into ``original`` and never
modified.

Examples (run from the repository root):
    from pathlib import Path
    from agentic_pipeline.agents.validation import adapters

    records = adapters.load_spider(Path("data/splits/dev_eval.json"))
    records = adapters.load_ehrsql(Path("data/raw/ehrsql/dataset/ehrsql"), "valid")
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Literal

from common.datasets.ehrsql import _split_path

Role = Literal["train", "test"]
ROLES: tuple[str, ...] = ("train", "test")

# DATA_CONTRACT section 4.
SPIDER_FILE_ROLES: dict[str, Role] = {
    "train_spider.json": "train",
    "train_others.json": "train",
    "train_sft.json": "train",
    "dev.json": "test",
    "dev_eval.json": "test",
}
EHRSQL_SPLIT_ROLES: dict[str, Role] = {
    "train": "train",
    "valid": "test",
    "test": "test",
}


def spider_role(path: Path, role: str | None = None) -> Role:
    """Return the role of a Spider file, from its name or an explicit ``role``."""
    if role is not None:
        if role not in ROLES:
            raise ValueError(f"role must be one of {ROLES}, got {role!r}")
        return role  # type: ignore[return-value]
    try:
        return SPIDER_FILE_ROLES[path.name]
    except KeyError:
        known = ", ".join(sorted(SPIDER_FILE_ROLES))
        raise ValueError(
            f"Unknown Spider file name {path.name!r}; pass role='train' or role='test'. "
            f"Known file names: {known}"
        ) from None


def ehrsql_role(split: str) -> Role:
    """Return the role of an EHRSQL split (``train`` -> train; ``valid``, ``test`` -> test)."""
    try:
        return EHRSQL_SPLIT_ROLES[split]
    except KeyError:
        raise ValueError(f"Unknown EHRSQL split {split!r}; expected one of {sorted(EHRSQL_SPLIT_ROLES)}") from None


def normalize_ehrsql_sql(query: Any) -> Any:
    """Map EHRSQL "no SQL" markers (None, blank, ``"null"``) to None; keep anything else as is.

    Matches ``common/datasets/ehrsql.py``. A non-string value is returned unchanged so the
    integrity check can report its type.
    """
    if query is None:
        return None
    if isinstance(query, str) and (not query.strip() or query.strip().lower() == "null"):
        return None
    return query


def adapt_spider(records: list[Any], split: str, role: Role) -> list[dict[str, Any]]:
    """Convert Spider records (no IDs of their own) to input records.

    ``id`` is ``spider_<split>_<index>``; ``sql`` comes from ``query`` (Spider's
    own ``sql`` key is the parsed AST and stays only in ``original``).
    """
    output: list[dict[str, Any]] = []
    for index, source in enumerate(records):
        record: dict[str, Any] = {
            "id": f"spider_{split}_{index}",
            "is_impossible": False,
            "role": role,
            "source": "spider",
            "split": split,
        }
        if isinstance(source, dict):
            if "question" in source:
                record["question"] = source["question"]
            if "query" in source:
                record["sql"] = source["query"]
            if "db_id" in source:
                record["db_id"] = source["db_id"]
        record["original"] = copy.deepcopy(source)
        output.append(record)
    return output


def adapt_ehrsql(records: list[Any], split: str) -> list[dict[str, Any]]:
    """Convert EHRSQL MIMIC-III records to input records.

    ``id`` is ``ehrsql_<split>_<record id>``. A record without an ``id`` gets no
    ``id`` field (integrity reports it). A missing ``query`` key means no SQL,
    as in ``common/datasets/ehrsql.py``.
    """
    role = ehrsql_role(split)
    output: list[dict[str, Any]] = []
    for source in records:
        record: dict[str, Any] = {}
        if isinstance(source, dict):
            if "id" in source:
                record["id"] = f"ehrsql_{split}_{source['id']}"
            if "question" in source:
                record["question"] = source["question"]
            record["sql"] = normalize_ehrsql_sql(source.get("query"))
            if "db_id" in source:
                record["db_id"] = source["db_id"]
            if "is_impossible" in source:
                record["is_impossible"] = source["is_impossible"]
        record.update({"role": role, "source": "ehrsql", "split": split})
        record["original"] = copy.deepcopy(source)
        output.append(record)
    return output


def _read_json_list(path: Path) -> list[Any]:
    """Read a JSON file whose top level must be a list."""
    with path.open(encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, list):
        raise ValueError(f"Expected a JSON list of records in {path}, got {type(data).__name__}")
    return data


def load_spider(path: Path, role: str | None = None) -> list[dict[str, Any]]:
    """Load a Spider JSON list file as input records. The split name is the file stem."""
    resolved_role = spider_role(path, role)
    return adapt_spider(_read_json_list(path), split=path.stem, role=resolved_role)


def load_ehrsql(data_root: Path, split: str) -> list[dict[str, Any]]:
    """Load one EHRSQL split (official nested or flat Kaggle layout) as input records.

    Reads the JSON directly instead of ``load_ehrsql_split``, which raises on
    malformed records; the validator must report them instead.
    """
    ehrsql_role(split)  # Fail early on an unknown split.
    return adapt_ehrsql(_read_json_list(_split_path(data_root, split)), split)  # type: ignore[arg-type]
