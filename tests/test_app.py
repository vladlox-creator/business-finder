import pytest

from app import create_app


@pytest.fixture
def client(tmp_path):
    return create_app(tmp_path).test_client()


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
