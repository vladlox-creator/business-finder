import pytest
from bs4 import BeautifulSoup

import score


def soup(html):
    return BeautifulSoup(html, "html.parser")


@pytest.mark.parametrize("html, missing", [
    ('<meta name="viewport" content="width=device-width, initial-scale=1">', False),
    ('<META NAME="Viewport" CONTENT="WIDTH=device-width">', False),
    ('<meta name="viewport">', True),
    ("<title>Smile Dental</title>", True),
])
def test_no_phone_version(html, missing):
    assert score.no_phone_version(soup(html)) == missing


def test_not_secure():
    assert score.not_secure("http://smile.example/")
    assert not score.not_secure("https://smile.example/")


@pytest.mark.parametrize("html, missing", [
    ("<title>Smile Dental, Berlin</title>", False),
    ("<title>Kim</title>", False),
    ("<title> Home </title>", True),
    ("<title></title>", True),
    ("<p>Welcome</p>", True),
    ("<svg><title>Logo</title></svg>", True),
])
def test_no_title(html, missing):
    assert score.no_title(soup(html)) == missing


@pytest.mark.parametrize("html, missing", [
    ('<meta name="description" content="Dentist in Berlin">', False),
    ('<meta property="og:description" content="Dentist in Berlin">', False),
    ('<meta name="description" content=" ">', True),
    ('<meta name="author" content="Kim">', True),
])
def test_no_description(html, missing):
    assert score.no_description(soup(html)) == missing
