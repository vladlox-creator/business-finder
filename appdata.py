"""What the app remembers.

It is another file than finder.db, so you can delete finder.db at any time and keep your searches and notes.
"""
import json
import sqlite3

from storage import days_ago


def open_app_db(path):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode = WAL")  # the page can read while a search is writing
    db.executescript("""
        CREATE TABLE IF NOT EXISTS places (id PRIMARY KEY, data);
        CREATE TABLE IF NOT EXISTS searches (
            id INTEGER PRIMARY KEY, kind, city, title, place_ids, finished, saved_at, UNIQUE (kind, city));
    """)
    return db


def save_search(db, city, kind, places, finished):
    """Save a search and its businesses. The same search again replaces the old one. Return its number."""
    title = f"{kind.capitalize()} in {city['name']}, {city['country_name']}"
    with db:
        db.executemany("INSERT OR REPLACE INTO places VALUES (?, ?)",
                       [(place["id"], json.dumps(place)) for place in places])
        [number] = db.execute(
            "INSERT INTO searches (kind, city, title, place_ids, finished, saved_at) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (kind, city) DO UPDATE SET title = excluded.title, place_ids = excluded.place_ids, "
            "finished = excluded.finished, saved_at = excluded.saved_at RETURNING id",
            (kind, city["full_name"], title, json.dumps([place["id"] for place in places]), finished, days_ago(0))
        ).fetchone()
    return number


def all_searches(db):
    """The newest first, without the businesses."""
    return db.execute("SELECT id, title, city, finished, saved_at, json_array_length(place_ids) AS businesses "
                      "FROM searches ORDER BY saved_at DESC, id DESC").fetchall()


def get_search(db, number):
    return db.execute("SELECT * FROM searches WHERE id = ?", (number,)).fetchone()


def places_of(db, search):
    """Return the businesses of a search in the saved order."""
    rows = db.execute("SELECT data FROM json_each(?) JOIN places ON places.id = json_each.value ORDER BY json_each.key",
                      (search["place_ids"],))
    return [json.loads(row["data"]) for row in rows]
