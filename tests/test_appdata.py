from contextlib import closing
from datetime import date

import pytest

from business_finder.appdata import (
    add_project,
    all_projects,
    all_searches,
    change_project,
    delete_search,
    get_place,
    get_search,
    group_of,
    list_finder,
    my_list,
    open_app_db,
    places_of,
    save_search,
    save_to_list,
)

BERLIN = {"name": "Berlin", "country_name": "Germany", "full_name": "Berlin, Germany"}


@pytest.fixture
def db(tmp_path):
    db = open_app_db(tmp_path / "app.db")
    yield db
    db.close()


def test_a_search_keeps_its_order(db, place):
    number = save_search(
        db, BERLIN, "dentist", [place(id="b", name="B"), place(id="a", name="A")], finished=True
    )
    search = get_search(db, number)
    assert search["title"] == "Dentists in Berlin, Germany"
    assert [found["name"] for found in places_of(db, search)] == ["B", "A"]
    assert get_search(db, 99) is None


def test_the_same_search_again_replaces_the_old_one(db, place):
    first = save_search(db, BERLIN, "dentist", [place(id="a")], finished=False)
    save_search(db, BERLIN, "vet", [place(id="v")], finished=True)
    again = save_search(
        db, BERLIN, "dentist", [place(id="a", name="New"), place(id="b")], finished=True
    )
    assert first == again
    assert [found["name"] for found in places_of(db, get_search(db, first))] == [
        "New",
        "Smile Dental",
    ]
    assert sorted((search["title"], search["businesses"]) for search in all_searches(db)) == [
        ("Dentists in Berlin, Germany", 2),
        ("Vets in Berlin, Germany", 1),
    ]


def test_my_list(db, place):
    save_to_list(db, place(id="a", name="A"), "new")
    save_to_list(db, place(id="b", name="B"), "contacted", "Call again", "2027-01-07")
    save_to_list(db, place(id="c", name="C"), "contacted", "", "2027-01-02")
    assert [row["name"] for row in my_list(db)] == ["C", "B", "A"]
    save_to_list(db, place(id="b", name="B"), "won", "Yes!")
    save_to_list(db, place(id="c"), "")
    assert {row["name"]: row["note_of_mine"] for row in my_list(db)} == {"A": "", "B": "Yes!"}
    with pytest.raises(ValueError):
        save_to_list(db, place(), "friend")


@pytest.mark.parametrize(
    "status, next_contact, group",
    [
        ("new", "", "to do"),
        ("interested", "", "to do"),
        ("contacted", "", "waiting"),
        ("contacted", "2026-12-28", "to do"),
        ("new", "2026-12-31", "to do"),
        ("new", "2027-01-01", "waiting"),
        ("won", "2026-12-28", "won"),
        ("not interested", "", "closed"),
        ("do not contact", "2026-12-28", "closed"),
    ],
)
def test_group_of(status, next_contact, group):
    assert group_of({"status": status, "next_contact": next_contact}, date(2026, 12, 30)) == group


def test_get_place(db, place):
    save_search(db, BERLIN, "dentist", [place(id="node/5")], finished=True)
    assert get_place(db, "node/5")["name"] == "Smile Dental"
    assert get_place(db, "node/6") is None


def test_a_business_is_found_again_with_another_id(db, place):
    save_to_list(db, place(id="node/1"), "do not contact")
    find = list_finder(my_list(db))
    assert find(place(id="node/1", name="New name"))["status"] == "do not contact"
    assert (
        find(place(id="overture/9", website=""))["status"] == "do not contact"
    )  # the same name and phone
    assert find(place(id="node/2", phone="", website="")) is None  # only the same name
    assert find(place(id="node/3", name="Dr. Kim")) is None  # another business with the same phone
    assert find(place(id="node/4", latitude=52.6)) is None  # another branch


def test_projects(db):
    first = add_project(db, "Fix my shop", "https://jobs.example/1", "200 EUR")
    second = add_project(db, "New website", "https://jobs.example/2")
    assert add_project(db, "Fix my shop again", "https://jobs.example/1") == first
    change_project(db, second, "applied", "Sent two examples", "2027-01-04")
    assert [(row["title"], row["status"], row["note"]) for row in all_projects(db)] == [
        ("New website", "applied", "Sent two examples"),
        ("Fix my shop", "found", ""),
    ]
    change_project(db, second, "")
    assert len(all_projects(db)) == 1
    with pytest.raises(ValueError):
        change_project(db, first, "friend")


@pytest.mark.parametrize(
    "title, link",
    [
        ("Bad link", "javascript:alert(1)"),
        ("No link", ""),
        ("No host", "https://"),
        ("", "https://jobs.example/1"),
    ],
)
def test_a_project_needs_a_title_and_a_real_link(db, title, link):
    with pytest.raises(ValueError):
        add_project(db, title, link)


def test_an_older_file_gets_the_new_words(tmp_path, place):
    with closing(open_app_db(tmp_path / "old.db")) as db:
        save_search(
            db,
            BERLIN,
            "dentist",
            [place(id="a", website_check="fine"), place(id="b", website_check="only social media")],
            finished=True,
        )
        db.execute("UPDATE searches SET title = 'Dentist in Berlin, Germany'")
        save_to_list(db, place(id="a", website_check="fine"), "new")
        db.execute("PRAGMA user_version = 0")
    with closing(open_app_db(tmp_path / "old.db")) as db:
        assert [get_place(db, name)["website_check"] for name in "ab"] == [
            "no problem found",
            "only on another platform",
        ]
        assert my_list(db)[0]["website_check"] == "no problem found"
        assert all_searches(db)[0]["title"] == "Dentists in Berlin, Germany"


def test_deleting_a_search(db, place):
    first = save_search(db, BERLIN, "dentist", [place(id="a"), place(id="b")], finished=True)
    second = save_search(db, BERLIN, "vet", [place(id="b")], finished=True)
    save_to_list(db, place(id="a"), "new", "Call Kim")
    delete_search(db, first)
    assert [search["id"] for search in all_searches(db)] == [second]
    assert get_place(db, "a") is None and get_place(db, "b")  # the other search still needs b
    assert my_list(db)[0]["note_of_mine"] == "Call Kim"
