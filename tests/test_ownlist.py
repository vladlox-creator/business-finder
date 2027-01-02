import io

import pytest
from openpyxl import Workbook

from business_finder import finder, ownlist
from business_finder.check import LIST_ONLY
from business_finder.ownlist import read_list
from business_finder.storage import open_db

CSV = """Firmenname;Straße;PLZ;Ort;Land;Telefon;E-Mail;Webseite;Umsatz
Café Müller;Ring 5;8010;Graz;Österreich;+43 316 123;info@mueller.example;www.mueller.example;9
;Ring 6;8010;Graz;;;;;
Bar Nord;;;Graz;at;;;;
Bar Nord;;;Graz;at;;;;
"""


def excel(rows):
    book, file = Workbook(), io.BytesIO()
    for row in rows:
        book.active.append(row)
    book.save(file)
    return file.getvalue()


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
def test_a_csv_file(encoding):
    cafe, bar = read_list("list.csv", CSV.encode(encoding))
    assert (cafe["name"], cafe["address"], cafe["postcode"]) == ("Café Müller", "Ring 5", "8010")
    assert (cafe["city"], cafe["country"]) == ("Graz", "at")
    assert cafe["website"] == "https://www.mueller.example"
    assert cafe["map_email"] == "info@mueller.example"
    assert bar["name"] == "Bar Nord" and bar["id"] != cafe["id"]  # the same line twice is one


def test_an_excel_file():
    data = excel([["Name", "Zip code", "Phone"], ["Smile", 10115.0, 30123456], [None, None, None]])
    [place] = read_list("My list.XLSX", data)
    assert (place["name"], place["postcode"], place["phone"]) == ("Smile", "10115", "30123456")


@pytest.mark.parametrize(
    "name, data, problem",
    [
        ("a.csv", b"Umsatz;Jahr\n5;2026", "No column with the name"),
        ("a.csv", b"", "No column with the name"),
        ("a.csv", b"name\n", "no businesses"),
        ("a.csv", b"name\nA\nB\nC\n", "up to 2"),
        ("a.xlsx", b"PK this is not Excel", "cannot be read"),
    ],
)
def test_files_that_do_not_work(monkeypatch, name, data, problem):
    monkeypatch.setattr(ownlist, "MOST_ROWS", 2)
    with pytest.raises(ValueError, match=problem):
        read_list(name, data)


def test_a_file_that_unpacks_to_something_huge(monkeypatch):
    monkeypatch.setattr(ownlist, "MOST_BYTES", 100)
    with pytest.raises(ValueError, match="too big"):
        read_list("a.xlsx", excel([["name"], ["A"]]))


def test_the_check_says_your_list_and_not_the_map(monkeypatch):
    places = read_list("list.csv", CSV.encode())
    read = {"read": True, "problems": [], "note": "", "email": "", "phone": "+43 316 123"}
    status = {"phone_status": "from the map only", "address_status": "", "email_status": ""}
    result = {**read, **status, "remarks": ["the map has the email a@b.example"]}
    monkeypatch.setattr(finder, "visit_all", lambda websites: [(one, [result]) for one in websites])
    finder.check_websites(open_db(":memory:"), places, progress=lambda *numbers: None)
    assert places[0]["phone_status"] == LIST_ONLY
    assert places[0]["remarks"] == "your list has the email a@b.example"
    assert places[1]["website_check"] == "no website known"
