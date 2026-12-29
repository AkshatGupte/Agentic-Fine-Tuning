"""Read the model's questions and keep the most typical one per query (docs/SPEC.md §3, step 4).

As in OmniSQL: with three or more usable questions, keep the one whose embedding is closest to all
others; with two, pick one at random (seeded); with one, keep it. The embedding model is passed in
as a function, so this file needs no model.

A typical question can still describe its SQL wrongly; the round-trip check looks for that.

Example:
    chosen = pick_question(replies, sql, embed, rng_for(seed, "pick", index))
"""

from __future__ import annotations

import math
import random
import re
from typing import Any, Callable, Sequence

Embed = Callable[[list[str]], Sequence[Sequence[float]]]

_EXPLANATION = re.compile(r"\[EXPLANATION-START\](.*?)\[EXPLANATION-END\]", re.DOTALL)
_QUESTION = re.compile(r"\[QUESTION-START\](.*?)\[QUESTION-END\]", re.DOTALL)
_PLACEHOLDERS = {"(what the query does)", "(the question)"}  # Text of the prompt's output format.


def _field(pattern: re.Pattern[str], reply: str) -> str | None:
    """Return one tagged field on a single line, or None if missing, empty or a copied placeholder."""
    match = pattern.search(reply)
    text = " ".join(match.group(1).split()) if match else ""
    return text if text and text not in _PLACEHOLDERS else None


def parse_reply(reply: str) -> dict[str, str] | None:
    """Return the question and explanation, or None if either is unusable."""
    explanation, question = _field(_EXPLANATION, reply), _field(_QUESTION, reply)
    if explanation is None or question is None:
        return None
    return {"question": question, "explanation": explanation}


def sql_years(sql: str) -> set[str]:
    """Return the years in the SQL's quoted dates, such as '2104', '2104-05' or '2104-05-09'."""
    return set(re.findall(r"'(\d{4})(?:-\d{2})*(?: [\d:]+)?'", sql))


def mentions_years(question: str, sql: str) -> bool:
    """Return whether the question names every year of the SQL."""
    return sql_years(sql) <= set(re.findall(r"(?<!\d)\d{4}(?!\d)", question))


def _cosine_distance(a: Sequence[float], b: Sequence[float]) -> float:
    norms = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return 1.0 - sum(x * y for x, y in zip(a, b, strict=True)) / norms if norms else 1.0


def most_typical(vectors: Sequence[Sequence[float]]) -> int:
    """Return the position with the smallest total cosine distance to the others; ties go to the first."""
    totals = [math.fsum(_cosine_distance(a, b) for b in vectors) for a in vectors]
    return totals.index(min(totals))


def pick_question(replies: Sequence[str], sql: str, embed: Embed, rng: random.Random) -> dict[str, Any] | None:
    """Return the chosen question, its explanation and the number of usable replies, or None.

    A reply is usable if it is well formed and names every year of the SQL.
    """
    parsed_replies = [parsed for parsed in map(parse_reply, replies) if parsed is not None]
    usable = [parsed for parsed in parsed_replies if mentions_years(parsed["question"], sql)]
    if not usable:
        return None
    if len(usable) <= 2:
        chosen = rng.choice(usable)
    else:
        vectors = embed([parsed["question"] for parsed in usable])
        if len(vectors) != len(usable):
            raise ValueError(f"The embedding function returned {len(vectors)} vectors for {len(usable)} questions.")
        chosen = usable[most_typical(vectors)]
    return {**chosen, "usable_questions": len(usable)}
