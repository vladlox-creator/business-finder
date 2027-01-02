"""What the app remembers.

It is another file than finder.db, so you can delete finder.db at any time and keep your searches
and notes.
"""

import json
import sqlite3
from collections.abc import Callable, Mapping
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from business_finder.changes import compare, snapshot
from business_finder.check import simplify
from business_finder.overture import keys
from business_finder.places import meters, title_of
from business_finder.rows import Place
from business_finder.storage import days_ago

STATUSES = ("new", "contacted", "interested", "won", "not interested", "do not contact")

PROJECT_STATUSES = ("found", "applied", "talking", "won", "lost")


def open_app_db(path: str | Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode = WAL")  # the page can read while a search is writing
    db.executescript("""
        CREATE TABLE IF NOT EXISTS places (id PRIMARY KEY, data);
        CREATE TABLE IF NOT EXISTS searches (
            id INTEGER PRIMARY KEY, kind, city, title, place_ids, finished, saved_at, UNIQUE (kind, city));
        CREATE TABLE IF NOT EXISTS compared (search INTEGER PRIMARY KEY, before, before_at, changes, since);
        CREATE TABLE IF NOT EXISTS times (search INTEGER PRIMARY KEY, seconds);
        CREATE TABLE IF NOT EXISTS my_list (id PRIMARY KEY, data, status, note, next_contact, changed_at);
        CREATE TABLE IF NOT EXISTS own_websites (id PRIMARY KEY, website);
        CREATE TABLE IF NOT EXISTS own_chains (name PRIMARY KEY, chain);
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY, title, link UNIQUE, price, status, note, next_step, changed_at);
    """)
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version < 2:  # older versions said "fine" and "Cafe in Bristol"
        with db:
            for row in db.execute("SELECT id, kind, title FROM searches").fetchall():
                name, country = row["title"].split(" in ", 1)[1].rsplit(", ", 1)
                db.execute(
                    "UPDATE searches SET title = ? WHERE id = ?",
                    (title_of(row["kind"], {"name": name, "country_name": country}), row["id"]),
                )
            for table in "places", "my_list":
                db.execute(
                    f"UPDATE {table} SET data = json_set(data, '$.website_check', 'no problem found') "
                    "WHERE json_extract(data, '$.website_check') = 'fine'"
                )
    if version < 3:
        with db:
            for table in "places", "my_list":
                db.execute(
                    f"UPDATE {table} SET data = json_set(data, '$.website_check', 'only on another platform') "
                    "WHERE json_extract(data, '$.website_check') = 'only social media'"
                )
            db.execute("PRAGMA user_version = 3")
    return db


def save_search(
    db: sqlite3.Connection,
    city: Mapping[str, Any],
    kind: str,
    places: list[Place],
    finished: bool,
    title: str = "",
) -> int:
    """Save a search and its businesses.

    The same search again replaces the old one. Return its number.
    """
    last = db.execute(
        "SELECT * FROM searches WHERE kind = ? AND city = ?", (kind, city["full_name"])
    ).fetchone()
    with db:
        if last and last["finished"]:  # from now on, the old list is overwritten
            keep_to_compare(db, last)
        if last and finished:
            save_changes(db, last["id"], places)
        db.executemany(
            "INSERT OR REPLACE INTO places VALUES (?, ?)",
            [(place["id"], json.dumps(place)) for place in places],
        )
        [number] = db.execute(
            "INSERT INTO searches (kind, city, title, place_ids, finished, saved_at) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (kind, city) DO UPDATE SET title = excluded.title, place_ids = excluded.place_ids, "
            "finished = excluded.finished, saved_at = excluded.saved_at RETURNING id",
            (
                kind,
                city["full_name"],
                title or title_of(kind, city),
                json.dumps([place["id"] for place in places]),
                finished,
                days_ago(0),
            ),
        ).fetchone()
    return number


def keep_to_compare(db: sqlite3.Connection, search: sqlite3.Row) -> None:
    """Keep a finished list, also if the next search is stopped and goes on another day."""
    before = json.dumps(snapshot(places_of(db, search)))
    db.execute(
        "INSERT INTO compared (search, before, before_at) VALUES (?, ?, ?) ON CONFLICT (search) "
        "DO UPDATE SET before = excluded.before, before_at = excluded.before_at",
        (search["id"], before, search["saved_at"]),
    )


def save_changes(db: sqlite3.Connection, number: int, places: list[Place]) -> None:
    kept = db.execute("SELECT * FROM compared WHERE search = ?", (number,)).fetchone()
    if not kept or not kept["before"]:
        return
    before = json.loads(kept["before"])
    changes = compare(before, places, list_finder(before))
    if not changes and kept["before_at"][:10] == days_ago(0)[:10]:
        return  # the second search on one day must not hide what the first one found
    db.execute(
        "UPDATE compared SET before = NULL, changes = ?, since = before_at WHERE search = ?",
        (json.dumps(changes), number),
    )


def changes_of(db: sqlite3.Connection, number: int) -> tuple[str, list[dict[str, str]]]:
    """Return the day of the search before, and what changed since then."""
    row = db.execute("SELECT since, changes FROM compared WHERE search = ?", (number,)).fetchone()
    return (row["since"], json.loads(row["changes"])) if row and row["changes"] else ("", [])


def save_time(db: sqlite3.Connection, number: int, seconds: float) -> None:
    """Remember how long a search took."""
    with db:
        db.execute("INSERT OR REPLACE INTO times VALUES (?, ?)", (number, round(seconds)))


def all_searches(db: sqlite3.Connection) -> list[sqlite3.Row]:
    """The newest first."""
    return db.execute(
        "SELECT id, title, city, finished, saved_at, place_ids, "
        "json_array_length(place_ids) AS businesses, seconds "
        "FROM searches LEFT JOIN times ON search = id ORDER BY saved_at DESC, id DESC"
    ).fetchall()


def get_search(db: sqlite3.Connection, number: int) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM searches WHERE id = ?", (number,)).fetchone()


def delete_search(db: sqlite3.Connection, number: int) -> None:
    """Forget a search and its businesses. Your list keeps its own copy."""
    with db:
        db.execute("DELETE FROM searches WHERE id = ?", (number,))
        db.execute("DELETE FROM compared WHERE search = ?", (number,))
        db.execute("DELETE FROM times WHERE search = ?", (number,))
        db.execute(
            "DELETE FROM places WHERE id NOT IN (SELECT one.value FROM searches, json_each(place_ids) AS one)"
        )


def save_chain(db: sqlite3.Connection, place: Place, chain: bool) -> None:
    """You know better than the app if a name belongs to a chain.

    This counts for every place with this name.
    """
    with db:
        db.execute(
            "INSERT OR REPLACE INTO own_chains VALUES (?, ?)", (simplify(place["name"]), chain)
        )


def with_own_chains(db: sqlite3.Connection, places: list[Place]) -> list[Place]:
    own = dict(map(tuple, db.execute("SELECT name, chain FROM own_chains")))
    return [
        {**place, "chain": bool(own.get(simplify(place["name"]), place.get("chain")))}
        for place in places
    ]


def places_of(db: sqlite3.Connection, search: sqlite3.Row) -> list[Place]:
    """Return the businesses of a search in the saved order."""
    rows = db.execute(
        "SELECT data FROM json_each(?) JOIN places ON places.id = json_each.value ORDER BY json_each.key",
        (search["place_ids"],),
    )
    return with_own_chains(db, [json.loads(row["data"]) for row in rows])


def get_place(db: sqlite3.Connection, place_id: str) -> Place | None:
    row = db.execute("SELECT data FROM places WHERE id = ?", (place_id,)).fetchone()
    return row and with_own_chains(db, [json.loads(row["data"])])[0]


def save_website(db: sqlite3.Connection, place: Place) -> None:
    """Remember the website that you found yourself, also for the next search, or forget it."""
    with db:
        db.execute("DELETE FROM own_websites WHERE id = ?", (place["id"],))
        if "map_website" in place:
            db.execute("INSERT INTO own_websites VALUES (?, ?)", (place["id"], place["website"]))
        db.execute("UPDATE places SET data = ? WHERE id = ?", (json.dumps(place), place["id"]))


def own_websites(db: sqlite3.Connection) -> dict[str, str]:
    return dict(map(tuple, db.execute("SELECT id, website FROM own_websites")))


def save_to_list(
    db: sqlite3.Connection, place: Place, status: str, note: str = "", next_contact: str = ""
) -> None:
    """Put a business on your list, or change it there. Without a status it leaves the list."""
    if status and status not in STATUSES:
        raise ValueError(f"unknown status {status}")
    with db:
        if status:
            db.execute(
                "INSERT OR REPLACE INTO my_list VALUES (?, ?, ?, ?, ?, ?)",
                (place["id"], json.dumps(place), status, note, next_contact, days_ago(0)),
            )
        else:
            db.execute("DELETE FROM my_list WHERE id = ?", (place["id"],))


def my_list(db: sqlite3.Connection) -> list[Place]:
    """Return the businesses on your list. The ones with the earliest next contact come first."""
    rows = db.execute(
        "SELECT * FROM my_list ORDER BY next_contact = '', next_contact, changed_at DESC"
    )
    return [
        {
            **json.loads(row["data"]),
            "status": row["status"],
            "note_of_mine": row["note"],
            "next_contact": row["next_contact"],
        }
        for row in rows
    ]


def group_of(row: Place, today: date) -> str:
    """Return where a business on your list belongs.

    To do, waiting, won or closed. The days are dates.
    """
    if row["status"] in ("won", "not interested", "do not contact"):
        return "won" if row["status"] == "won" else "closed"
    if not row["next_contact"]:
        return "waiting" if row["status"] == "contacted" else "to do"  # now it is their turn
    return "to do" if (date.fromisoformat(row["next_contact"]) - today).days <= 1 else "waiting"


def list_finder(rows: list[Place]) -> Callable[[Place], Place | None]:
    """Return a function that finds a business on your list.

    A business can come from another source now. Then it has another id, but the same name, the same
    phone or website, and nearly the same place. This matters most for "do not contact". Another
    branch of a chain is another business.
    """

    def signs(place):
        return [(simplify(place["name"]), key) for key in keys(place)]

    by_id = {row["id"]: row for row in rows}
    by_sign: dict[tuple, list[Place]] = {}
    for row in rows:
        for sign in signs(row):
            by_sign.setdefault(sign, []).append(row)

    def find(place):
        return by_id.get(place["id"]) or next(
            (
                row
                for sign in signs(place)
                for row in by_sign.get(sign, [])
                if meters(place, row) < 200
            ),
            None,
        )

    return find


def add_project(db: sqlite3.Connection, title: str, link: str, price: str = "") -> int:
    """Remember a freelance project or a job. The same link is not added twice. Return its number."""
    if urlsplit(link).scheme not in ("http", "https") or not urlsplit(link).hostname:
        raise ValueError("a link starts with https://")
    if not title:
        raise ValueError("a project needs a title")
    with db:
        db.execute(
            "INSERT OR IGNORE INTO projects (title, link, price, status, note, next_step, changed_at) "
            "VALUES (?, ?, ?, 'found', '', '', ?)",
            (title, link, price, days_ago(0)),
        )
    return db.execute("SELECT id FROM projects WHERE link = ?", (link,)).fetchone()["id"]


def change_project(
    db: sqlite3.Connection, number: int, status: str, note: str = "", next_step: str = ""
) -> None:
    """Change a project. Without a status it is deleted."""
    if status and status not in PROJECT_STATUSES:
        raise ValueError(f"unknown status {status}")
    with db:
        if status:
            db.execute(
                "UPDATE projects SET status = ?, note = ?, next_step = ?, changed_at = ? WHERE id = ?",
                (status, note, next_step, days_ago(0), number),
            )
        else:
            db.execute("DELETE FROM projects WHERE id = ?", (number,))


def all_projects(db: sqlite3.Connection) -> list[sqlite3.Row]:
    """The ones with the earliest next step come first."""
    return db.execute(
        "SELECT * FROM projects ORDER BY next_step = '', next_step, id DESC"
    ).fetchall()
