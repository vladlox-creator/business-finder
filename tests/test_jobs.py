import sqlite3

import pytest

from business_finder.jobs import find_jobs


@pytest.fixture
def jobs_db(monkeypatch, tmp_path):
    file = tmp_path / "it's #1.db"  # signs that mean something in an address
    monkeypatch.setenv("JOBS_DB", str(file))
    db = sqlite3.connect(file)
    with db:
        db.execute(
            "CREATE TABLE jobs (source, title, company, location, remote, skills, tags, posted_at, url, "
            "still_listed)"
        )
        db.executemany(
            "INSERT INTO jobs VALUES ('Site', ?, 'Acme', ?, ?, ?, NULL, ?, 'https://jobs.example', ?)",
            [
                ("Python developer", "Berlin", 0, "Python, SQL", "2026-12-01", 1),
                ("Web designer", "Anywhere", 1, None, "2026-12-03", 1),
                ("Python teacher", "Anywhere", 1, "Python", "2026-12-02", 1),
                ("Python tester", "Anywhere", 1, "Python", "2026-12-04", 0),
            ],
        )
    db.close()
    return file


def titles(*args, **kwargs):
    return [job["title"] for job in find_jobs(*args, **kwargs)[1]]


def test_find_jobs(jobs_db):
    assert titles() == [
        "Web designer",
        "Python teacher",
        "Python developer",
    ]  # the newest first, only open ones
    assert titles("PYTHON") == ["Python teacher", "Python developer"]
    assert titles("python berlin") == ["Python developer"]
    assert titles("python", remote=True) == ["Python teacher"]
    assert titles("%") == [] and titles("' OR 1=1 --") == []
    count, jobs = find_jobs(limit=1)
    assert (count, len(jobs)) == (3, 1)


def test_without_job_scraper(monkeypatch, tmp_path):
    monkeypatch.setenv("JOBS_DB", str(tmp_path / "no.db"))
    assert find_jobs() is None
    assert not (tmp_path / "no.db").exists()
    (tmp_path / "no.db").write_text("this is not a database, only a long line of text")
    assert find_jobs() is None
