"""Command line: `second-reading demo`, or `second-reading live` to ask your own questions with Claude."""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

import uvicorn

from . import company
from .api import create_app
from .interpreters import MODEL, ClaudeInterpreter, SavedInterpreter
from .service import KnownAnswer, SecondReading
from .warehouse import Warehouse

WEB = Path(__file__).resolve().parents[2] / "web" / "dist"
KNOWN = [
    KnownAnswer("Active customers in the June board report", ("active_customer",), "SELECT COUNT(*) FROM active_customer", 467),
    KnownAnswer("May revenue after finance closed the month", ("revenue",),
                "SELECT SUM(amount) FROM revenue WHERE paid_on LIKE '2026-05-%'", 19631),
]


def main() -> None:
    parser = argparse.ArgumentParser(prog="second-reading")
    parser.add_argument("mode", choices=["demo", "live"], help="demo plays saved answers, live calls Claude")
    parser.add_argument("--port", type=int, default=8410)
    parser.add_argument("--model", default=MODEL)
    args = parser.parse_args()
    folder = Path(tempfile.mkdtemp(prefix="second-reading-"))
    company.build(folder / "tandem.db")
    saved = SavedInterpreter()
    interpreter = saved if args.mode == "demo" else ClaudeInterpreter(model=args.model)
    service = SecondReading(Warehouse(folder / "tandem.db"), interpreter, KNOWN, notes=company.NOTES)
    app = create_app(service, saved.questions, live=args.mode == "live", web=WEB)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
