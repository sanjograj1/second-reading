"""Turns a question into an Interpretation, with Claude or with saved answers."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Protocol

import anthropic
from pydantic import ValidationError

from .readings import Interpretation

SAVED = Path(__file__).with_name("saved_answers.json")
MODEL = "claude-opus-5-6"
INSTRUCTIONS = """You turn questions about a company's data into SQLite.

Some words in a question have more than one reasonable business meaning. "Active customer" could mean someone who has not
cancelled, or someone who paid this month. Do not pick one. List each such word as a term with two to four readings that
people in the company could really mean, and write the query so that it uses the term as a table.

Do not list a term when the schema leaves only one sensible meaning. Use an approved definition by its name, as a table
with the columns shown, and do not list readings for it.

Give answer columns short plain names. Round money to cents. If the data cannot answer the question, say what is missing."""


class InterpretationFailed(RuntimeError):
    pass


class Interpreter(Protocol):
    def interpret(self, question: str, schema: str, definitions: dict[str, str]) -> Interpretation: ...


class ClaudeInterpreter:
    def __init__(self, client: anthropic.Anthropic | None = None, model: str = MODEL) -> None:
        self._client = client or anthropic.Anthropic()
        self._model = model

    def interpret(self, question: str, schema: str, definitions: dict[str, str]) -> Interpretation:
        approved = "\n".join(f"{name}: {sql}" for name, sql in sorted(definitions.items())) or "None yet"
        context = f"<schema>\n{schema}\n</schema>\n\n<approved_definitions>\n{approved}\n</approved_definitions>"
        try:
            response = self._client.beta.messages.parse(
                model=self._model, max_tokens=16000, output_config={"effort": "medium"},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                system=f"{INSTRUCTIONS}\n\n{context}", messages=[{"role": "user", "content": question}],
                output_format=Interpretation)
        except (ValidationError, json.JSONDecodeError) as e:
            raise InterpretationFailed("The model's reply could not be read. Try again") from e
        except anthropic.AuthenticationError as e:
            raise InterpretationFailed("Claude did not accept the sign-in. Check your API key") from e
        except anthropic.RateLimitError as e:
            raise InterpretationFailed("Claude is busy. Try again in a minute") from e
        except anthropic.APIStatusError as e:
            raise InterpretationFailed(f"Claude returned an error ({e.status_code})") from e
        except anthropic.APIConnectionError as e:
            raise InterpretationFailed("Claude could not be reached. Check your connection") from e
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            raise InterpretationFailed(f"The model did not finish its answer ({response.stop_reason})")
        return response.parsed_output


class SavedInterpreter:
    """Plays back answers from a file, so the demo and the tests run without a key."""

    def __init__(self, path: Path = SAVED) -> None:
        self._answers = {_key(a["question"]): a for a in json.loads(path.read_text())}

    @property
    def questions(self) -> list[str]:
        return [a["question"] for a in self._answers.values()]

    def interpret(self, question: str, schema: str, definitions: dict[str, str]) -> Interpretation:
        try:
            return Interpretation.model_validate(self._answers[_key(question)]["interpretation"])
        except KeyError:
            raise InterpretationFailed("The demo only knows the sample questions. Add a Claude key to ask your own") from None


def _key(question: str) -> str:
    return re.sub(r"\W+", " ", question).strip().lower()
