"""Remember answers in a SQLite file, so a second run is fast and asks the same servers less."""

import json
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from business_finder.rows import Place, Result


def open_db(path: str | Path) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS answers (question PRIMARY KEY, answer, saved_at)")
    return db


def days_ago(days: int) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")


def saved(db: sqlite3.Connection, question: str, days: int) -> tuple[Any, str] | None:
    """Return the saved answer and when it was saved, or None if it is older than the days."""
    row = db.execute(
        "SELECT answer, saved_at FROM answers WHERE question = ? AND saved_at > ?",
        (question, days_ago(days)),
    ).fetchone()
    return row and (json.loads(row[0]), row[1])


def save(db: sqlite3.Connection, question: str, answer: object) -> None:
    with db:
        db.execute(
            "INSERT OR REPLACE INTO answers VALUES (?, ?, ?)",
            (question, json.dumps(answer), days_ago(0)),
        )


def remember(db: sqlite3.Connection, question: str, ask: Callable[[], Any], days: int) -> Any:
    """Return the saved answer if it is younger than the days, or ask again and save the new one."""
    known = saved(db, question, days)
    if known:
        return known[0]
    answer = ask()
    if answer:  # "nothing found" is asked again next time
        save(db, question, answer)
    return answer


def forget_old(db: sqlite3.Connection, days: int = 31) -> None:
    """No answer is used after a month, so without this the file would only grow."""
    with db:
        db.execute("DELETE FROM answers WHERE saved_at < ?", (days_ago(days),))


def check_name(place: Place) -> str:
    """Return the question for a website check.

    If the map changes one of these details, it is a new question. With better rules, change the
    number: then every website is checked again.
    """
    return "check 10 " + json.dumps(
        [place[key] for key in ("website", "name", "address", "phone", "map_email")]
    )


def forget_check(db: sqlite3.Connection, place: Place) -> None:
    with db:
        db.execute("DELETE FROM answers WHERE question = ?", (check_name(place),))


def known_check(db: sqlite3.Connection, place: Place) -> tuple[Result, str] | None:
    """Return the last check of this business.

    A website that was not read gets a new chance the next day.
    """
    known = saved(db, check_name(place), days=30)
    if known and known[0]["read"] and "problems" not in known[0]:
        return None  # saved by an older version, which did not look for problems
    return known if known and (known[0]["read"] or known[1] > days_ago(1)) else None
