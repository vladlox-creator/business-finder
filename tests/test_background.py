import threading
from contextlib import closing

import pytest
from test_finder import BERLIN, result

from business_finder import background, finder
from business_finder.appdata import get_search, open_app_db, places_of, save_website
from business_finder.background import Background

ELEMENTS = [
    {
        "type": "node",
        "id": number,
        "lat": 52.5 + number,
        "lon": 13.4,
        "tags": {"name": f"Dentist {number}", "website": f"https://{number}.example"},
    }
    for number in range(3)
]


@pytest.fixture
def runner(monkeypatch, tmp_path):
    monkeypatch.setattr(finder, "find_cities", lambda name: [BERLIN])
    monkeypatch.setattr(finder, "find_places", lambda area, tags: ELEMENTS)
    monkeypatch.setattr(
        finder, "visit_all", lambda websites: ((website, [result()]) for website in websites)
    )
    monkeypatch.setattr(background, "SAVE_EVERY", 1)
    return Background(tmp_path)


def finish(runner):
    runner.thread.join(10)
    assert not runner.thread.is_alive()
    return runner.now()


def test_a_search_in_the_background(runner, tmp_path):
    assert runner.start("Berlin", "dentist")
    state = finish(runner)
    assert (state["running"], state["done"], state["total"]) == (False, 3, 3)
    assert state["message"].startswith("Ready in ")
    db = open_app_db(tmp_path / "app.db")
    search = get_search(db, state["search"])
    assert search["finished"]
    assert [place["website_check"] for place in places_of(db, search)] == ["no problem found"] * 3
    db.close()


def test_check_again_opens_every_website_again(runner, monkeypatch):
    visited = []

    def visit_all(websites):
        visited.extend(websites)
        return ((website, [result()]) for website in websites)

    monkeypatch.setattr(finder, "visit_all", visit_all)
    for again, count in (False, 3), (False, 3), (True, 6):
        assert runner.start("Berlin", "dentist", again=again)
        finish(runner)
        assert len(visited) == count


def test_a_website_that_you_found_stays(runner, tmp_path):
    with closing(open_app_db(tmp_path / "app.db")) as db:
        save_website(db, {"id": "node/1", "website": "https://found.example", "map_website": ""})
    for again in False, True:
        assert runner.start("Berlin", "dentist", again=again)
        number = finish(runner)["search"]
        with closing(open_app_db(tmp_path / "app.db")) as db:
            places = places_of(db, get_search(db, number))
        websites = [place["website"] for place in places]
        assert [place.get("map_website") for place in places] == [None, "https://1.example", None]
        assert websites == ["https://0.example", "https://found.example", "https://2.example"]


def test_only_one_search_at_a_time_and_stop(runner, monkeypatch, tmp_path):
    waiting, go_on = threading.Event(), threading.Event()

    def visit_all(websites):
        for website in websites:
            yield website, [result()]
            waiting.set()
            go_on.wait(10)

    monkeypatch.setattr(finder, "visit_all", visit_all)
    assert runner.start("Berlin", "dentist")
    assert waiting.wait(10)
    assert not runner.start("Berlin", "vet")
    runner.stop()
    assert runner.now()["message"] == "Stopping"
    go_on.set()
    state = finish(runner)
    assert "Stopped" in state["message"]
    db = open_app_db(tmp_path / "app.db")
    search = get_search(db, state["search"])
    assert not search["finished"]
    assert "not checked" in [
        place["website_check"] for place in places_of(db, search)
    ]  # the rest stays in the list
    db.close()


def test_stop_while_the_map_is_read(runner, monkeypatch):
    def find_cities(name):
        runner.stop()
        return [BERLIN]

    monkeypatch.setattr(finder, "find_cities", find_cities)
    runner.start("Berlin", "dentist")
    state = finish(runner)
    assert (state["message"], state["error"], state["search"]) == ("Stopped", "", None)
    runner.stop()  # nothing is running
    assert runner.now()["message"] == "Stopped"


def test_problems_are_shown(runner, monkeypatch):
    monkeypatch.setattr(
        finder, "find_cities", lambda name: [BERLIN, {**BERLIN, "full_name": "Berlin, USA"}]
    )
    runner.start("Berlin", "dentist")
    state = finish(runner)
    assert state["error"].endswith("Which one?")
    assert state["cities"] == ["Berlin, Germany", "Berlin, USA"]

    monkeypatch.setattr(finder, "find_cities", lambda name: 1 / 0)
    runner.start("Paris", "dentist")
    assert "Something went wrong" in finish(runner)["error"]


def test_stop_while_the_websites_are_slow(runner, monkeypatch):
    """The first website is ready, and the others never answer."""

    def visit_all(websites):
        yield next(iter(websites)), [result()]
        while True:
            runner.stop()
            yield None

    monkeypatch.setattr(finder, "visit_all", visit_all)
    runner.start("Berlin", "dentist")
    state = finish(runner)
    assert state["message"].startswith("Stopped") and state["done"] == 1


def test_several_cities(runner, monkeypatch, tmp_path):
    def find_cities(name):
        return [] if name == "Berlni" else [{**BERLIN, "name": name, "full_name": name}]

    messages, show = [], runner.show

    def remember(**changes):
        show(**changes)
        messages.append(runner.now()["message"])

    monkeypatch.setattr(finder, "find_cities", find_cities)
    monkeypatch.setattr(runner, "show", remember)
    runner.start("Berlin; Berlni ;  Bonn;Berlin", "dentist")
    state = finish(runner)
    assert state["message"].startswith("Ready in ")
    assert state["error"] == "Berlni: Cannot find a city called Berlni"
    assert any(message.startswith("Bonn (3 of 3): ") for message in messages)
    with closing(open_app_db(tmp_path / "app.db")) as db:
        assert [get_search(db, number)["city"] for number in (1, 2)] == ["Berlin", "Bonn"]


def test_stop_also_stops_the_next_cities(runner, monkeypatch, tmp_path):
    def visit_all(websites):
        runner.stop()
        yield None

    monkeypatch.setattr(finder, "visit_all", visit_all)
    monkeypatch.setattr(finder, "find_cities", lambda name: [{**BERLIN, "full_name": name}])
    runner.start("Berlin; Bonn", "dentist")
    assert "Stopped" in finish(runner)["message"]
    with closing(open_app_db(tmp_path / "app.db")) as db:
        assert get_search(db, 2) is None


def test_the_time_that_is_left(runner, monkeypatch):
    clock, seen = [1000.0], []
    monkeypatch.setattr(background.time, "monotonic", lambda: clock[0])

    def visit_all(websites):
        for website in websites:
            clock[0] += 20
            yield website, [result()]
            seen.append(runner.now()["time"])

    monkeypatch.setattr(finder, "visit_all", visit_all)
    runner.start("Berlin", "dentist")
    assert finish(runner)["message"] == "Ready in 1 min"
    assert seen[0].endswith("left, 20 s so far")
    assert runner.now()["time"] == ""  # only while a search is running
    runner.show(running=True)
    runner.ends = 0.0
    assert runner.now()["time"] == "1 min so far"  # the map is read, and nobody knows it yet
