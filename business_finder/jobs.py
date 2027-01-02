"""Read the open jobs that Job Scraper found: https://github.com/vladlox-creator/job-scraper"""

import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any


def jobs_file() -> Path:
    """Job Scraper is usually in the folder next to this one. If not, set JOBS_DB to its jobs.db."""
    return Path(os.environ.get("JOBS_DB") or Path(__file__).parents[2] / "job-scraper" / "jobs.db")


def find_jobs(
    words: str = "", remote: bool = False, limit: int = 50
) -> tuple[int, list[dict[str, Any]]] | None:
    """Return how many open jobs match and the newest of them, or None if there is no list of jobs.

    Every word must be in the title, company, place, skills or tags. The file is only read, never
    changed.
    """
    file = jobs_file()
    if not file.is_file():
        return None
    text = " || ' ' || ".join(
        f"ifnull({name}, '')" for name in ("title", "company", "location", "skills", "tags")
    )
    wanted = words.lower().split()
    where = " AND ".join(
        [
            "still_listed != 0",
            *["remote != 0"] * remote,
            *[f"instr(lower({text}), ?)"] * len(wanted),
        ]
    )
    try:
        with closing(sqlite3.connect(f"{file.resolve().as_uri()}?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            [count] = db.execute(f"SELECT count(*) FROM jobs WHERE {where}", wanted).fetchone()
            rows = db.execute(
                f"SELECT * FROM jobs WHERE {where} ORDER BY posted_at DESC LIMIT ?",
                (*wanted, limit),
            )
            return count, [dict(row) for row in rows]
    except sqlite3.Error:  # another version of Job Scraper, or the file is damaged
        return None
