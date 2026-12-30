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
