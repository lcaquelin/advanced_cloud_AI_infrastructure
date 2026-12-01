"""What every step of the pipeline shares: the database connection and the calendar.

The pipeline box sits on the private network: it reaches the database by name (db:5432), which has
no door on your laptop. Popote's calendar: the world's "today" is Friday 6 Nov 2026
(world/data/customers.json). A nightly run at 01:00 on 7 Nov copies 6 Nov ("yesterday").
"""
import json
import os
from datetime import date, timedelta
from pathlib import Path

import psycopg

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://popote:popote-local-only@db:5432/popote")
WORLD = Path(os.environ.get("WORLD_DIR", "/world"))
WORLD_TODAY = date.fromisoformat(json.loads((WORLD / "data" / "customers.json").read_text())["today"])
MODEL_VERSION = "churn-xgb " + json.loads((WORLD / "churn" / "metadata.json").read_text())["version"]


def connect(**kwargs):
    return psycopg.connect(DATABASE_URL, **kwargs)


def day(text):
    """'2026-11-06' -> a date (for the command line)."""
    return date.fromisoformat(text)


def yesterday(today):
    return today - timedelta(days=1)
