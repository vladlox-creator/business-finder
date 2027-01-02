import io
import json
import re
import sqlite3
from contextlib import closing
from datetime import date

import pytest
from openpyxl import load_workbook
from test_finder import BERLIN, result
from werkzeug.test import Client

from business_finder.app import ERRORS, create_app, day, in_folder, when
from business_finder.appdata import my_list, open_app_db, own_websites, save_search


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBS_DB", str(tmp_path / "jobs.db"))
    return create_app(tmp_path).test_client()


@pytest.fixture
def number(tmp_path, place):
    """A saved search with one business that has a dangerous name."""
    db = open_app_db(tmp_path / "app.db")
    city = {"name": "Berlin", "country_name": "Germany", "full_name": "Berlin, Germany"}
    number = save_search(
        db, city, "dentist", [place(name="</script><script>alert(1)</script>")], finished=True
    )
    db.close()
    return number


def post(client, address, **form):
    return client.post(address, data=form, headers={"Origin": "http://localhost"})


def test_the_start_page(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "car repair" in page.text and "Nothing here yet" in page.text
    assert "script-src 'self'" in page.headers["Content-Security-Policy"]
    assert page.headers["Cache-Control"] == "no-store"  # going back must show the new status


def test_other_websites_cannot_use_the_app(client, monkeypatch):
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 403
    monkeypatch.setenv("APP_HOST", "finder.example")
    assert client.get("/", headers={"Host": "finder.example"}).status_code == 200
    assert client.post("/").status_code == 403
    assert client.post("/", headers={"Origin": "https://evil.example"}).status_code == 403
    assert (
        client.post("/", headers={"Origin": "http://localhost"}).status_code == 405
    )  # allowed, but not a form


def test_a_search_from_the_form(client, monkeypatch):
    background, started = client.application.extensions["background"], []
    monkeypatch.setattr(background, "start", lambda *words: started.append(words) or True)
    assert post(client, "/search", city="  Leeds,  UK ", kind="vet").status_code == 302
    assert started == [("Leeds, UK", "vet", False)]
    assert post(client, "/search", city=" ", kind="vet").status_code == 400
    assert post(client, "/search", city="Leeds", kind="spaceship").status_code == 400


def test_a_second_search_has_to_wait(client):
    background = client.application.extensions["background"]
    background.show(running=True, city="Bristol", kind="cafe")
    page = client.get(
        post(client, "/search", city="Leeds & York", kind="vet").headers["Location"]
    ).text
    assert "The search for Bristol is still running. Stop it or wait." in page
    assert 'value="Leeds &amp; York"' in page and '<option value="vet" selected>' in page
    background.show(running=False)
    assert "still running" not in client.get("/?city=Leeds&kind=vet").text


def test_check_again_and_delete(client, number, monkeypatch):
    background, started = client.application.extensions["background"], []
    monkeypatch.setattr(background, "start", lambda *words: started.append(words) or True)
    page = client.get(f"/search/{number}").text
    form = dict(re.findall(r'type="hidden" name="(city|kind|again)" value="([^"]*)"', page))
    post(client, "/search", **form)
    assert started == [("Berlin, Germany", "dentist", True)]
    background.show(running=True, search=number)
    assert post(client, f"/search/{number}/delete").status_code == 409
    background.show(running=False)
    assert post(client, f"/search/{number}/delete").status_code == 302
    assert client.get(f"/search/{number}").status_code == 404
    assert "Nothing here yet" in client.get("/").text and background.now()["search"] is None


def test_work_is_in_the_menu_only_if_it_has_something(client, tmp_path):
    assert ">Work</a>" not in client.get("/").text and ">My list</a>" in client.get("/").text
    assert client.get("/work").status_code == 200  # the page itself is still there
    post(client, "/work", title="A form", link="https://a.example/1")
    assert ">Work</a>" in client.get("/").text


def test_the_progress(client):
    background = client.application.extensions["background"]
    background.show(running=True, message="Checking websites", done=3, total=9)
    assert client.get("/progress").json["done"] == 3
    assert "Stop</button>" in client.get("/").text
    post(client, "/stop")
    assert background.stopping.is_set()
    background.show(running=False, error="Which one?", cities=["Berlin, Germany"], kind="vet")
    page = client.get("/").text
    assert (
        "Which one?" in page and 'value="Berlin, Germany"' in page and "Stop</button>" not in page
    )


def test_the_results(client, number):
    assert f'href="/search/{number}"' in client.get("/").text
    page = client.get(f"/search/{number}").text
    assert "<script>alert" not in page
    [place] = json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1])
    assert place["name"] == "</script><script>alert(1)</script>"
    assert "stopped early" not in page
    assert client.get("/search/99").status_code == 404


def test_the_list_says_why_and_how(tmp_path, client, place):
    db = open_app_db(tmp_path / "app.db")
    city = {"name": "Berlin", "country_name": "Germany", "full_name": "Berlin, Germany"}
    number = save_search(
        db,
        city,
        "dentist",
        [
            place(id="node/2", name="Good"),
            place(
                id="node/3",
                name="Small",
                website_check="small fixes",
                website_points=8,
                website_problems="no useful title",
            ),
            place(
                id="node/4",
                name="Bad",
                website_check="needs work",
                website_points=55,
                phone="030 1234567, 0800 SMILE",
                email="info@smile.example?bcc=x@evil.example",
                website_problems="no version for phones; no secure connection",
            ),
        ],
        finished=True,
    )
    db.close()
    page = client.get(f"/search/{number}").text
    places = json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1])
    assert [place["name"] for place in places] == ["Bad", "Small", "Good"]
    assert [place["group"] for place in places] == ["ready", "skipped", "skipped"]
    assert 'data-name="ready to contact"><b>1<' in client.get("/").text
    post(client, "/business/node/4", status="do not contact")
    assert '"group": "ready"' not in client.get(f"/search/{number}").text
    assert 'data-name="ready to contact"><b>0<' in client.get("/").text
    assert (
        places[0]["reason"] == "No version for phones"
        and places[0]["detail"] == "No secure connection"
    )
    assert (
        places[0]["phone"] == "030 1234567"
        and places[0]["call"] == "tel:0301234567"
        and places[0]["write"] == ""
    )
    page = client.get("/business/node/4").text
    assert 'href="tel:0301234567"' in page and "mailto:" not in page and "points" not in page
    assert "shows it tiny" in page


def test_dates():
    today = date(2026, 12, 30)
    days = ("2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31", "2027-01-08")
    assert [when(text, today) for text in days] == [
        "2 days late",
        "1 day late",
        "Today",
        "Tomorrow",
        "8 January 2027",
    ]
    assert day("2026-12-05T10:00:00", today) == "5 December"


def test_every_error_has_a_way_back(client):
    for answer in (
        client.get("/nothing"),
        post(client, "/search", city="", kind="vet"),
        client.post("/search"),
    ):
        assert answer.status_code in ERRORS
        assert ERRORS[answer.status_code] in answer.text and 'href="/"' in answer.text


def test_the_excel_file(client, number):
    assert post(client, f"/search/{number}/excel", ids="node/99").status_code == 400
    answer = post(client, f"/search/{number}/excel", ids="node/1 node/99")
    assert "dentists-in-berlin-germany.xlsx" in answer.headers["Content-Disposition"]
    sheet = load_workbook(io.BytesIO(answer.data))["Businesses"]
    assert sheet["A2"].value.startswith("</script>") and sheet.max_row == 2
    assert {"Name", "Website check", "Opening hours"} <= {cell.value for cell in sheet[1]}


@pytest.mark.parametrize(
    "city, name",
    [
        ("Łódź", "dentists-in-lodz-germany.xlsx"),
        ("Београд", "dentists-in-%D0%B1%D0%B5%D0%BE%D0%B3%D1%80%D0%B0%D0%B4"),
    ],
)
def test_the_file_name_of_every_city(client, tmp_path, place, city, name):
    with closing(open_app_db(tmp_path / "app.db")) as db:
        number = save_search(
            db, {**BERLIN, "name": city}, "dentist", [{**place(), "other_names": []}], finished=True
        )
    header = post(client, f"/search/{number}/excel", ids="node/1").headers["Content-Disposition"]
    assert name in header


def test_one_business(client, number):
    page = client.get("/business/node/1").text
    assert "Main Street 1" in page and "<script>alert" not in page
    assert client.get("/business/node/2").status_code == 404

    answer = post(
        client, "/business/node/1", status="contacted", note=" Call Kim ", next_contact="2027-01-07"
    )
    page = client.get(answer.headers["Location"]).text
    assert (
        "Saved" in page and "Call Kim</textarea>" in page and 'value="contacted" selected' in page
    )
    post(client, "/business/node/1", status="interested")  # the list sends only the status
    page = client.get("/business/node/1").text
    assert (
        "Call Kim</textarea>" in page
        and 'value="2027-01-07"' in page
        and 'value="interested" selected' in page
    )
    assert post(client, "/business/node/1", status="friend").status_code == 400
    assert post(client, "/business/node/1", status="new", next_contact="soon").status_code == 400
    assert '"status": "interested"' in client.get(f"/search/{number}").text
    post(client, "/business/node/1", status="")
    assert "Call Kim" not in client.get("/business/node/1").text


def test_the_proof_is_one_click_away(client, tmp_path, place):
    rows = [
        place(id="node/1", website_check="broken", website_note="x", checked_on="2026-12-31"),
        place(id="node/2", website_check="gone", website_note="x", checked_on="2026-12-31"),
        place(id="node/3", website="", website_check="no website known"),
        place(id="node/4", website="javascript:alert(1)", website_check="broken", website_note="x"),
    ]
    with closing(open_app_db(tmp_path / "app.db")) as db:
        number = save_search(db, BERLIN, "dentist", rows, finished=True)
    page = client.get(f"/search/{number}").text
    shown = json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1])
    links = {row["id"]: [text for text, _ in row["links"]] for row in shown}
    assert links == {
        "node/1": ["Open the website", "Search the web"],
        "node/2": ["Search the web"],
        "node/3": ["Search the web"],
        "node/4": ["Search the web"],
    }
    pages = [client.get(f"/business/node/{row}").text for row in (1, 2, 3)]
    assert ["Copy the facts" in page and "Checked on 31 December" in page for page in pages] == [
        True,
        True,
        False,
    ]


def test_a_website_that_you_found(client, tmp_path, place, monkeypatch):
    checked = []

    def visit_all(websites):
        checked.extend(websites)
        return ((website, [result(problems=["no version for phones"])]) for website in websites)

    monkeypatch.setattr("business_finder.finder.visit_all", visit_all)
    row = {**place(website="", website_check="no website known"), "other_names": []}
    with closing(open_app_db(tmp_path / "app.db")) as db:
        save_search(db, BERLIN, "dentist", [row], finished=True)
    page = client.get("/business/node/1").text
    assert (
        "https://www.google.com/search?q=Smile+Dental" in page
        and "Did you find another website?" in page
    )
    post(client, "/business/node/1", status="new", note="Call Kim")
    assert post(client, "/business/node/1/website", website="smile.example").status_code == 302
    page = client.get("/business/node/1").text
    assert (
        checked == ["https://smile.example"]
        and "No version for phones" in page
        and "Call Kim" in page
    )
    with closing(open_app_db(tmp_path / "app.db")) as db:
        assert own_websites(db) == {"node/1": "https://smile.example"}
    for wrong in "not a website", "", "  ":
        assert post(client, "/business/node/1/website", website=wrong).status_code == 400
    assert post(client, "/business/node/1/website").status_code == 400
    assert "No version for phones" in client.get("/business/node/1").text  # nothing changed
    post(client, "/business/node/1/website", map="on")
    page = client.get("/business/node/1").text
    assert (
        "No website on the map" in page
        and "You chose this website" not in page
        and "Call Kim" in page
    )
    assert (
        post(client, "/business/node/1/website", map="on").status_code == 400
    )  # there is nothing to go back to
    client.application.extensions["background"].show(running=True)
    assert post(client, "/business/node/1/website", website="smile.example").status_code == 409


def test_the_opening_hours_of_a_wrong_website_go_away(client, tmp_path, place, monkeypatch):
    monkeypatch.setattr(
        "business_finder.finder.visit_all",
        lambda websites: ((website, [result(problems=[])]) for website in websites),
    )
    rows = [
        {**place(id=f"node/{number}", opening_hours="Mo 09:00-12:00"), "other_names": [], **more}
        for number, more in ((1, {"hours_from_website": True}), (2, {}))
    ]
    with closing(open_app_db(tmp_path / "app.db")) as db:
        save_search(db, BERLIN, "dentist", rows, finished=True)
    for number, stays in (1, False), (2, True):  # the second one has them from the map
        post(client, f"/business/node/{number}/website", website="new.example")
        assert ("Mo 09:00-12:00" in client.get(f"/business/node/{number}").text) is stays


def test_others_start_with_small_fixes_and_a_chain_is_your_decision(client, tmp_path, place):
    rows = [
        place(id="node/1", name="Good"),
        place(id="node/2", name="Costa", website_check="gone", chain=True),
        place(id="node/3", name="Refused", website_check="broken", website_note="x"),
        place(
            id="node/4",
            name="Twin",
            website_check="no website known",
            namesake="https://twin.example",
        ),
        place(id="node/5", name="Slow", website_check="could not check"),
        place(
            id="node/6",
            name="Arcotel",
            website_check="needs work",
            website_problems="no version for phones",
        ),
        place(
            id="node/7",
            name="Small",
            website_check="small fixes",
            website_problems="no useful title",
        ),
    ]
    with closing(open_app_db(tmp_path / "app.db")) as db:
        number = save_search(db, BERLIN, "dentist", rows, finished=True)
    post(client, "/business/node/3", status="do not contact")

    def groups():
        page = client.get(f"/search/{number}").text
        shown = json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1])
        return [
            [place["name"] for place in shown if place["group"] == name]
            for name in ("ready", "skipped")
        ]

    assert groups() == [["Arcotel"], ["Small", "Slow", "Good", "Twin", "Costa", "Refused"]]
    post(client, "/business/node/6/chain", chain="on")
    post(client, "/business/node/2/chain")
    assert groups() == [["Costa"], ["Small", "Slow", "Good", "Twin", "Arcotel", "Refused"]]
    assert "Part of a chain" in client.get("/business/node/6").text


def test_a_wrong_website_can_be_taken_back(client, tmp_path, place, monkeypatch):
    monkeypatch.setattr(
        "business_finder.finder.visit_all",
        lambda websites: ((website, [result()]) for website in websites),
    )
    with closing(open_app_db(tmp_path / "app.db")) as db:
        save_search(db, BERLIN, "dentist", [{**place(), "other_names": []}], finished=True)
    for website in "wrong.example", "wrong-too.example":
        post(client, "/business/node/1/website", website=website)
    page = client.get("/business/node/1").text
    assert (
        'href="https://wrong-too.example"' in page and "The map has https://smile.example" in page
    )
    post(client, "/business/node/1/website", map="on")
    page = client.get("/business/node/1").text
    assert 'href="https://smile.example"' in page and "wrong" not in page
    with closing(open_app_db(tmp_path / "app.db")) as db:
        assert own_websites(db) == {}


@pytest.mark.parametrize(
    "found, asks",
    [
        ({"phone_status": "confirmed on the website"}, False),
        ({"phone_status": "from the map only", "address_status": "different on the website"}, True),
        (
            {
                "phone": "",
                "phone_status": "",
                "address": "Side Street 9",
                "address_status": "from the website",
            },
            False,
        ),
        ({"read": False, "note": "the website did not answer"}, False),
    ],
)
def test_a_website_of_somebody_else(client, tmp_path, place, monkeypatch, found, asks):
    monkeypatch.setattr(
        "business_finder.finder.visit_all",
        lambda websites: ((website, [result(**found)]) for website in websites),
    )
    with closing(open_app_db(tmp_path / "app.db")) as db:
        save_search(db, BERLIN, "dentist", [{**place(), "other_names": []}], finished=True)
    answer = post(client, "/business/node/1/website", website="other.example")
    assert ("Is it the right one?" in client.get(answer.headers["Location"]).text) is asks
    assert "Is it the right one?" not in client.get("/business/node/1").text  # after "Keep"


def test_after_a_contact_there_is_a_next_date(tmp_path, number):
    now = [date(2026, 12, 31)]
    client = create_app(tmp_path, today=lambda: now[0]).test_client()

    def saved_date():
        with closing(open_app_db(tmp_path / "app.db")) as db:
            return [row["next_contact"] for row in my_list(db)]

    post(client, "/business/node/1", status="contacted")
    assert saved_date() == ["2027-01-07"]
    post(client, "/business/node/1", next_contact="2027-02-01")
    post(client, "/business/node/1", status="interested")
    post(client, "/business/node/1", status="contacted")
    assert saved_date() == ["2027-02-01"]  # your own date stays
    now[0] = date(2027, 1, 31)
    page = client.get("/my-list").text
    assert (
        page.index('data-group="to do"')
        < page.index("Tomorrow")
        < page.index('data-group="waiting"')
    )
    post(client, "/business/node/1", next_contact="")
    assert saved_date() == [""]


@pytest.mark.parametrize("typed", [{"note": "Call Anna"}, {"next_contact": "2027-02-01"}])
def test_a_note_or_a_date_without_a_status_is_not_lost(client, tmp_path, number, typed):
    post(client, "/business/node/1", **{"status": "", "note": "", "next_contact": "", **typed})
    with closing(open_app_db(tmp_path / "app.db")) as db:
        [row] = my_list(db)
    assert row["status"] == "new" and next(iter(typed.values())) in (
        row["note_of_mine"],
        row["next_contact"],
    )
    post(
        client, "/business/node/1", status="", note="Call Anna"
    )  # "Not on my list (deletes the notes)"
    assert "Nobody is on your list yet" in client.get("/my-list").text


def test_saving_nothing_changes_nothing(client, number):
    post(client, "/business/node/1", status="", note=" ", next_contact="")
    assert "Nobody is on your list yet" in client.get("/my-list").text


def test_my_list(client, number):
    assert "Nobody is on your list yet" in client.get("/my-list").text
    post(
        client, "/business/node/1", status="contacted", note="<b>Kim</b>", next_contact="2020-01-07"
    )
    page = client.get("/my-list").text
    assert 'href="/business/node/1"' in page and " days late</b>" in page
    assert "&lt;b&gt;Kim" in page and 'href="tel:+4930123456"' in page
    assert 'value="to do" checked' in page
    post(client, "/business/node/1", status="do not contact")
    page = client.get("/my-list").text
    assert 'value="closed" checked' in page and "tel:" not in page


def test_the_demo_saves_nothing(tmp_path, number):
    client = create_app(tmp_path, demo=True).test_client()
    page = client.get("/business/node/1").text
    assert "This is a demo" in page and "disabled>Save</button>" in page
    assert post(client, "/business/node/1", status="new").status_code == 403
    assert "Excel" not in client.get(f"/search/{number}").text


def test_the_work_page(client):
    assert "No projects yet" in client.get("/work").text
    answer = post(
        client, "/work", title=" Fix  my <shop>", link="https://jobs.example/1", price="200 EUR"
    )
    assert answer.headers["Location"] == "/work#project-1"
    assert "Fix my &lt;shop&gt;" in client.get("/work").text
    assert post(client, "/work", title="Bad", link="javascript:alert(1)").status_code == 400

    post(client, "/work/1", status="applied", note="Sent two examples", next_step="2020-01-04")
    page = client.get("/work").text
    assert " days late</b>" in page and "Sent two examples</span>" in page
    assert post(client, "/work/1", status="friend").status_code == 400
    assert post(client, "/work/1", status="won", next_step="soon").status_code == 400
    post(client, "/work/1", status="")
    assert "No projects yet" in client.get("/work").text


def test_jobs_from_job_scraper(client, tmp_path):
    assert "Job Scraper" not in client.get("/work").text
    db = sqlite3.connect(tmp_path / "jobs.db")
    with db:
        db.execute(
            "CREATE TABLE jobs (source, title, company, location, remote, skills, tags, posted_at, url, "
            "still_listed)"
        )
        db.execute(
            "INSERT INTO jobs VALUES ('Site', 'Web <designer>', 'Acme', 'Rome', 1, NULL, NULL, '2026-12-01', "
            "'https://jobs.example/7', 1)"
        )
    db.close()
    page = client.get("/work?words=rome&remote=on").text
    assert "Web &lt;designer&gt;" in page and ">1 job." in page
    post(client, "/work", title="Web designer, Acme", link="https://jobs.example/7")
    assert "In my projects" in client.get("/work").text
    assert "0 jobs" in client.get("/work?words=paris").text


def test_the_app_can_live_in_a_folder_of_a_website(client, number):
    client.application.extensions["background"].show(running=True, cities=["Berlin, Germany"])
    post(client, "/work", title="Shop", link="https://jobs.example/1")
    for address in "/", "/my-list", "/work", f"/search/{number}", "/business/node/1":
        page = client.get(address, base_url="http://localhost/finder").text
        own = re.findall(r'(?:href|src|action)="(/[^"]*)"', page)
        assert len(own) > 5 and all(link.startswith("/finder/") for link in own), address
        assert 'data-root="/finder"' in page
    answer = client.post(
        "/stop", base_url="http://localhost/finder", headers={"Origin": "http://localhost"}
    )
    assert answer.headers["Location"] == "/finder/"


def test_in_folder(client):
    app = client.application
    assert in_folder(app, "") is app
    website = Client(in_folder(app, "/finder"))
    assert website.get("/finder/").status_code == 200
    assert website.get("/").status_code == 404
    assert website.get("/finders/").status_code == 404


def send_list(client, name, data):
    form = {"file": (io.BytesIO(data), name)}
    return client.post("/list", data=form, headers={"Origin": "http://localhost"})


def test_your_own_list(client, monkeypatch):
    monkeypatch.setattr(
        "business_finder.finder.visit_all",
        lambda websites: [(website, [result()]) for website in websites],
    )
    data = b"name,website,city\nSmile <b>,smile.example,Leeds\nNo Website,,Leeds"
    assert send_list(client, "my list.csv", data).status_code == 302
    client.application.extensions["background"].thread.join(10)
    page = client.get("/").text
    assert (
        "Your list: my list" in page and "Ready in" in page and re.search(r", in \d+ s</td>", page)
    )
    page = client.get("/search/1").text
    assert "Check again" not in page and "No website in your list" in page
    place = json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1])[0]
    page = client.get(f"/business/{place['id']}")
    assert page.status_code == 200 and "<b>,smile" not in page.text
    saved = post(client, "/search/1/excel", ids=place["id"])
    sheet = load_workbook(io.BytesIO(saved.data))["Businesses"]
    header = [cell.value for cell in sheet[1]]
    assert sheet.cell(2, header.index("Latitude") + 1).value is None


def test_a_list_that_cannot_be_read(client):
    page = send_list(client, "a.csv", b"money\n5")
    assert page.status_code == 400 and "No column with the name" in page.text
    assert client.post("/list", headers={"Origin": "http://localhost"}).status_code == 400
    page = send_list(client, "a.csv", b"x" * 5_000_001)
    assert page.status_code == 413 and "up to 5 MB" in page.text


def test_a_list_has_to_wait_too(client):
    client.application.extensions["background"].show(running=True, city="Bristol", kind="cafe")
    answer = send_list(client, "a.csv", b"name\nSmile")
    page = client.get(answer.headers["Location"]).text
    assert "The search for Bristol is still running" in page
