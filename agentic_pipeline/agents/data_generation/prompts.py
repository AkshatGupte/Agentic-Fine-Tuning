"""Build the E1 prompts: SQL synthesis, question synthesis and round trip (docs/SPEC.md §3).

The prompt structure follows OmniSQL's ``data_synthesis`` (Li et al. 2025), written as our own
code and adapted to EHRSQL. No model is called here.

Prompts contain MIMIC-III values and training questions. They go only to the local model:
never print them in an AI chat or send them to an external API.

Each prompt has its own random generator, seeded with (seed, step, index), so prompt ``i`` is the
same however many prompts are built and wherever a stopped run resumes.

Example (from the repository root):
    settings = load_settings()
    styles = StylePool(load_store(DATA_ROOT, SFT_REPORT, SLICE_FILE))
    builder = SqlPromptBuilder(db_path, styles, settings)
    prompts = [builder.build(i) for i in range(200)]
"""

from __future__ import annotations

import random
import re
import sqlite3
from collections import defaultdict
from itertools import islice
from pathlib import Path
from typing import Any, Collection, Mapping, Sequence

import yaml

from agentic_pipeline.agents.validation.leakage import SqlKey, sql_keys
from common.sql.schema import get_schema
from finetuning.harness.ehrsql_retrieval import BM25Index

HERE = Path(__file__).resolve().parent
SETTINGS_FILE = HERE / "data_generation.yaml"
COLUMNS_FILE = HERE / "column_descriptions.yaml"

CONVENTIONS = """Follow these rules of the hospital's query style:
- Write everything in lowercase, except the strftime formats below. All text values in the database are lowercase.
- Write each column as table.column.
- Use current_time for "now". Example: datetime(admissions.admittime) >= datetime(current_time,'-1 year')
- For parts of a time, use only the strftime formats '%Y' (4-digit year), '%m', '%d' and '%J' (day number).
- The format and the value must have the same parts:
  a year: strftime('%Y',admissions.admittime) = '2104'
  a month such as 05/2104: strftime('%Y-%m',admissions.admittime) = '2104-05'
  a day: strftime('%Y-%m-%d',admissions.admittime) = '2104-05-09'
- "Since 2104" is strftime('%Y',...) >= '2104' and "until 2104" is strftime('%Y',...) <= '2104'.
- "Last month" is datetime(...,'start of month') = datetime(current_time,'start of month','-1 month'). Use 'start of year' or 'start of day' in the same way.
- subject_id is a patient, hadm_id is a hospital stay, icustay_id is an ICU stay.
- To go from a patient to events, use nested subqueries on hadm_id or icustay_id.
- A stay with no end time (dischtime or outtime is null) is still going on.
- Look up names of diagnoses, procedures, lab tests and items in the d_ tables.
- Use only tables and columns that are listed in the schema.
- "The top N" includes ties: rank with dense_rank() over (order by count(*) desc) in a subquery and keep ranks <= N. Do not use limit for it.
- Use subqueries. Do not use WITH."""

DIFFICULTIES: dict[str, str] = {
    "Simple": """- Reads one table.
- Has one or two conditions, or one aggregate such as count, min, max or avg.""",
    "Moderate": """- Uses one or two nested subqueries, for example from a patient to hospital stays to events.
- May look up a name in a d_ table.
- May use order by with limit 1 to find the first or last event.""",
    "Complex": """- Uses three or more nested subqueries, or a join with subqueries.
- Limits events to a period, such as a given month or the time since some months ago.
- May compare two values, or compute a difference in time or amount.""",
    "Highly Complex": """- Combines two derived tables, for example events that happened after another event.
- May group and rank results, for example with dense_rank() to find the most frequent ones.
- Uses several conditions on time, stay or event type.""",
}

SQL_ANSWER = "**Answer**\nWrite only the query, in one ```sql code block, without an explanation."

# Six of OmniSQL's nine styles (SPEC §3, step 4).
QUESTION_STYLES: dict[str, str] = {
    "Formal": "Uses standard grammar and a neutral, professional tone.",
    "Colloquial": "Uses everyday, informal words, as one colleague asking another.",
    "Imperative": "Is a request or an instruction, not a question.",
    "Interrogative": "Is a direct question that starts with a question word or a verb.",
    "Descriptive": "States what the person wants to know in one full sentence.",
    "Concise": "Is as short as possible while keeping every condition.",
}


def load_settings(path: Path = SETTINGS_FILE) -> dict[str, Any]:
    """Load the settings and stop on a missing or out-of-range prompt setting."""
    settings = yaml.safe_load(path.read_text(encoding="utf-8"))
    prompts = settings["prompts"]
    minimums = {"style_examples": 1, "round_trip_examples": 1, "sample_rows": 0, "row_pool_per_table": 1, "max_functions": 0, "column_count": 1}
    for name, minimum in minimums.items():
        if not isinstance(prompts.get(name), int) or prompts[name] < minimum:
            raise ValueError(f"prompts.{name} must be a whole number of at least {minimum}.")
    years = prompts.get("years")
    if not (isinstance(years, list) and len(years) == 2 and all(isinstance(y, int) for y in years) and years[0] <= years[1]):
        raise ValueError("prompts.years must be [first year, last year].")
    if len(settings["functions"]) < prompts["max_functions"]:
        raise ValueError("prompts.max_functions is larger than the function list.")
    return settings


def load_column_descriptions(path: Path = COLUMNS_FILE) -> dict[str, dict[str, str]]:
    """Load ``{table: {column: meaning}}``, all names in lowercase."""
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _connect(db_path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True)


def table_columns(db_path: Path) -> dict[str, list[str]]:
    """Return ``{table: [columns]}`` in lowercase, in the database's order."""
    connection = _connect(db_path)
    try:
        names = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY rowid")]
        return {name.lower(): [row[1].lower() for row in connection.execute(f'PRAGMA table_info("{name}")')]
                for name in names}
    finally:
        connection.close()


def rng_for(seed: int, step: str, index: int | str) -> random.Random:
    """Return the random generator of one prompt."""
    return random.Random(f"{seed}:{step}:{index}")


def _literal(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    return str(value)


def sample_rows(db_path: Path, per_table: int, seed: int) -> dict[str, list[str]]:
    """Draw rows across each table and return them as ``INSERT`` statements per table.

    OmniSQL always takes a table's first two rows; here the positions are random but seeded.
    """
    pool: dict[str, list[str]] = {}
    connection = _connect(db_path)
    try:
        for table, columns in table_columns(db_path).items():
            count = connection.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
            positions = sorted(rng_for(seed, "rows", table).sample(range(count), min(per_table, count)))
            pool[table] = []
            for position in positions:
                row = connection.execute(f'SELECT * FROM "{table}" ORDER BY rowid LIMIT 1 OFFSET ?', (position,)).fetchone()
                values = ", ".join(map(_literal, row))
                pool[table].append(f"insert into {table} ({', '.join(columns)}) values ({values});")
    finally:
        connection.close()
    return pool


class StylePool:
    """Training records grouped by masked SQL pattern, to draw varied style examples from.

    Pass the 8,459 records of ``ehrsql_retrieval.load_store``, which already leaves out the
    held-out slice and refuses any split other than ``train``.
    """

    def __init__(self, records: Sequence[Mapping[str, Any]]) -> None:
        groups: dict[Any, list[Mapping[str, Any]]] = defaultdict(list)
        for record in records:
            groups[sql_keys(record["query"])[1]].append(record)
        self._groups = list(groups.values())
        self._pattern_of = {record["id"]: pattern for pattern, group in groups.items() for record in group}
        self._index = BM25Index(records)
        self.patterns = frozenset(groups)

    def draw(self, rng: random.Random, count: int, exclude_ids: Collection[str] = ()) -> list[Mapping[str, Any]]:
        """Draw ``count`` records with different patterns, never one of ``exclude_ids``.

        Every pattern is equally likely, so rare patterns are shown as often as common ones.
        """
        excluded = set(exclude_ids)
        chosen: list[Mapping[str, Any]] = []
        for group in rng.sample(self._groups, len(self._groups)):
            if len(chosen) == count:
                break
            allowed = [record for record in group if record["id"] not in excluded]
            if allowed:
                chosen.append(rng.choice(allowed))
        if len(chosen) < count:
            raise ValueError(f"Only {len(chosen)} different patterns are available, {count} needed.")
        return chosen

    def closest(
        self, question: str, count: int, exclude_id: str | None = None, hidden_pattern: SqlKey | None = None
    ) -> list[Mapping[str, Any]]:
        """Return the ``count`` records with the most similar questions (BM25, as in Prompt C).

        Leaves out ``exclude_id`` and every record with ``hidden_pattern``.
        """
        ranked = self._index.top_k(question, len(self._index.records))
        allowed = (record for record in ranked
                   if record["id"] != exclude_id and self._pattern_of[record["id"]] != hidden_pattern)
        return list(islice(allowed, count))


def standard_formats(sql: str) -> str:
    """Return EHRSQL's SQL with SQLite's own time formats, for showing it to the model.

    EHRSQL writes '%y' for a 4-digit year and '%j' for a day number and rewrites them before running.
    A model reads '%y' as a 2-digit year ('2104' became "April 2021"). ``tidy_sql`` turns the
    model's '%Y' and '%J' back into EHRSQL's form.
    """
    return sql.replace("%y", "%Y").replace("%j", "%J")


def _sql_block(sql: str) -> str:
    return f"```sql\n{standard_formats(sql).strip()}\n```"


def _column_rule(count: int) -> str:
    return f"The final result must have exactly {count} column{'' if count == 1 else 's'}."


def _pairs_text(records: Sequence[Mapping[str, Any]]) -> str:
    return "\n\n".join(f"Question: {record['question']}\n{_sql_block(record['query'])}" for record in records)


class SqlPromptBuilder:
    """Step 1: build the prompts that ask the model to invent one SQL query each."""

    def __init__(self, db_path: Path, styles: StylePool, settings: Mapping[str, Any]) -> None:
        self.schema = get_schema(db_path)
        self.first_year, self.last_year = settings["prompts"]["years"]
        self.styles = styles
        self.seed = settings["seed"]
        self.options = settings["prompts"]
        self.functions = settings["functions"]
        rows = sample_rows(db_path, self.options["row_pool_per_table"], self.seed)
        self.rows = [row for table_rows in rows.values() for row in table_rows]

    def build(self, index: int) -> dict[str, Any]:
        """Return prompt number ``index`` with the choices that were made for it."""
        rng = rng_for(self.seed, "sql", index)
        difficulty = rng.choice(list(DIFFICULTIES))
        rows = rng.sample(self.rows, min(self.options["sample_rows"], len(self.rows)))
        functions = rng.sample(self.functions, rng.randint(0, self.options["max_functions"]))
        examples = self.styles.draw(rng, self.options["style_examples"])
        column_count = self.options["column_count"]
        year = rng.randint(self.first_year, self.last_year)

        parts = [
            "**Task**\nWrite one new, executable SQLite query for the hospital database below.",
            f"**Database Schema**\n{self.schema}",
            f"**Query Style**\n{CONVENTIONS}",
            "**Style Examples**\nThese show the style only. Write a query that asks for something different.\n\n"
            + "\n\n".join(_sql_block(record["query"]) for record in examples),
        ]
        if rows:
            parts.append("**Sample Rows**\nThese are real rows. Values in your conditions must come from here or "
                         "from the style examples; do not invent names or IDs.\n\n" + "\n".join(rows))
        if functions:
            parts.append("**SQL Functions**\nYou may use one or more of these functions if they fit.\n"
                         + "\n".join(f"- {function}" for function in functions))
        parts += [
            f"**Difficulty**\nThe query must be {difficulty}:\n{DIFFICULTIES[difficulty]}",
            "**Requirements**\n"
            f"1. {_column_rule(column_count)} This is the most important rule. For a ranking, return only the "
            "name and keep counts and ranks inside a subquery.\n"
            f"2. The query must find something, so use few conditions. All data is from {self.first_year} to "
            f"{self.last_year}. If the query needs a year, use {year}.\n"
            "3. Answer a question that hospital staff would really ask.\n"
            "4. The query must be a single select statement.",
            SQL_ANSWER,
        ]
        return {
            "index": index,
            "prompt": "\n\n".join(parts),
            "difficulty": difficulty,
            "column_count": column_count,
            "year": year,
            "functions": [function.split("(")[0] for function in functions],
            "example_ids": [record["id"] for record in examples],
        }


def build_repair_prompt(item: Mapping[str, Any], sql: str, problem: str) -> dict[str, Any]:
    """Repair try (SPEC §10): the item's SQL prompt again, with the failed query and what went wrong."""
    prompt = "\n\n".join([
        item["prompt"].removesuffix(SQL_ANSWER).rstrip(),
        f"**Previous Query**\nThis query was written for the task above, but it failed.\n\n{_sql_block(sql)}",
        f"**Problem**\n{problem}",
        "**Repair**\nWrite a corrected query that solves this problem and still meets the difficulty and every "
        "requirement above.",
        SQL_ANSWER,
    ])
    return {**item, "prompt": prompt}


def used_columns(sql: str, descriptions: Mapping[str, Mapping[str, str]]) -> dict[str, str]:
    """Return ``{table.column: meaning}`` for the columns of the tables named in the SQL."""
    words = set(re.findall(r"\w+", re.sub(r"'(?:[^']|'')*'", " ", sql.lower())))
    return {
        f"{table}.{column}": meaning
        for table, columns in descriptions.items() if table in words
        for column, meaning in columns.items() if column in words
    }


def build_question_prompt(
    sql: str, index: int, styles: StylePool, descriptions: Mapping[str, Mapping[str, str]], settings: Mapping[str, Any]
) -> dict[str, Any]:
    """Step 4: build the prompt that asks the model for the question a query answers."""
    rng = rng_for(settings["seed"], "question", index)
    style = rng.choice(list(QUESTION_STYLES))
    examples = styles.draw(rng, settings["prompts"]["style_examples"])
    columns = "\n".join(f"- {name}: {meaning}" for name, meaning in used_columns(sql, descriptions).items())
    prompt = "\n\n".join([
        "**Task**\nWrite the question that the SQL query below answers, as hospital staff would ask it.",
        f"**SQL Query**\n{_sql_block(sql)}",
        f"**Column Meanings**\n{columns or '- none'}",
        f"**Question Style**\n{style}: {QUESTION_STYLES[style]}",
        "**Example Questions**\nThese show the usual wording. They belong to other queries.\n"
        + "\n".join(f"- {record['question']}" for record in examples),
        "**Rules**\n"
        "1. Say clearly what the query returns.\n"
        "2. Include every condition, with its exact value, and any ordering or limit that changes the answer.\n"
        "3. Say periods the way people do. Example: datetime(current_time,'-2 month') is \"2 months ago\". "
        "Copy years exactly as they are in the query: 2104 is the year 2104.\n"
        "4. Do not mention SQL, table names or column names.\n"
        "5. Write one question only.",
        "**Output Format**\nFirst explain the query, then write the question:\n\n"
        "[EXPLANATION-START]\n(what the query does)\n[EXPLANATION-END]\n\n"
        "[QUESTION-START]\n(the question)\n[QUESTION-END]",
    ])
    return {"index": index, "prompt": prompt, "style": style, "example_ids": [record["id"] for record in examples]}


def build_round_trip_prompt(
    question: str, index: int, schema: str, styles: StylePool, settings: Mapping[str, Any],
    exclude_id: str | None = None, hidden_pattern: SqlKey | None = None,
) -> dict[str, Any]:
    """Step 5: build the prompt that turns a question back into SQL. The original SQL is not an input.

    The examples are the training pairs with the most similar questions. When the check is tested on
    a training pair, ``exclude_id`` keeps that pair out, and ``hidden_pattern`` keeps out every pair
    with its SQL pattern, which is the situation of a generated query with a new pattern.
    """
    examples = styles.closest(question, settings["prompts"]["round_trip_examples"], exclude_id, hidden_pattern)
    prompt = "\n\n".join([
        "**Task**\nWrite one SQLite query that answers the question about the hospital database below.",
        f"**Database Schema**\n{schema}",
        f"**Query Style**\n{CONVENTIONS}",
        f"**Examples**\nThese questions are similar, but each may differ in an important detail.\n\n{_pairs_text(examples)}",
        f"**Question**\n{question}",
        f"**Requirements**\n{_column_rule(settings['prompts']['column_count'])} "
        "Leave out counts, ranks and other helper columns unless the question asks for them.",
        "**Answer**\nPut the final query in one ```sql code block.",
    ])
    return {"index": index, "prompt": prompt, "example_ids": [record["id"] for record in examples]}
