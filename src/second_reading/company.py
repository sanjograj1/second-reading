"""Builds the demo database: a made-up bike subscription company called Tandem."""

from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

TODAY = date(2026, 6, 30)
REGIONS = {"West": 0.4, "Central": 0.27, "East": 0.19, "North": 0.14}
SCHEMA = """
CREATE TABLE customers (id INTEGER PRIMARY KEY, region TEXT NOT NULL, signed_up_on TEXT NOT NULL, cancelled_on TEXT);
CREATE TABLE payments (id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers (id), paid_on TEXT NOT NULL,
  amount REAL NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('charge', 'refund')));
CREATE TABLE rides (id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers (id), rode_on TEXT NOT NULL,
  minutes INTEGER NOT NULL);
"""
NOTES = f"""Today is {TODAY}. Dates are ISO text. Refunds are positive amounts with kind 'refund'.
A paused customer has no cancelled_on date but is not charged."""


def build(path: Path) -> None:
    rng = random.Random(7)
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    for customer in range(1, 641):
        joined = date(2025, 1, 1) + timedelta(days=rng.randint(0, 540))
        left = joined + timedelta(days=rng.randint(40, 500)) if rng.random() < 0.38 else None
        left = left if left and left <= TODAY else None
        paused_from = TODAY - timedelta(days=rng.randint(31, 150)) if not left and rng.random() < 0.16 else None
        region = rng.choices(list(REGIONS), list(REGIONS.values()))[0]
        db.execute("INSERT INTO customers VALUES (?,?,?,?)", (customer, region, joined.isoformat(), left and left.isoformat()))
        end = min(d for d in (left, paused_from, TODAY) if d)
        price, day = rng.choice([39.0, 39.0, 59.0]), joined
        keen = rng.random() < 0.8
        while day <= end:
            db.execute("INSERT INTO payments (customer_id, paid_on, amount, kind) VALUES (?,?,?,'charge')",
                       (customer, day.isoformat(), price))
            refund_day = day + timedelta(days=rng.randint(1, 9))
            # Refunds started with a pricing mistake in April 2026, so earlier months have none.
            if date(2026, 4, 1) <= day and refund_day <= TODAY and rng.random() < 0.09:
                db.execute("INSERT INTO payments (customer_id, paid_on, amount, kind) VALUES (?,?,?,'refund')",
                           (customer, refund_day.isoformat(), price))
            for _ in range(rng.randint(1, 7) if keen else rng.random() < 0.15):
                rode = day + timedelta(days=rng.randint(0, 29))
                if rode <= end:
                    db.execute("INSERT INTO rides (customer_id, rode_on, minutes) VALUES (?,?,?)",
                               (customer, rode.isoformat(), rng.randint(6, 75)))
            day += timedelta(days=30)
    db.commit()
    db.close()
