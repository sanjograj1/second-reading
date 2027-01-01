"""HTTP API and web page. Made for one person on their own computer: it has no sign-in."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .interpreters import InterpretationFailed
from .service import NotFound, SecondReading
from .warehouse import BadQuery


class QuestionIn(BaseModel):
    text: str = Field(min_length=3, max_length=500)


class ChoiceIn(BaseModel):
    term: str
    label: str
    save: bool = False


def create_app(service: SecondReading, samples: list[str], *, live: bool, person: str = "You", web: Path | None = None) -> FastAPI:
    app = FastAPI(title="Second Reading")
    for error, code in ((NotFound, 404), (BadQuery, 422), (InterpretationFailed, 502)):
        app.add_exception_handler(error, lambda _r, e, code=code: JSONResponse({"detail": str(e)}, code))

    @app.get("/api/start")
    def start() -> dict:
        return {"samples": samples, "live": live}

    @app.post("/api/questions")
    def ask(body: QuestionIn) -> dict:
        return service.ask(body.text)

    @app.post("/api/questions/{question}/choice")
    def choose(question: str, body: ChoiceIn) -> dict:
        return service.choose(question, body.term, body.label, person=person, save=body.save)

    @app.get("/api/definitions")
    def definitions() -> list[dict]:
        return service.definitions()

    @app.delete("/api/definitions/{term}", status_code=204)
    def forget(term: str) -> None:
        service.forget(term)

    if web and web.is_dir():
        app.mount("/", StaticFiles(directory=web, html=True))
    return app
