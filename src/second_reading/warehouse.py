"""Runs SQL written by a model, safely: read-only, one statement, with time and row limits."""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
MAX_ROWS, MAX_SECONDS = 200, 3.0


class BadQuery(ValueError):
    pass


@dataclass(frozen=True)
class Table:
    columns: tuple[str, ...]
    rows: tuple[tuple[Any, ...], ...]


def with_terms(query: str, definitions: Mapping[str, str]) -> str:
    """Make each business term available to the query as if it were a table."""
    if not definitions:
        return query
    parts = ", ".join(f'"{term}" AS ({sql.strip().rstrip(";")}\n)' for term, sql in definitions.items())
    return f"WITH {parts} SELECT * FROM ({query.strip().rstrip(';')}\n)"


class Warehouse:
    def __init__(self, path: Path) -> None:
        self._uri = f"{path.resolve().as_uri()}?mode=ro"

    def run(self, sql: str) -> Table:
        db = sqlite3.connect(self._uri, uri=True)
        deadline = time.monotonic() + MAX_SECONDS
        try:
            db.set_authorizer(_authorize)
            db.set_progress_handler(lambda: time.monotonic() > deadline, 10_000)
            cursor = db.execute(sql)
            if cursor.description is None:
                raise BadQuery("The query returned nothing to read")
            rows = cursor.fetchmany(MAX_ROWS + 1)
        except (sqlite3.Error, sqlite3.Warning) as e:
            raise BadQuery(str(e)) from e
        finally:
            db.close()
        if len(rows) > MAX_ROWS:
            raise BadQuery(f"The answer has more than {MAX_ROWS} rows")
        return Table(tuple(d[0] for d in cursor.description), tuple(rows))

    def schema(self) -> str:
        db = sqlite3.connect(self._uri, uri=True)
        try:
            return "\n".join(r[0] for r in db.execute("SELECT sql FROM sqlite_master WHERE type='table' ORDER BY name"))
        finally:
            db.close()


def _authorize(action: int, first: str | None, second: str | None, *_: Any) -> int:
    if action not in ALLOWED or (action == sqlite3.SQLITE_FUNCTION and second == "load_extension"):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK
