import json
import re
from collections import Counter

import pytest

from demo import CAFES, HAIRDRESSERS, ROOT, build, build_report


def test_every_link_in_the_demo_works(tmp_path):
    assert build(tmp_path / "demo") == len(CAFES) + len(HAIRDRESSERS) + 5
    pages = list((tmp_path / "demo").rglob("*.html"))
    for page in pages:
        text = page.read_text(encoding="utf-8")
        assert "All businesses in it are invented" in text
        for link in re.findall(r'(?:href|src)="(/[^"]*)"(?! hidden)', text):
            assert link.startswith(ROOT), link
            file = tmp_path / "demo" / link.partition("#")[0].removeprefix(ROOT).strip("/")
            assert file.is_file() or (file / "index.html").is_file(), link


def test_the_demo_has_every_kind_of_result(tmp_path):
    build(tmp_path / "demo")
    page = (tmp_path / "demo/search/1/index.html").read_text(encoding="utf-8")
    places = json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1])
    assert {place["website_check"] for place in places} == {
        "gone",
        "needs work",
        "only on another platform",
        "small fixes",
        "no problem found",
        "no website known",
        "could not check",
        "broken",
    }
    assert all(place["email"].endswith(".example") for place in places if place["email"])
    groups = Counter(place["group"] for place in places)
    # Close to a real search for cafes in Norwich: 14 ready, 60 without a contact or not sure, and
    # 94 skipped
    for group, share in (
        ("ready", 0.08),
        ("no contact", 0.28),
        ("not sure", 0.09),
        ("skipped", 0.56),
    ):
        assert abs(groups[group] / len(places) - share) < 0.06, group
    assert {place["name"]: place["status"] for place in places}[
        "Velvet Crumpet"
    ] == "do not contact"


def test_the_example_report_is_invented(tmp_path):
    build_report(tmp_path)
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "All businesses in this report are" in page and "openstreetmap.org/copyright" not in page
    places = json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1])["places"]
    assert places[0]["group"] == "ready" and places[0]["reason"][1] == "Website is broken"
    for place in places:
        assert place["phone"].startswith("+44 117 496 0") or not place["phone"]
        assert all(
            place[detail].endswith(".example") for detail in ("email", "website") if place[detail]
        )
    assert (tmp_path / "example/bristol-cafe.xlsx").is_file()


def test_the_demo_never_deletes_other_files(tmp_path):
    (tmp_path / "mine.txt").write_text("important")
    with pytest.raises(FileExistsError):
        build(tmp_path)
    assert (tmp_path / "mine.txt").read_text() == "important"


def test_the_demo_for_another_website(tmp_path):
    build(tmp_path, "/finder")
    build(tmp_path, "/finder")  # a second time replaces the first
    assert 'href="/finder/my-list"' in (tmp_path / "index.html").read_text(encoding="utf-8")


def test_every_icon_exists(tmp_path):
    build(tmp_path / "demo")
    icons = set(
        re.findall(
            r'<symbol id="([^"]+)"',
            (tmp_path / "demo/static/icons.svg").read_text(encoding="utf-8"),
        )
    )
    used = {"phone", "mail"}  # results.js uses these
    for page in (tmp_path / "demo").rglob("*.html"):
        used |= set(re.findall(r"icons\.svg#([^\"]+)", page.read_text(encoding="utf-8")))
    assert used <= icons
