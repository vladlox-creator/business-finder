import pytest

from app import create_app


@pytest.fixture
def client(tmp_path):
    return create_app(tmp_path).test_client()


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
