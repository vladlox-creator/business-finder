import json
import re

import pytest
from test_finder import BERLIN

from business_finder.app import create_app
from business_finder.appdata import changes_of, delete_search, open_app_db, save_search


@pytest.fixture
def db(tmp_path):
    db = open_app_db(tmp_path / "app.db")
    yield db
    db.close()


def save(db, *places, finished=True):
    return save_search(db, BERLIN, "dentist", [dict(place) for place in places], finished)


def found(db, number):
    return [(change["group"], change["name"]) for change in changes_of(db, number)[1]]


@pytest.mark.parametrize(
    "before, now, group",
    [
        ({}, {"website_check": "gone"}, "stopped"),
        ({"website_check": "no website known"}, {}, "website"),
        ({"website_check": "broken"}, {}, "works"),
        ({}, {"closed": True}, "closed"),
        ({"on_both_maps": True}, {"on_both_maps": False}, "closed"),
        ({}, {"website_check": "could not check"}, ""),  # maybe only today
        ({}, {"website_check": "small fixes"}, ""),
        ({"closed": True}, {"closed": True}, ""),
    ],
)
def test_one_business(db, place, before, now, group):
    save(db, place(**before))
    number = save(db, place(**now))
    assert found(db, number) == ([(group, "Smile Dental")] if group else [])


def test_new_and_left(db, place):
    old = place(id="node/2", name="Old", phone="", website="", latitude=52.6)
    number = save(db, place(), old)
    assert changes_of(db, number) == ("", [])  # the first search has nothing to compare with
    other_id = place(id="overture/1")  # the same business from another source
    new = place(id="node/3", name="New", phone="", website="", latitude=52.7)
    assert save(db, other_id, new) == number
    assert found(db, number) == [("new", "New"), ("left", "Old")]


def test_a_search_that_was_stopped_is_compared_with_the_last_finished_one(db, place):
    number = save(db, place())
    for check in "not checked", "not checked", "gone":
        save(db, place(website_check=check), finished=check == "gone")
    assert found(db, number) == [("stopped", "Smile Dental")]
    save(db, place(website_check="gone"))
    assert found(db, number) == [("stopped", "Smile Dental")]  # the same day keeps it
    delete_search(db, number)
    assert changes_of(db, number) == ("", [])


def test_the_page_shows_the_changes(db, place, tmp_path, monkeypatch):
    monkeypatch.setenv("JOBS_DB", str(tmp_path / "jobs.db"))
    save(db, place(name="<b>Smile"))
    number = save(db, place(name="<b>Smile", website_check="gone"))
    page = create_app(tmp_path).test_client().get(f"/search/{number}").text
    assert re.search(r"<summary>1 change since \d", page)
    assert "The website stopped working" in page and "&lt;b&gt;Smile</a>" in page
    assert json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1])
