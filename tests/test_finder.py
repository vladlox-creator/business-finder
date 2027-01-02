import csv
import dataclasses
import json
import re
from contextlib import closing

import pytest
import requests
from openpyxl import load_workbook

from business_finder import finder
from business_finder.export import csv_safe, save_csv, save_excel, save_html
from business_finder.finder import check_websites, drop_repeats, report, summarize
from business_finder.places import parse_place
from business_finder.registers import REGISTERS, entry
from business_finder.score import by_group, lead
from business_finder.storage import check_name, known_check, open_db, save


def test_a_point_and_a_building_become_one_business(place):
    point = place(name="Café Müller", address="", phone="", latitude=52.5, longitude=13.4)
    building = place(
        name="CAFE MULLER", address="Parkweg 1", latitude=52.5002, longitude=13.4002, website=""
    )
    [one] = drop_repeats([point, building])
    assert one["address"] == "Parkweg 1"
    assert one["phone"] == "+49 30 123456"
    assert one["website"] == "https://smile.example"
    assert point["address"] == ""  # the original row is not changed


def test_two_branches_and_two_neighbours_stay(place):
    branch = place(address="Other Street 9", latitude=52.6)
    neighbour = place(
        name="Another Dentist", phone="+49 30 999999", website="https://other.example"
    )
    assert len(drop_repeats([place(), branch, neighbour])) == 3


def test_the_doctors_of_one_practice_become_one_row(place):
    second = place(name="Dr. Anna Schmidt", address="Main Street 1", phone="030/123456", website="")
    [one] = drop_repeats([place(), second, second])
    assert (one["name"], one["other_names"]) == ("Smile Dental", ["Dr. Anna Schmidt"])
    assert len(drop_repeats([place(address=""), place(name="Dr. Anna Schmidt", address="")])) == 2
    assert (
        len(drop_repeats([place(), place(name="Dr. Anna Schmidt", address="Side Street 4")])) == 2
    )


def result(**changes):
    return {
        "email": "info@smile.example",
        "email_status": "from the website",
        "remarks": [],
        "note": "",
        "read": True,
        "problems": [],
        **changes,
    }


def test_every_detail_gets_a_status(place, monkeypatch):
    db, visited = open_db(":memory:"), []
    closed = {"read": False, "note": "the website no longer exists", "remarks": ["possibly closed"]}

    def visit_all(websites):
        visited.extend(websites)
        for website, places in websites.items():
            yield website, [result() if "smile" in website else closed for _ in places]

    monkeypatch.setattr(finder, "visit_all", visit_all)
    places = [
        place(),
        place(name="Second"),
        place(website="https://b.example", map_email="praxis@b.example"),
        place(website="", other_names=["Dr. Schmidt"]),
    ]
    for row in places:
        row.setdefault("other_names", [])
    steps = []
    check_websites(db, places, progress=lambda number, total: steps.append((number, total)))
    assert steps == [(0, 2), (1, 2), (2, 2)]
    assert [row["email"] for row in places] == [
        "info@smile.example",
        "info@smile.example",
        "praxis@b.example",
        "",
    ]
    assert [row["email_status"] for row in places] == [
        "from the website",
        "from the website",
        "not checked",
        "",
    ]
    assert places[3]["phone_status"] == "not checked"
    assert [row["note"] for row in places] == ["", "", "", "no website known"]
    assert [row["remarks"] for row in places] == [
        "",
        "",
        "possibly closed",
        "also called Dr. Schmidt",
    ]
    assert [bool(row["checked_on"]) for row in places] == [True, True, True, False]
    assert [row["website_check"] for row in places] == [
        "no problem found",
        "no problem found",
        "gone",
        "no website known",
    ]
    assert visited == ["https://smile.example", "https://b.example"]  # each website once
    check_websites(db, places)
    assert len(visited) == 2  # and not again in the next run


def test_stopping_early_keeps_what_is_ready(place, monkeypatch):
    db = open_db(":memory:")

    def visit_all(websites):
        yield "https://smile.example", [result()]
        raise KeyboardInterrupt

    monkeypatch.setattr(finder, "visit_all", visit_all)
    places = [place(other_names=[]), place(website="https://b.example", other_names=[])]
    with pytest.raises(KeyboardInterrupt):
        check_websites(db, places)
    assert known_check(db, places[0])
    check_websites(db, places, visit_websites=False)
    assert [(row["email"], row["note"]) for row in places] == [
        ("info@smile.example", ""),
        ("", "website not visited"),
    ]


def test_a_website_from_the_email_needs_a_proof(place, monkeypatch):
    def visit_all(websites):
        for website in websites:
            status = (
                "confirmed on the website" if "smile" in website else "different on the website"
            )
            yield website, [result(phone_status=status)]

    monkeypatch.setattr(finder, "visit_all", visit_all)
    places = [
        place(website="", map_email=email, other_names=[])
        for email in ("info@smile.example", "info@agency.example", "smile@gmail.com")
    ]
    before = [dict(row) for row in places]
    db = open_db(":memory:")
    check_websites(db, before, visit_websites=False)
    assert [row["website"] for row in before] == ["", "", ""]
    check_websites(db, places)
    assert [row["website"] for row in places] == ["http://smile.example", "", ""]
    assert [row["website_check"] for row in places] == [
        "no problem found",
        "no website known",
        "no website known",
    ]


def test_the_email_can_know_more_than_a_social_link(place, monkeypatch):
    def visit_all(websites):
        for website in websites:
            yield (
                website,
                [result(email_status="confirmed on the website" if "smile" in website else "")],
            )

    monkeypatch.setattr(finder, "visit_all", visit_all)
    facebook = "https://www.facebook.com/smile"
    places = [
        place(website=facebook, map_email=email, other_names=[])
        for email in ("info@smile.example", "info@agency.example")
    ]
    check_websites(open_db(":memory:"), places)
    assert [(row["website"], row["website_check"]) for row in places] == [
        ("http://smile.example", "no problem found"),
        (facebook, "only on another platform"),
    ]


def test_the_reason_stays_if_there_is_an_email(place, monkeypatch):
    failed = {"read": False, "note": "the website did not answer", "remarks": []}
    monkeypatch.setattr(
        finder, "visit_all", lambda websites: [(website, [failed]) for website in websites]
    )
    row = place(map_email="info@smile.example", other_names=[])
    check_websites(open_db(":memory:"), [row])
    assert (row["website_check"], row["note"], row["website_note"]) == (
        "could not check",
        "",
        "the website did not answer",
    )


def test_three_places_with_one_name_are_a_chain(place):
    places = [
        *[place(name="Kaffee Eck") for _ in range(3)],
        *[place(name="Zahnarztpraxis") for _ in range(3)],
        place(name="Kim"),
        place(name="Kim"),
        place(name="Costa", chain=True),
    ]
    finder.mark_chains(places)
    assert [row["chain"] for row in places] == [True] * 3 + [False] * 5 + [True]


@pytest.mark.parametrize(
    "name, website, chain",
    [
        ("Costa Coffee", "", True),
        ("Costa Coffee", "https://www.costa.example/station", True),
        ("Costa Coffee", "https://facebook.com/costa", True),
        ("Costa North", "https://costa.example/north", True),
        ("Costa Coffee", "https://costacoffee.example", False),
        ("Costa's Kitchen", "", False),
        ("Costa's Kitchen", "https://kitchen.example", False),
        ("Costantino", "", False),
        ("Costa Brava", "", False),
    ],
)
def test_a_longer_name_can_belong_to_a_chain(place, name, website, chain):
    places = [
        *(place(name="Costa", website="https://costa.example") for _ in range(3)),
        place(name=name, website=website),
    ]
    finder.mark_chains(places)
    assert places[-1]["chain"] is chain


def test_a_place_with_the_same_name_has_a_website(place):
    rows = [
        place(name="Perfecto"),
        place(name="perfecto", website="", website_check="no website known"),
        place(name="Mocha", website_check="gone"),
        place(name="Mocha", website="", website_check="no website known"),
        place(name="Coffee"),
        place(name="Coffee", website="", website_check="no website known"),
    ]
    finder.mark_namesakes(rows)
    assert [row["namesake"] for row in rows] == ["", "https://smile.example", "", "", "", ""]
    assert [lead(row) for row in rows] == [
        "skipped",
        "skipped",
        "ready",
        "ready",
        "skipped",
        "ready",
    ]


def test_overture_fills_the_gaps(place, monkeypatch):
    here = [place(website="", phone=""), place(id="node/2", name="Other", address="Side Street 4")]
    known = place(
        id="overture/1", source="Overture", website="https://found.example", phone="+49 30 777777"
    )
    new = place(
        id="overture/2",
        source="Overture",
        name="New",
        phone="+49 30 888888",
        website="",
        address="Hill 9",
    )
    monkeypatch.setattr(finder.overture, "find_more", lambda *args: [known, new])
    said = []
    filled, others = finder.add_overture(
        open_db(":memory:"), BERLIN, "dentist", here, [], said.append
    )
    assert [(row["id"], row["website"]) for row in filled] == [
        ("node/1", "https://found.example"),
        ("node/2", "https://smile.example"),
    ]
    assert filled[0]["phone"] == "+49 30 777777" and "Overture" in filled[0]["source"]
    assert said[-1] == "From Overture: 1 missing websites and 1 missing phones"
    assert [row["on_both_maps"] for row in filled] == [True, False]
    assert [row["id"] for row in others] == ["overture/2"]
    former = place(
        id="node/3", name="New", phone="", website="", address="Hill 9"
    )  # the map says that it was one
    assert (
        finder.add_overture(open_db(":memory:"), BERLIN, "dentist", here, [former], said.append)[1]
        == []
    )


LEEDS = {"name": "Leeds", "country": "gb", "inside": "area:2"}


def use_register(monkeypatch, country, read):
    official = dataclasses.replace(REGISTERS[country], read=read)
    monkeypatch.setitem(REGISTERS, country, official)


def test_the_official_list_proves_businesses(place, monkeypatch):
    """A business that only Overture has is added once, if the official list has it too."""
    here = [
        place(name="Blue Door"),
        place(id="node/2", name="Gone Cafe", address="High Street 5", phone=""),
    ]
    others = [
        place(id="o/1", name="New Cafe", address="High Street 7"),
        place(id="o/2", name="Old Cafe"),
        place(id="o/3", name="The Blue Door"),
        place(id="o/4", name="Shut Cafe"),
    ]
    register = [
        entry(number, [name], address, 52.5, 13.4, **more)
        for number, name, address, more in (
            ("1", "Blue Door", "Main Street 1", {"checked": "2026-05-03"}),
            ("2", "New Cafe", "High Street 7", {}),
            ("3", "Pizza Palace", "5 High Street", {}),
            ("4", "Shut Cafe", "Main Street 1", {"closed": "2025-01-01"}),
        )
    ]
    asked = []
    use_register(monkeypatch, "gb", lambda places, kind, say: asked.append(len(places)) or register)
    db = open_db(":memory:")
    for _ in range(2):  # the second time, the answer is saved
        places, new = finder.add_register(db, LEEDS, "cafe", here, others, lambda text: None)
    assert places[0]["register"] == {
        "id": "1",
        "checked": "2026-05-03",
        "closed": "",
        "no_ads": False,
    }
    assert places[1]["register"] == {"other": "Pizza Palace"}
    assert [row["id"] for row in new] == ["o/1"] and asked == [6]
    assert finder.add_register(db, {**LEEDS, "country": "de"}, "cafe", here, others) == (here, [])
    assert finder.add_register(db, LEEDS, "dentist", here, others) == (
        here,
        [],
    )  # the UK list has only food


def test_the_search_goes_on_without_the_official_list(place, monkeypatch):
    def busy(*args):
        raise requests.ConnectionError("busy")

    use_register(monkeypatch, "gb", busy)
    assert (
        finder.add_register(open_db(":memory:"), LEEDS, "cafe", [place()], [], lambda text: None)[1]
        == []
    )


def test_the_report_counts(place):
    summary = summarize(
        "Dentist: Berlin",
        [
            place(email="info@a.example", email_status="confirmed on the website"),
            place(phone="", note="no email on the website", website_check="gone"),
        ],
    )
    assert dict(summary["filled"])["Phone"] == 1
    assert summary["reasons"] == [("no email on the website", 1)]
    assert "  no problem found: 1\n  gone: 1" in report(summary)
    assert "Email: 1 (50%)" in report(summary)
    assert "Email confirmed on the website: 1" in report(summary)


@pytest.mark.parametrize(
    "text, result",
    [
        ("=HYPERLINK(1)", "'=HYPERLINK(1)"),
        ("@SUM(1)", "'@SUM(1)"),
        ("a;=1+1", "a;'=1+1"),
        ("+49 30 123, +49 30 456", "+49 30 123, +49 30 456"),
        ("+cmd|' /C calc'!A0", "'+cmd|' /C calc'!A0"),
        (52.5, 52.5),
    ],
)
def test_formulas_cannot_run_in_the_csv(text, result):
    assert csv_safe(text) == result


def test_the_files(place, tmp_path):
    evil = place(
        name="=1+1</script><script>alert(1)</script>", source="OpenStreetMap", phone="+49 30 1"
    )
    summary = summarize("Dentist: Berlin", [evil])
    save_excel([evil], summary, tmp_path / "a.xlsx")
    book = load_workbook(tmp_path / "a.xlsx")
    cell = book["Businesses"]["A2"]
    assert (cell.value, cell.data_type) == (evil["name"], "s")
    assert "OpenStreetMap" in str(list(book["Summary"].values))
    assert ("Website", "no problem found", 1) in list(book["Summary"].values)
    save_csv([evil], tmp_path / "a.csv")
    with open(tmp_path / "a.csv", encoding="utf-8-sig", newline="") as file:
        [row] = csv.DictReader(file)
    assert row["name"].startswith("'=") and row["phone"] == "+49 30 1"
    save_html([evil], summary, tmp_path / "a.html")
    page = (tmp_path / "a.html").read_text(encoding="utf-8")
    assert "<script>alert" not in page and "openstreetmap.org/copyright" in page


BERLIN = {
    "name": "Berlin",
    "full_name": "Berlin, Germany",
    "inside": "area:1",
    "country": "de",
    "country_name": "Germany",
    "known": 0.8,
}


def run(monkeypatch, *words):
    monkeypatch.setattr("sys.argv", ["finder.py", *words])
    finder.main()


def test_the_report_says_why_to_contact_a_business(place, tmp_path):
    rows = [
        place(name="Fine", email="info@a.example?bcc=me"),
        place(name="Gone", website_check="gone"),
    ]
    save_html(rows, summarize("Dentists in Berlin", rows), tmp_path / "a.html")
    text = re.search(
        r'id="data">(.*?)</script>', (tmp_path / "a.html").read_text(encoding="utf-8"), re.S
    )[1]
    assert [(row["group"], row["reason"][1]) for row in json.loads(text)["places"]] == [
        ("skipped", "No problem found"),
        ("ready", "Website is gone"),
    ]
    fine = json.loads(text)["places"][0]
    assert (fine["calls"], fine["write"]) == ([["+49 30 123456", "tel:+4930123456"]], "")
    assert [row["name"] for row in sorted(rows, key=by_group)] == ["Gone", "Fine"]


def test_the_whole_program(monkeypatch, tmp_path, capsys):
    elements = [
        {
            "type": "node",
            "id": 1,
            "lat": 52.5,
            "lon": 13.4,
            "tags": {"name": "A", "email": "info@a.example"},
        },
        {
            "type": "way",
            "id": 2,
            "center": {"lat": 52.5, "lon": 13.4},
            "tags": {"name": "A", "phone": "030 123"},
        },
        {"type": "node", "id": 3, "lat": 52.5, "lon": 13.4, "tags": {"amenity": "dentist"}},
    ]
    monkeypatch.chdir(tmp_path)
    small = {**BERLIN, "full_name": "Berlin, USA", "known": 0.4}
    monkeypatch.setattr(finder, "find_cities", lambda name: [BERLIN, small])
    monkeypatch.setattr(finder, "find_places", lambda area, tags: elements)
    run(monkeypatch, "Berlin", "Dentist")
    out = capsys.readouterr().out
    assert "Not these places with the same name:\n  Berlin, USA" in out
    assert "On the map: 3. Skipped: 1 without a name, 1 repeated" in out
    assert sorted(path.name for path in (tmp_path / "results").iterdir()) == [
        "berlin-dentist.csv",
        "berlin-dentist.html",
        "berlin-dentist.xlsx",
    ]
    assert parse_place(elements[0], "Berlin", "de")["map_email"] == "info@a.example"


def test_wrong_input_gets_a_clear_answer(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit):
        run(monkeypatch, "Berlin", "spaceship")
    assert "choose a kind: bakery" in capsys.readouterr().err
    monkeypatch.setattr(finder, "find_cities", lambda name: [])
    with pytest.raises(SystemExit, match="Cannot find a city called Berlni"):
        run(monkeypatch, "Berlni", "dentist")

    monkeypatch.setattr(
        finder, "find_cities", lambda name: [BERLIN, {**BERLIN, "full_name": "Berlin, USA"}]
    )
    with pytest.raises(SystemExit, match=r"Which one.*\n  Berlin, Germany\n  Berlin, USA"):
        run(monkeypatch, "Two Berlins", "dentist")

    with pytest.raises(finder.SearchError) as problem:
        finder.choose_city(open_db(":memory:"), "Two Berlins")
    assert problem.value.cities == ["Berlin, Germany", "Berlin, USA"]

    def busy(name):
        raise finder.requests.ConnectionError("busy")

    monkeypatch.setattr(finder, "find_cities", busy)
    with pytest.raises(SystemExit, match="try again"):
        run(monkeypatch, "Berlin", "dentist")


def test_a_city_without_such_a_business(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(finder, "find_cities", lambda name: [BERLIN])
    monkeypatch.setattr(finder, "find_places", lambda area, tags: [])
    with pytest.raises(SystemExit, match="There is no toy shop in Berlin, Germany on the map"):
        run(monkeypatch, "Berlin", "toy shop")


def test_a_problem_with_overture_does_not_stop_the_search(monkeypatch, tmp_path, capsys):
    def broken(*args):
        raise ValueError("Overture did not answer")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(finder, "find_cities", lambda name: [BERLIN])
    monkeypatch.setattr(finder, "border", lambda where: [])
    monkeypatch.setattr(finder.overture, "find_more", broken)
    monkeypatch.setattr(
        finder,
        "find_places",
        lambda area, tags: [
            {"type": "node", "id": 1, "lat": 52.5, "lon": 13.4, "tags": {"name": "A"}}
        ],
    )
    run(monkeypatch, "Berlin", "dentist", "--overture")
    assert "Going on without Overture" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        run(monkeypatch, "Berlin", "--tag", "shop=toys", "--overture")


def test_an_old_answer_from_overture_is_asked_again(place, monkeypatch):
    old = place(id="overture/1", name="New Smile", other_names=[])
    del old["chain"]  # the first version did not save this
    db = open_db(":memory:")
    save(db, "overture area:1 dentist", [old])
    monkeypatch.setattr(finder, "find_cities", lambda name: [BERLIN])
    monkeypatch.setattr(
        finder,
        "find_places",
        lambda area, tags: [
            {"type": "node", "id": 1, "lat": 52.5, "lon": 13.4, "tags": {"name": "A"}}
        ],
    )
    monkeypatch.setattr(
        "business_finder.overture.find_more", lambda *args: [{**old, "chain": False}]
    )
    _, places = finder.find_businesses(
        db, "Berlin", "dentist", ["amenity=dentist"], with_overture=True
    )
    assert [row["name"] for row in places] == ["A", "New Smile"]


def test_with_email(monkeypatch, tmp_path, capsys):
    elements = [
        {
            "type": "node",
            "id": 1,
            "lat": 52.5,
            "lon": 13.4,
            "tags": {"name": "A", "email": "info@a.example"},
        },
        {"type": "node", "id": 2, "lat": 52.5, "lon": 13.4, "tags": {"name": "B"}},
    ]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(finder, "find_cities", lambda name: [BERLIN])
    monkeypatch.setattr(finder, "find_places", lambda area, tags: elements)
    run(monkeypatch, "Berlin", "dentist", "--no-websites", "--with-email")
    assert "Saved 1 businesses" in capsys.readouterr().out
    run(monkeypatch, "Berlin", "dentist", "--no-websites", "--limit", "1")
    run(monkeypatch, "Berlin", "dentist", "--no-websites")
    assert sorted(file.name for file in tmp_path.glob("results/*.csv")) == [
        "berlin-dentist-first-1.csv",
        "berlin-dentist-with-email.csv",
        "berlin-dentist.csv",
    ]


def test_json(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(finder, "find_cities", lambda name: [BERLIN])
    element = {"type": "node", "id": 1, "lat": 52.5, "lon": 13.4, "tags": {"name": "Café Ä"}}
    monkeypatch.setattr(finder, "find_places", lambda area, tags: [element])
    run(monkeypatch, "Berlin", "cafe", "--no-websites", "--json")
    assert "berlin-cafe.xlsx, .csv, .html and .json" in capsys.readouterr().out
    saved = json.loads((tmp_path / "results" / "berlin-cafe.json").read_text(encoding="utf-8"))
    assert saved["search"] == "Cafes in Berlin, Germany"
    assert "OpenStreetMap" in saved["sources"]["Data from"]
    [business] = saved["businesses"]
    assert (business["name"], business["latitude"]) == ("Café Ä", 52.5)


@pytest.mark.parametrize(
    "website, unsure, note, check",
    [
        ("https://smile.example", True, "the website no longer exists", "gone"),
        ("https://band.example", True, "the website no longer exists", "no website known"),
        ("https://band.example", False, "the website no longer exists", "gone"),  # from the map
        ("https://band.example", True, "the website did not answer", "could not check"),
    ],
)
def test_a_dead_website_of_somebody_else(place, monkeypatch, website, unsure, note, check):
    row = place(name="Smile", website=website, unsure_website=unsure, other_names=[])
    monkeypatch.setattr(
        finder,
        "visit_all",
        lambda websites: [(website, [{"note": note, "remarks": [], "read": False}])],
    )
    finder.check_websites(open_db(":memory:"), [row], progress=lambda *numbers: None)
    assert row["website_check"] == check
    assert bool(row["website"]) is (check != "no website known")


def test_the_files_say_who_is_closed(place, tmp_path):
    rows = [
        place(name="Open", website_check="gone"),
        place(name="Shut", website_check="gone", closed=True),
    ]
    save_excel(rows, finder.summarize("Test", rows), tmp_path / "a.xlsx")
    save_csv(rows, tmp_path / "a.csv")
    sheet = load_workbook(tmp_path / "a.xlsx")["Businesses"]
    header = [cell.value for cell in sheet[1]]
    column = header.index("Contact")
    assert [cell.value for cell in sheet[2]][column : column + 2] == [
        "Ready to contact",
        "Website is gone. It may be closed, or have a new website",
    ]
    assert [cell.value for cell in sheet[3]][column : column + 2] == [
        "Others",
        "Closed now. The map says so. It may open again",
    ]
    assert "Closed now" in (tmp_path / "a.csv").read_text(encoding="utf-8-sig")


def test_the_nearest_address_is_only_a_hint(tmp_path, place, monkeypatch):
    asked = []
    monkeypatch.setattr(
        "business_finder.finder.nearest_addresses",
        lambda some, country: asked.append(len(some)) or ["Main Street 2"] * len(some),
    )
    places = [place(id="a"), place(id="b", address="", latitude=52.6)]
    with closing(open_db(tmp_path / "finder.db")) as db:
        for _ in range(2):  # the second time, the answer is saved
            finder.add_nearest(db, places, "de")
    found = [(one["address"], one["nearest_address"]) for one in places]
    assert found == [("Main Street 1", ""), ("", "Main Street 2")]
    assert asked == [1]


def test_the_search_goes_on_without_the_nearest_address(tmp_path, place, monkeypatch):
    def busy(*args):
        raise requests.ConnectionError("busy")

    monkeypatch.setattr("business_finder.finder.nearest_addresses", busy)
    here = place(address="")
    with closing(open_db(tmp_path / "finder.db")) as db:
        finder.add_nearest(db, [here], "de")
    assert here["nearest_address"] == ""


def test_an_empty_official_list_proves_nothing(place, monkeypatch):
    """Then it is broken. It does not mean that every cafe in the city is closed."""
    use_register(monkeypatch, "gb", lambda *args: [])
    here, said = place(), []
    assert finder.add_register(open_db(":memory:"), LEEDS, "cafe", [here], [], said.append) == (
        [here],
        [],
    )
    assert "register" not in here and said[-1].endswith("it is empty")


def test_a_city_that_the_map_does_not_know_at_all(place, monkeypatch):
    """The official list can have businesses where the map has none."""
    monkeypatch.setattr(finder, "find_cities", lambda name: [{**BERLIN, "country": "gb"}])
    monkeypatch.setattr(finder, "find_places", lambda area, tags: [])
    new = place(id="overture/1", name="New Cafe", chain=False)
    monkeypatch.setattr(finder.overture, "find_more", lambda *args: [new])
    use_register(
        monkeypatch, "gb", lambda *args: [entry("1", ["New Cafe"], "Main Street 1", 52.5, 13.4)]
    )
    _, places = finder.find_businesses(
        open_db(":memory:"), "Berlin", "cafe", ["amenity=cafe"], say=lambda text: None
    )
    assert [row["name"] for row in places] == ["New Cafe"]


def test_what_came_from_the_old_website(place):
    """If you choose another website, its opening hours and the remark about the first one are gone."""
    db, here = (
        open_db(":memory:"),
        place(website="https://old.example", opening_hours="", other_names=[]),
    )
    here["found_by_name"] = "https://old.example"
    save(
        db,
        check_name(here),
        {
            "note": "",
            "remarks": [],
            "read": True,
            "problems": [],
            "email": "",
            "phone": "",
            "address": "",
            "postcode": "",
            "phone_status": "",
            "address_status": "",
            "email_status": "",
            "site_hours": "Mo 09:00-12:00",
        },
    )
    check_websites(db, [here], visit_websites=False)
    assert here["opening_hours"] and here["hours_from_website"] and "no map has" in here["remarks"]
    here["website"] = "https://new.example"
    check_websites(db, [here], visit_websites=False)
    assert "no map has" not in here["remarks"]


def test_the_register_is_read_for_every_kind(monkeypatch, place):
    """The list is only read around the businesses of one kind. Another kind can be farther out."""
    asked = []
    use_register(
        monkeypatch,
        "gb",
        lambda places, kind, say: (
            asked.append(kind) or [entry("1", ["Smile"], "Main Street 1", 52.5, 13.4)]
        ),
    )
    with closing(open_db(":memory:")) as db:
        for kind in "cafe", "bar", "cafe":
            finder.add_register(db, LEEDS, kind, [place()], [], lambda text: None)
    assert asked == ["cafe", "bar"]


def test_your_own_list_on_the_command_line(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "My clients.csv").write_text(
        "name,city\nSmile,Leeds\nTooth,Leeds", encoding="utf-8"
    )
    run(monkeypatch, "--list", "My clients.csv", "--limit", "1")
    assert "Saved 1 businesses" in capsys.readouterr().out
    assert (tmp_path / "results" / "my-clients-first-1.xlsx").is_file()
    with pytest.raises(SystemExit, match=r"Cannot read no\.csv"):
        run(monkeypatch, "--list", "no.csv")
    for words in ["--list", "a.csv", "Leeds"], []:
        with pytest.raises(SystemExit):
            run(monkeypatch, *words)


def test_several_cities_in_one_file(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)

    def find_cities(name):
        return (
            []
            if name.startswith("Berlni")
            else [{**BERLIN, "name": name, "inside": f"area:{name}"}]
        )

    def find_places(area, tags):
        tags = {"name": f"Cafe {area}"}
        return [{"type": "node", "id": len(area), "lat": 52.5, "lon": 13.4, "tags": tags}]

    monkeypatch.setattr(finder, "find_cities", find_cities)
    monkeypatch.setattr(finder, "find_places", find_places)
    run(monkeypatch, "Berlin; Berlni; Bonn", "cafe", "--no-websites", "--json")
    out = capsys.readouterr().out
    assert "Cannot find a city called Berlni" in out and "Saved 2 businesses" in out
    saved = json.loads((tmp_path / "results" / "berlin-bonn-cafe.json").read_text("utf-8"))
    assert saved["search"] == "Cafes in Berlin and Bonn, Germany"
    with pytest.raises(SystemExit, match="None of these cities"):
        run(monkeypatch, "Berlni; Berlni 2", "cafe", "--no-websites")
