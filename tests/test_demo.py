import json
import re

from demo import CAFES, HAIRDRESSERS, ROOT, build


def test_every_link_in_the_demo_works(tmp_path):
    assert build(tmp_path / "demo") == len(CAFES) + len(HAIRDRESSERS) + 5
    pages = list((tmp_path / "demo").rglob("*.html"))
    for page in pages:
        text = page.read_text(encoding="utf-8")
        assert "All businesses in it are invented" in text
        for link in re.findall(r'(?:href|src)="(/[^"]*)"(?! hidden)', text):
            assert link.startswith(ROOT), link
            file = tmp_path / "demo" / link.removeprefix(ROOT).strip("/")
            assert file.is_file() or (file / "index.html").is_file(), link


def test_the_demo_has_every_kind_of_result(tmp_path):
    build(tmp_path / "demo")
    page = (tmp_path / "demo/search/1/index.html").read_text(encoding="utf-8")
    places = json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1])
    assert {place["website_check"] for place in places} == {
        "gone", "needs work", "only social media", "small fixes", "fine", "no website known", "could not check"}
    assert all(place["email"].endswith(".example") for place in places if place["email"])
    assert {place["name"]: place["status"] for place in places}["Velvet Crumpet"] == "do not contact"
