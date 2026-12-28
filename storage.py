"""Remember answers in a SQLite file, so a second run is fast and asks the same servers less."""
import json
import sqlite3
from datetime import UTC, datetime, timedelta


def open_db(path):
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS answers (question PRIMARY KEY, answer, saved_at)")
    db.execute("CREATE TABLE IF NOT EXISTS websites (website PRIMARY KEY, email, note, checked_at)")
    return db


def days_ago(days):
    return (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")


def remember(db, question, ask, days):
    """Return the saved answer if it is younger than the days, or ask again and save the new one."""
    row = db.execute("SELECT answer FROM answers WHERE question = ? AND saved_at > ?",
                     (question, days_ago(days))).fetchone()
    if row:
        return json.loads(row[0])
    answer = ask()
    if answer:  # "nothing found" is asked again next time
        with db:
            db.execute("INSERT OR REPLACE INTO answers VALUES (?, ?, ?)", (question, json.dumps(answer), days_ago(0)))
    return answer


def save_website(db, website, email, note):
    with db:
        db.execute("INSERT OR REPLACE INTO websites VALUES (?, ?, ?, ?)", (website, email, note, days_ago(0)))


def known_websites(db):
    """Return {website: (email, note)} for the ones that need no new visit.

    A website that did not answer gets a new chance the next day, all others after 30 days.
    """
    rows = db.execute("SELECT website, email, note FROM websites WHERE checked_at > "
                      "CASE WHEN note LIKE 'the website%' THEN ? ELSE ? END", (days_ago(1), days_ago(30)))
    return {website: (email, note) for website, email, note in rows}
