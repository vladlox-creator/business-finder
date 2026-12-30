import io
import json
import re
import sqlite3

import pytest
from openpyxl import load_workbook
from werkzeug.test import Client

from app import create_app, in_folder
from appdata import open_app_db, save_search


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBS_DB", str(tmp_path / "jobs.db"))
    return create_app(tmp_path).test_client()


@pytest.fixture
def number(tmp_path, place):
    """A saved search with one business that has a dangerous name."""
    db = open_app_db(tmp_path / "app.db")
    city = {"name": "Berlin", "country_name": "Germany", "full_name": "Berlin, Germany"}
    number = save_search(db, city, "dentist", [place(name="</script><script>alert(1)</script>")], finished=True)
    db.close()
    return number


def post(client, address, **form):
    return client.post(address, data=form, headers={"Origin": "http://localhost"})


def test_the_start_page(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "car repair" in page.text and "Nothing here yet" in page.text
    assert "script-src 'self'" in page.headers["Content-Security-Policy"]


def test_other_websites_cannot_use_the_app(client, monkeypatch):
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 403
    monkeypatch.setenv("APP_HOST", "finder.example")
    assert client.get("/", headers={"Host": "finder.example"}).status_code == 200
    assert client.post("/").status_code == 403
    assert client.post("/", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/", headers={"Origin": "http://localhost"}).status_code == 405  # allowed, but not a form


def test_a_search_from_the_form(client, monkeypatch):
    background, started = client.application.extensions["background"], []
    monkeypatch.setattr(background, "start", lambda *words: started.append(words))
    assert post(client, "/search", city="  Leeds,  UK ", kind="vet").status_code == 302
    assert post(client, "/search", city="Leeds", kind="vet", overture="on").status_code == 302
    assert started == [("Leeds, UK", "vet", False), ("Leeds", "vet", True)]
    assert post(client, "/search", city=" ", kind="vet").status_code == 400
    assert post(client, "/search", city="Leeds", kind="spaceship").status_code == 400


def test_the_progress(client):
    background = client.application.extensions["background"]
    background.show(running=True, message="Checking websites", done=3, total=9)
    assert client.get("/progress").json["done"] == 3
    assert "Stop</button>" in client.get("/").text
    post(client, "/stop")
    assert background.stopping.is_set()
    background.show(running=False, error="Which one?", cities=["Berlin, Germany"], kind="vet")
    page = client.get("/").text
    assert "Which one?" in page and 'value="Berlin, Germany"' in page and "Stop</button>" not in page


def test_the_results(client, number):
    assert f'href="/search/{number}"' in client.get("/").text
    page = client.get(f"/search/{number}").text
    assert "<script>alert" not in page
    [place] = json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1])
    assert place["name"] == "</script><script>alert(1)</script>"
    assert "stopped early" not in page
    assert client.get("/search/99").status_code == 404


def test_the_excel_file(client, number):
    answer = client.get(f"/search/{number}/excel")
    assert "dentist-in-berlin-germany.xlsx" in answer.headers["Content-Disposition"]
    assert load_workbook(io.BytesIO(answer.data))["Businesses"]["A2"].value.startswith("</script>")


def test_one_business(client, number):
    page = client.get("/business/node/1").text
    assert "Main Street 1" in page and "<script>alert" not in page
    assert client.get("/business/node/2").status_code == 404

    answer = post(client, "/business/node/1", status="contacted", note=" Call Kim ", next_contact="2027-01-07")
    page = client.get(answer.headers["Location"]).text
    assert "Saved" in page and "Call Kim</textarea>" in page and 'value="contacted" selected' in page
    assert post(client, "/business/node/1", status="friend").status_code == 400
    assert post(client, "/business/node/1", status="new", next_contact="soon").status_code == 400
    assert '"status": "contacted"' in client.get(f"/search/{number}").text
    post(client, "/business/node/1", status="")
    assert "Call Kim" not in client.get("/business/node/1").text


def test_my_list(client, number):
    assert "Nobody is on your list yet" in client.get("/my-list").text
    post(client, "/business/node/1", status="contacted", note="<b>Kim</b>", next_contact="2020-01-07")
    page = client.get("/my-list").text
    assert 'href="/business/node/1"' in page and "Contact now, planned for 2020-01-07" in page
    assert "&lt;b&gt;Kim" in page and "<details>" not in page
    post(client, "/business/node/1", status="do not contact")
    assert "<details>" in client.get("/my-list").text


def test_the_demo_saves_nothing(tmp_path, number):
    client = create_app(tmp_path, demo=True).test_client()
    page = client.get("/business/node/1").text
    assert "This is a demo" in page and "disabled>Save</button>" in page
    assert post(client, "/business/node/1", status="new").status_code == 403
    assert "Excel" not in client.get(f"/search/{number}").text


def test_the_work_page(client):
    assert "No projects yet" in client.get("/work").text
    answer = post(client, "/work", title=" Fix  my <shop>", link="https://jobs.example/1", price="200 EUR")
    assert answer.headers["Location"] == "/work#project-1"
    assert "Fix my &lt;shop&gt;" in client.get("/work").text
    assert post(client, "/work", title="Bad", link="javascript:alert(1)").status_code == 400

    post(client, "/work/1", status="applied", note="Sent two examples", next_step="2020-01-04")
    page = client.get("/work").text
    assert "Do it now, planned for 2020-01-04" in page and "Sent two examples</p>" in page
    assert post(client, "/work/1", status="friend").status_code == 400
    assert post(client, "/work/1", status="won", next_step="soon").status_code == 400
    post(client, "/work/1", status="")
    assert "No projects yet" in client.get("/work").text


def test_jobs_from_job_scraper(client, tmp_path):
    assert "Job Scraper" not in client.get("/work").text
    db = sqlite3.connect(tmp_path / "jobs.db")
    with db:
        db.execute("CREATE TABLE jobs (source, title, company, location, remote, skills, tags, posted_at, url, "
                   "still_listed)")
        db.execute("INSERT INTO jobs VALUES ('Site', 'Web <designer>', 'Acme', 'Rome', 1, NULL, NULL, '2026-12-01', "
                   "'https://jobs.example/7', 1)")
    db.close()
    page = client.get("/work?words=rome&remote=on").text
    assert "Web &lt;designer&gt;" in page and ">1 job." in page
    post(client, "/work", title="Web designer, Acme", link="https://jobs.example/7")
    assert "in my projects" in client.get("/work").text
    assert "0 jobs" in client.get("/work?words=paris").text


def test_the_app_can_live_in_a_folder_of_a_website(client, number):
    client.application.extensions["background"].show(running=True, cities=["Berlin, Germany"])
    post(client, "/work", title="Shop", link="https://jobs.example/1")
    for address in "/", "/my-list", "/work", f"/search/{number}", "/business/node/1":
        page = client.get(address, base_url="http://localhost/finder").text
        own = re.findall(r'(?:href|src|action)="(/[^"]*)"', page)
        assert len(own) > 5 and all(link.startswith("/finder/") for link in own), address
        assert 'data-root="/finder"' in page
    answer = client.post("/stop", base_url="http://localhost/finder", headers={"Origin": "http://localhost"})
    assert answer.headers["Location"] == "/finder/"


def test_in_folder(client):
    app = client.application
    assert in_folder(app, "") is app
    website = Client(in_folder(app, "/finder"))
    assert website.get("/finder/").status_code == 200
    assert website.get("/").status_code == 404
    assert website.get("/finders/").status_code == 404
