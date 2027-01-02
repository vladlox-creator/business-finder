import pytest
import requests

from business_finder import tech
from business_finder.storage import open_db


@pytest.mark.parametrize(
    "page, builder, version",
    [
        (
            '<meta name="generator" content="WordPress 5.8.2"><a href="/wp-content/a">',
            "WordPress",
            "5.8",
        ),
        ('<link href="/wp-includes/a.css">', "WordPress", ""),  # some hide the version
        ('<script src="https://static.parastorage.com/a.js">', "Wix", ""),
        ('<link href="//cdn.shopify.com/a.css"><a href="/wp-content/old">', "Shopify", ""),
        ("<p>We love WordPress</p>", "", ""),
    ],
)
def test_builders(page, builder, version):
    found = tech.find(page)
    assert (found["builder"], found["version"]) == (builder, version)


def test_booking_and_advertising():
    page = """<a href="https://www.fresha.com/smile">Book</a><script>fbq('init', '1')</script>"""
    found = tech.find(page)
    assert (found["booking"], found["ads"]) == (["Fresha"], ["Meta Pixel"])


@pytest.mark.parametrize(
    "version, newest, old",
    [
        ("6.7", "7.2", True),
        ("6.8", "7.2", False),
        ("4.9", "7.2", True),
        ("", "7.2", False),
        ("4.9", "", False),
    ],
)
def test_old_versions(version, newest, old):
    assert tech.is_old(version, newest) is old


def test_wordpress_does_not_answer(monkeypatch):
    def busy(*args, **options):
        raise requests.ConnectionError

    monkeypatch.setattr(tech.api, "get", busy)
    assert tech.newest_wordpress() == ""


def test_only_a_wordpress_is_compared(place, monkeypatch):
    from business_finder import finder

    asked = []
    monkeypatch.setattr(finder, "newest_wordpress", lambda: asked.append(1) or "7.2")
    db = open_db(":memory:")
    finder.mark_old_versions(db, [place(version="")])
    assert asked == []
    old, new = place(version="5.8"), place(version="7.1")
    finder.mark_old_versions(db, [old, new])
    finder.mark_old_versions(db, [old, new])
    assert (old["old_version"], new["old_version"], asked) == (True, False, [1])
