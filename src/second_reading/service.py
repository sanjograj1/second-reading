"""Questions, follow-ups, and the company's approved definitions."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from math import isclose
from pathlib import Path
from typing import Any

from .interpreters import Interpreter
from .readings import Interpretation, Reading, resolve
from .warehouse import BadQuery, Table, Warehouse, with_terms

SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (
  id TEXT PRIMARY KEY, text TEXT NOT NULL, interpretation TEXT NOT NULL, choices TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS definitions (
  term TEXT PRIMARY KEY, reading TEXT NOT NULL, saved_by TEXT NOT NULL, saved_at TEXT NOT NULL);
"""
TERM = re.compile(r"[a-z][a-z0-9_]{1,40}")


class NotFound(LookupError):
    pass


@dataclass(frozen=True)
class KnownAnswer:
    """A number the company already trusts. A definition must reproduce it before it can be saved."""
    name: str
    terms: tuple[str, ...]
    query: str
    expected: float


class SecondReading:
    def __init__(self, warehouse: Warehouse, interpreter: Interpreter, known: list[KnownAnswer], *, notes: str = "",
                 store: str | Path = ":memory:", tolerance: float = 0.005) -> None:
        self._warehouse, self._interpreter, self._known, self._notes = warehouse, interpreter, known, notes
        self._tolerance = tolerance
        self._lock = threading.RLock()
        self._db = sqlite3.connect(store, check_same_thread=False, isolation_level=None)
        self._db.executescript(SCHEMA)

    def ask(self, text: str) -> dict[str, Any]:
        saved = self._saved()
        schema = self._warehouse.schema()
        found = self._interpreter.interpret(text, f"{schema}\n{self._notes}", {k: r.sql for k, r in saved.items()})
        if found.cannot_answer:
            return {"status": "cannot_answer", "question": text, "reason": found.cannot_answer}
        tables = {t.lower() for t in re.findall(r"CREATE TABLE (\w+)", schema)}
        for term in found.terms:
            if not TERM.fullmatch(term.name) or term.name in tables:
                raise BadQuery(f"{term.name!r} can't be used as the name of a term")
        question = uuid.uuid4().hex
        with self._lock:
            self._db.execute("INSERT INTO questions VALUES (?,?,?,'{}')", (question, text, found.model_dump_json()))
        return self._answer(question)

    def choose(self, question: str, term: str, label: str, *, person: str, save: bool) -> dict[str, Any]:
        with self._lock:
            _, interpretation, choices = self._load(question)
            reading = next((r for t in interpretation.terms if t.name == term for r in t.readings if r.label == label), None)
            if not reading:
                raise NotFound(f"{term}: {label}")
            checks = self.check(term, reading)
            kept = save and all(c["passed"] for c in checks)
            if kept:
                self._db.execute("INSERT INTO definitions VALUES (?,?,?,?) ON CONFLICT (term) DO UPDATE SET "
                                 "reading=excluded.reading, saved_by=excluded.saved_by, saved_at=excluded.saved_at",
                                 (term, reading.model_dump_json(), person, datetime.now(UTC).isoformat(timespec="seconds")))
            choices[term] = reading.model_dump()
            self._db.execute("UPDATE questions SET choices=? WHERE id=?", (json.dumps(choices), question))
        return self._answer(question) | {"definition": {"term": term, "label": label, "saved": kept, "asked_to_save": save,
                                                        "checks": checks}}

    def check(self, term: str, reading: Reading) -> list[dict[str, Any]]:
        """Recompute every trusted number that uses this term, with the new meaning in place."""
        definitions = {k: r.sql for k, r in self._saved().items()} | {term: reading.sql}
        checks = []
        for known in self._known:
            if term not in known.terms or not set(known.terms) <= definitions.keys():
                continue
            try:
                table = self._warehouse.run(with_terms(known.query, {t: definitions[t] for t in known.terms}))
                actual = table.rows[0][0] if table.rows else None
            except BadQuery:
                actual = None
            passed = isinstance(actual, int | float) and isclose(actual, known.expected, rel_tol=self._tolerance)
            checks.append({"name": known.name, "expected": known.expected, "actual": actual, "passed": passed})
        return checks

    def definitions(self) -> list[dict[str, Any]]:
        rows = self._db.execute("SELECT * FROM definitions ORDER BY term").fetchall()
        return [{"term": t, **json.loads(r), "saved_by": by, "saved_at": at,
                 "checks": self.check(t, Reading.model_validate_json(r))} for t, r, by, at in rows]

    def forget(self, term: str) -> None:
        with self._lock:
            if not self._db.execute("DELETE FROM definitions WHERE term=?", (term,)).rowcount:
                raise NotFound(term)

    def _answer(self, question: str) -> dict[str, Any]:
        text, interpretation, choices = self._load(question)
        saved = self._saved()
        chosen = {k: Reading.model_validate(v) for k, v in choices.items()}
        o = resolve(self._warehouse, interpretation, saved | chosen, self._tolerance)
        body = {"id": question, "question": text, "skipped": list(o.skipped)}
        if o.ask:
            options = [{"label": p.reading.label, "meaning": p.reading.meaning, "results": [_table(t) for t in p.results]}
                       for p in o.options]
            return body | {"status": "asking", "term": o.ask.name, "options": options}
        used = {n: r for n, r in o.used.items() if re.search(rf"\b{n}\b", interpretation.query)}
        definitions = {n: r.sql for n, r in used.items()}
        sql = with_terms(interpretation.query, definitions)
        return body | {"status": "answered", "answer": _table(o.answer), "sql": sql,
                       "used": [{"term": n, "label": r.label, "meaning": r.meaning, "source": _source(n, chosen, saved)}
                                for n, r in used.items()],
                       "harmless": [{"term": t.name, "readings": [r.label for r in t.readings]} for t in o.harmless]}

    def _load(self, question: str) -> tuple[str, Interpretation, dict[str, Any]]:
        row = self._db.execute("SELECT text, interpretation, choices FROM questions WHERE id=?", (question,)).fetchone()
        if not row:
            raise NotFound(question)
        return row[0], Interpretation.model_validate_json(row[1]), json.loads(row[2])

    def _saved(self) -> dict[str, Reading]:
        return {t: Reading.model_validate_json(r) for t, r in self._db.execute("SELECT term, reading FROM definitions")}


def _source(term: str, chosen: Mapping[str, Reading], saved: Mapping[str, Reading]) -> str:
    return "chosen" if term in chosen else "saved" if term in saved else "same_either_way"


def _table(t: Table | None) -> dict[str, Any] | None:
    return t and {"columns": t.columns, "rows": t.rows}


