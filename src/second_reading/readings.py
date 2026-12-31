"""Decides whether an unclear question needs a follow-up.

Every meaning of every unclear term is run. If all of them give the same answer, the ambiguity is harmless
and nobody is asked. If not, we ask about the one term that changes the answer most often.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import product
from math import isclose, prod

from pydantic import BaseModel, Field

from .warehouse import BadQuery, Table, Warehouse, with_terms

MAX_COMBINATIONS = 24


class Reading(BaseModel):
    label: str = Field(description="A few plain words, such as 'Paid in the last 30 days'")
    meaning: str = Field(description="One plain sentence that says who or what is counted")
    sql: str = Field(description="A SELECT that defines the term. Every reading of a term returns the same columns")


class Term(BaseModel):
    name: str = Field(description="Singular snake_case, such as active_customer")
    readings: list[Reading]


class Interpretation(BaseModel):
    """What a model returns for a question."""
    query: str = Field(description="One SELECT that answers the question, using each term as a table. Empty if unanswerable")
    terms: list[Term] = Field(description="Only the terms with more than one reasonable meaning")
    cannot_answer: str = Field(description="What data is missing, in one plain sentence. Empty if the question can be answered")


@dataclass(frozen=True)
class Option:
    reading: Reading
    results: tuple[Table, ...]


@dataclass(frozen=True)
class Outcome:
    """Either an answer, or the one term to ask about."""
    answer: Table | None
    used: dict[str, Reading]
    harmless: tuple[Term, ...] = ()
    ask: Term | None = None
    options: tuple[Option, ...] = ()
    skipped: tuple[str, ...] = ()


def same(a: Table, b: Table, tolerance: float) -> bool:
    """Compare what a person would read: row order and column names don't matter, tiny differences don't either."""
    if len(a.rows) != len(b.rows) or len(a.columns) != len(b.columns):
        return False
    return all(_same_value(x, y, tolerance) for r, s in zip(_ordered(a), _ordered(b), strict=True)
               for x, y in zip(r, s, strict=True))


def _ordered(t: Table) -> list[tuple]:
    """Sort by the text in each row first, so that rows still line up when their numbers differ slightly."""
    return sorted(t.rows, key=lambda row: ([str(v) for v in row if not isinstance(v, int | float)],
                                           [v for v in row if isinstance(v, int | float)]))


def _same_value(x: object, y: object, tolerance: float) -> bool:
    if isinstance(x, int | float) and isinstance(y, int | float):
        return isclose(x, y, rel_tol=tolerance)
    return x == y


def resolve(warehouse: Warehouse, interpretation: Interpretation, settled: Mapping[str, Reading],
            tolerance: float) -> Outcome:
    skipped: list[str] = []
    open_terms = [_runnable(warehouse, t, skipped) for t in interpretation.terms if t.name not in settled]
    if prod(len(t.readings) for t in open_terms) > MAX_COMBINATIONS:
        raise BadQuery("The question has too many unclear parts. Try asking about one thing at a time")
    combinations = list(product(*(range(len(t.readings)) for t in open_terms)))
    fixed = {name: r.sql for name, r in settled.items()}
    results = {c: warehouse.run(with_terms(interpretation.query, fixed | {
        t.name: t.readings[i].sql for t, i in zip(open_terms, c, strict=True)})) for c in combinations}

    changes = [_changes(results, position, tolerance) for position in range(len(open_terms))]
    if not any(changes):
        first = combinations[0]
        used = dict(settled) | {t.name: t.readings[0] for t in open_terms}
        return Outcome(results[first], used, tuple(t for t in open_terms if len(t.readings) > 1), skipped=tuple(skipped))
    position = changes.index(max(changes))
    term = open_terms[position]
    options = tuple(Option(r, _distinct([results[c] for c in combinations if c[position] == i], tolerance))
                    for i, r in enumerate(term.readings))
    return Outcome(None, dict(settled), ask=term, options=options, skipped=tuple(skipped))


def _runnable(warehouse: Warehouse, term: Term, skipped: list[str]) -> Term:
    """Drop readings that fail or return other columns than the first one, and say so."""
    kept: list[Reading] = []
    columns = None
    for reading in term.readings:
        try:
            found = warehouse.run(f"SELECT * FROM ({reading.sql.strip().rstrip(';')}\n) LIMIT 0").columns
            if columns not in (None, found):
                raise BadQuery("different columns")
        except BadQuery:
            skipped.append(reading.label)
            continue
        columns = found
        kept.append(reading)
    if not kept:
        raise BadQuery(f"No meaning of {term.name.replace('_', ' ')} could be checked")
    return Term(name=term.name, readings=kept)


def _changes(results: Mapping[tuple[int, ...], Table], position: int, tolerance: float) -> float:
    """How often the answer changes when only this term's meaning changes."""
    pairs = [(results[a], results[b]) for a in results for b in results
             if a[position] < b[position] and a[:position] == b[:position] and a[position + 1:] == b[position + 1:]]
    return sum(not same(x, y, tolerance) for x, y in pairs) / len(pairs) if pairs else 0.0


def _distinct(tables: Sequence[Table], tolerance: float) -> tuple[Table, ...]:
    found: list[Table] = []
    for t in tables:
        if not any(same(t, f, tolerance) for f in found):
            found.append(t)
    return tuple(found)
