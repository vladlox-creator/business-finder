import pytest
from bs4 import BeautifulSoup

from business_finder import score


def soup(html):
    return BeautifulSoup(html, "html.parser")


@pytest.mark.parametrize(
    "html, missing",
    [
        ('<meta name="viewport" content="width=device-width, initial-scale=1">', False),
        ('<META NAME="Viewport" CONTENT="WIDTH=device-width">', False),
        ('<meta name="viewport" content="initial-scale=1">', False),  # enough for a phone too
        ('<meta name="viewport">', True),
        ("<title>Smile Dental</title>", True),
    ],
)
def test_no_phone_version(html, missing):
    assert score.no_phone_version(soup(html)) == missing


def test_not_secure():
    assert score.not_secure("http://smile.example/")
    assert not score.not_secure("https://smile.example/")


@pytest.mark.parametrize(
    "html, missing",
    [
        ("<title>Smile Dental, Berlin</title>", False),
        ("<title>Kim</title>", False),
        ("<title> Home </title>", True),
        ("<title></title>", True),
        ("<p>Welcome</p>", True),
        ("<svg><title>Logo</title></svg>", True),
    ],
)
def test_no_title(html, missing):
    assert score.no_title(soup(html)) == missing


@pytest.mark.parametrize(
    "html, missing",
    [
        ('<meta name="description" content="Dentist in Berlin">', False),
        ('<meta property="og:description" content="Dentist in Berlin">', False),
        ('<meta name="description" content=" ">', True),
        ('<meta name="author" content="Kim">', True),
    ],
)
def test_no_description(html, missing):
    assert score.no_description(soup(html)) == missing


@pytest.mark.parametrize(
    "text, year",
    [
        ("© 2019 Smile Dental", 2019),
        ("© Smile Dental 2015 – 2021. All rights reserved", 2021),
        ("Copyright (c) 2008", 2008),
        ("2017 © Smile Dental", 2017),
        ("© 2012 Theme by Kim. © 2024 Smile Dental", 2024),
        ("© 2010 - Smile Dental", None),  # a script can write the second year
        ("© 2099", None),
        ("Since 1998 in Berlin", None),
        ("© Smile Dental, phone 030 20191234", None),
    ],
)
def test_copyright_year(text, year):
    assert score.copyright_year(text, this_year=2026) == year


@pytest.mark.parametrize(
    "html, found",
    [
        ("<form><textarea></textarea></form>", True),
        ('<input type="email">', True),
        ('<a href="/book-now">Book</a>', True),
        ('<a href="https://menu.example/order-online">Order online</a>', True),
        ('<a href="https://wa.me/4930123456">WhatsApp</a>', True),
        ('<iframe src="https://www.opentable.com/widget"></iframe>', True),
        ('<form><input type="search"></form><a href="/team">Team</a>', False),
        ('<a href="https://www.facebook.com/smile">Follow us</a>', False),
    ],
)
def test_has_form(html, found):
    assert score.has_form(soup(html)) == found


GOOD = """<title>Smile Dental</title><meta name="viewport" content="width=device-width">
<meta name="description" content="Dentist in Berlin">"""


def test_find_problems():
    def find(html, address="https://smile.example"):
        page = soup(html)
        return score.find_problems(page, page.get_text(" "), address, this_year=2026)

    assert find(GOOD) == []
    assert find(GOOD + "© 2022") == []
    assert find(GOOD + "© 2021", "http://smile.example") == [
        "no secure connection",
        "old copyright year",
    ]
    assert find("") == [
        "no version for phones",
        "no useful title",
        "no description for search engines",
    ]


def test_all_problems_together_are_100_points():
    assert score.points(score.PROBLEMS) == 100
    assert score.points([]) == 0


@pytest.mark.parametrize(
    "text, found",
    [
        ("Call (030) 123 45 67", True),
        ("+44 20 7946 0018", True),
        ("Mo-Fr 09:00-18:00, 10115 Berlin", False),
    ],
)
def test_shows_phone(text, found):
    assert score.shows_phone(text) == found


@pytest.mark.parametrize(
    "html, found",
    [
        ("<title>Success!</title>Your new web server is ready to use.", True),
        ("<title>Default Web Site Page</title>" + "word " * 200, True),
        ("<title>Sitio en construcción</title>Guías Foro Contacto", True),
        ("<title>Smile</title><h1>Coming\n soon</h1>", True),
        ("<title>Diese Domain wurde bei HOST registriert!</title>" + "word " * 60, True),
        (
            '<title>smile.example</title><meta name="description" content="Links. Buy this domain.">',
            True,
        ),
        ("<title>Smile</title>New menu coming soon! " + "word " * 40, False),
        ("<title>Coming soon</title>" + "word " * 40, False),
        ("<title>Smile</title>Coffee and cake", False),
        ("", False),
    ],
)
def test_placeholder_pages(html, found):
    page = BeautifulSoup(html, "html.parser")
    assert score.is_placeholder(page, page.get_text(" ")) is found


def rate(note="", problems=None, remarks=()):
    result = score.rate(
        {"note": note, "remarks": list(remarks)}
        | ({} if problems is None else {"problems": problems})
    )
    return result["website_check"], result["website_points"]


def test_rate():
    assert rate("no email on the website", ["no version for phones"]) == ("needs work", 30)
    assert rate("", ["no useful title"]) == ("small fixes", 8)
    assert rate("", ["no way to write, call or book"]) == ("needs work", 20)
    assert rate("", []) == ("no problem found", 0)
    assert rate("the website no longer exists") == ("gone", "")
    assert rate(score.WARNING) == rate(score.NOT_FOUND) == ("broken", "")
    assert rate(score.PLACEHOLDER) == ("no real website", "")
    assert rate("no website known") == ("no website known", "")
    assert rate("the website answered with error 403") == ("could not check", "")
    stranger = ["the website may belong to another business"]
    assert rate("", ["no version for phones"], stranger) == ("could not check", "")


@pytest.mark.parametrize(
    "changes, group",
    [
        ({"website_check": "needs work"}, "ready"),
        ({"website_check": "broken"}, "ready"),
        ({"website_check": "no real website"}, "ready"),
        ({"website_check": "gone", "phone": "", "email": "info@a.example"}, "ready"),
        ({"website_check": "only on another platform", "phone": ""}, "no contact"),
        ({"website_check": "no website known"}, "ready"),
        ({"website_check": "no website known", "phone": ""}, "no contact"),
        ({"website_check": "needs work", "chain": True}, "skipped"),
        ({"website_check": "small fixes"}, "skipped"),
        ({"website_check": "could not check"}, "skipped"),
        ({"website_check": "no problem found"}, "skipped"),
    ],
)
def test_lead(place, changes, group):
    assert score.lead(place(**changes)) == group


@pytest.mark.parametrize(
    "html, found",
    [
        ('<div class="sqs-block sqs-block-form"></div>', True),
        ('<script src="https://js.hsforms.net/v2.js"></script>', True),
        ('<div id="__next"></div>', True),
        (
            '<form class="search-form"><input type="search" id="form-1"></form>',
            False,
        ),  # a real form was already read
        (
            '<body class="form-style-round"><p class="platform information">Uniforms</p></body>',
            False,
        ),
    ],
)
def test_may_have_form(html, found):
    assert score.may_have_form(soup(html)) == found


def test_every_problem_has_a_sentence():
    assert list(score.SENTENCES) == list(score.PROBLEMS)


def test_every_result_is_explained(place):
    for check in score.CHECKS:
        tone, reason, _ = score.explain(place(website_check=check))
        assert reason and tone in ("", "bad", "warn")
    assert score.explain(
        place(website_check="needs work", website_problems="no version for phones", chain=True)
    ) == ("", "No version for phones", "Part of a chain")
    failed = place(
        website_check="could not check", website_note="the website answered with error 404", note=""
    )
    assert score.explain(failed)[2] == "The website answered with error 404"


def test_a_closed_business_is_no_lead(place):
    closed = place(website_check="gone", closed=True)
    assert score.lead(closed) == "skipped"
    assert score.explain(closed)[1] == "Closed now"


def test_every_result_has_a_place_in_the_order():
    others = {"needs work", "small fixes", "no problem found", "could not check"}
    assert set(score.NOT_READ.values()) | others == set(score.CHECKS)


@pytest.mark.parametrize(
    "page, found",
    [
        (
            '<form action="/send"><input name="email"><textarea name="message"></textarea></form>',
            True,
        ),
        ('<form id="commentform"><textarea name="comment"></textarea></form>', False),
        ('<form class="review-form"><textarea></textarea></form>', False),
        ('<form><input type="email"><button>Get the newsletter</button></form>', False),
        ('<textarea class="g-recaptcha-response"></textarea>', False),
    ],
)
def test_a_form_to_write_a_message(page, found):
    assert score.has_message_form(BeautifulSoup(page, "html.parser")) is found


def test_a_business_with_only_a_contact_form_can_be_contacted(place):
    here = place(phone="", email="", website_check="needs work")
    assert score.lead(here) == "no contact"
    assert score.lead({**here, "contact_form": "https://smile.example/contact"}) == "ready"


def test_a_gone_website_of_a_business_that_is_open(place):
    """Confirmed open and maybe closed, both in one row, would make no sense."""
    here = place(website_check="gone", on_both_maps=True)
    assert "closed" in score.explain(here)[2]
    assert "closed" not in score.explain({**here, "address_status": "confirmed on the website"})[2]
