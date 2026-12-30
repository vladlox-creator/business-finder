import pytest

from appdata import all_searches, get_search, open_app_db, places_of, save_search

BERLIN = {"name": "Berlin", "country_name": "Germany", "full_name": "Berlin, Germany"}


@pytest.fixture
def db(tmp_path):
    db = open_app_db(tmp_path / "app.db")
    yield db
    db.close()


def test_a_search_keeps_its_order(db, place):
    number = save_search(db, BERLIN, "dentist", [place(id="b", name="B"), place(id="a", name="A")], finished=True)
    search = get_search(db, number)
    assert search["title"] == "Dentist in Berlin, Germany"
    assert [found["name"] for found in places_of(db, search)] == ["B", "A"]
    assert get_search(db, 99) is None


def test_the_same_search_again_replaces_the_old_one(db, place):
    first = save_search(db, BERLIN, "dentist", [place(id="a")], finished=False)
    save_search(db, BERLIN, "vet", [place(id="v")], finished=True)
    again = save_search(db, BERLIN, "dentist", [place(id="a", name="New"), place(id="b")], finished=True)
    assert first == again
    assert [found["name"] for found in places_of(db, get_search(db, first))] == ["New", "Smile Dental"]
    assert sorted((search["title"], search["businesses"]) for search in all_searches(db)) == [
        ("Dentist in Berlin, Germany", 2), ("Vet in Berlin, Germany", 1)]
