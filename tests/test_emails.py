import socket
import ssl

import pytest
import requests

from business_finder import emails, websites
from business_finder.emails import choose_email, is_business_email, main_domain, map_email
from business_finder.websites import read_page, visit, visit_all


@pytest.mark.parametrize(
    "email",
    [
        "info@a.de",
        "Kontakt@a.de",
        "praxis.mueller@gmx.de",
        "zahnarztpraxis-mitte@a.de",
        "hello@a.com",
        "office.berlin@a.de",
        "bookings2@a.co.uk",
        "info-mitte@a.de",
        "twodaycoffee@gmail.com",
        "bonjour@a.fr",
        "mitte.reception@a.com",
        "geral@a.pt",
        "rejestracja@a.pl",
        "recepcjalipska@a.pl",
        "reservas@a.es",
        "segreteria@a.it",
        "afspraak@a.nl",
        "exemploveterinarios@gmail.com",
        "weterynarz@a.pl",
        "welcome@a.at",
        "contato@a.com.br",
        "ventas@a.es",
        "secretariat@a.fr",
        "rezervace@a.cz",
    ],
)
def test_addresses_of_a_business(email):
    assert is_business_email(email)


@pytest.mark.parametrize(
    "email",
    [
        "anna.schmidt@a.de",
        "a.schmidt@a.de",
        "schmidt@a.de",
        "barbara@a.de",
        "maria.shopova@a.com",
        "bishop@a.com",
        "noreply@a.de",
        "no-reply@a.de",
        "datenschutz@a.de",
        "jobs@a.de",
        "webmaster@a.de",
        "privacidade.clinica@a.pt",
        "iod@a.pl",
        "devries@a.nl",
    ],
)
def test_addresses_of_people_and_machines(email):
    assert not is_business_email(email)


def test_main_domain():
    assert main_domain("www.a.de") == "a.de"
    assert main_domain("shop.a.co.uk") == "a.co.uk"
    assert main_domain("a.com") == "a.com"


def test_the_company_that_made_the_website_is_not_the_business():
    assert choose_email(["info@webagency.com"], {"a.de"}) == ""
    assert choose_email(["info@webagency.com", "praxis@gmx.de"], {"a.de"}) == "praxis@gmx.de"
    assert choose_email(["praxis@gmx.de", "kontakt@a.de", "info@a.de"], {"a.de"}) == "info@a.de"


def test_the_branch_of_a_chain(place):
    branches = ["leeds@a.com", "berlin@a.com"]
    assert choose_email(branches, {"a.com"}, place(city="Berlin")) == "berlin@a.com"
    assert choose_email(["berlin@gmail.com"], {"a.com"}, place(city="Berlin")) == ""
    assert choose_email(branches, {"a.com"}, place(city="Paris")) == ""


@pytest.mark.parametrize(
    "domain, website, same",
    [
        ("city-dent.de", "city-dent.com", True),
        ("high-end-dent.de", "highend-dent.de", True),
        ("prenzlzahnaerzte.de", "xn--prenzlzahnrzte-fib.de", True),
        ("mail.city-dent.de", "city-dent.de", True),
        ("webagency.com", "city-dent.com", False),
        ("dent.com", "dent.de", False),  # short names often belong to different companies
    ],
)
def test_domains_of_one_owner(domain, website, same):
    assert bool(emails.same_owner(domain, {website})) is same


def test_emails_that_are_already_on_the_map():
    assert map_email("INFO@a.de; anna@a.de") == "info@a.de"
    assert map_email("anna.schmidt@a.de") == ""
    assert map_email("") == ""


PAGE = """<html><head><script>var x = "info@tracker.com"</script></head><body>
<a href="/legal/impressum">Impressum</a> <a href="/kontakt#form">Kontakt</a>
<a href="https://other.example/contact">Contact our partner</a> <a href="https://[broken/contact">Contact</a>
<a href="mailto:info%40a.example?subject=Hi">Write</a> <img src="logo@2x.png">
Mail: team@a.example. <b>hallo@a.example</b>Tel 123 and info [at] hidden.example</body></html>"""


@pytest.mark.parametrize(
    "text, website",
    [
        ("INFO@Smile.example", "http://smile.example"),
        ("smile@gmail.com; anna@smile.example", "http://smile.example"),
        ("smile@gmail.com", ""),
        ("", ""),
    ],
)
def test_an_email_names_the_website(text, website):
    assert emails.website_of(text) == website


def test_reading_a_page():
    found = read_page(PAGE, "https://a.example/")
    assert found["emails"] == ["info@a.example", "team@a.example", "hallo@a.example"]
    assert found["links"] == ["https://a.example/kontakt", "https://a.example/legal/impressum"]


class Page:
    def __init__(self, url, text):
        self.url, self.content = url, text.encode()


@pytest.fixture
def sites(monkeypatch):
    pages, opened = {}, []

    def get_page(url):
        opened.append(url)
        page = pages.get(url, "")
        if isinstance(page, Exception):
            raise page
        return Page(url, page)

    monkeypatch.setattr(websites, "get_page", get_page)
    return pages, opened


@pytest.fixture
def ask(place):
    """Visit a website for one business that has only a name on the map, and return what was found."""

    def visit_one(website, **changes):
        [found] = visit(website, [place(**{"phone": "", "address": "", **changes})])
        return found

    return visit_one


def test_contact_pages_are_opened_while_something_is_missing(sites, ask):
    pages, opened = sites
    pages["https://a.example/"] = (
        '<a href="/kontakt">Kontakt</a> info@a.example Tel 030/123456, Main Street 1'
    )
    pages["https://b.example/"] = (
        '<a href="/kontakt">Kontakt</a> <a href="/impressum">Impressum</a>'
    )
    pages["https://b.example/kontakt"] = requests.ConnectionError()
    pages["https://b.example/impressum"] = "post@b.example"
    found = ask("https://a.example/", phone="+49 30 123456", address="Main St. 1")
    assert (found["phone_status"], found["address_status"]) == ("confirmed on the website",) * 2
    assert opened == ["https://a.example/"]
    assert ask("https://b.example/")["email"] == "post@b.example"


def test_the_website_wins_over_an_old_email_on_the_map(sites, ask):
    pages, _ = sites
    pages["https://a.example/"] = "info@a.example"
    pages["https://b.example/"] = "Write to PRAXIS@gmx.de or info@b.example"
    pages["https://c.example/"] = "word " * 30
    found = ask("https://a.example/", map_email="shop@old.example")
    assert (found["email"], found["email_status"]) == ("info@a.example", "from the website")
    assert found["remarks"] == ["the map has the email shop@old.example"]
    found = ask("https://b.example/", map_email="praxis@gmx.de")
    assert (found["email"], found["email_status"]) == ("praxis@gmx.de", "confirmed on the website")
    assert (
        ask("https://c.example/", map_email="info@c.example")["email_status"] == "from the map only"
    )


def test_a_phone_that_only_the_website_has(sites, ask):
    sites[0]["https://a.example/"] = "word " * 30 + '<a href="tel:+494099999">Call</a>'
    found = ask("https://a.example/")
    assert (found["phone"], found["phone_status"]) == ("+494099999", "from the website")


def test_one_address_on_two_pages_is_still_one(sites, ask):
    """With two different addresses, nobody can say which one is right."""
    shown = '<script type="application/ld+json">{{"streetAddress": "{}", "addressLocality": "Berlin"}}</script>'
    pages, _ = sites
    pages["https://a.example/"] = (
        "word " * 30 + '<a href="/kontakt">Kontakt</a>' + shown.format("Low Road 3")
    )
    for street, found in ("Low Road 3", "Low Road 3"), ("Hill 5", ""):
        pages["https://a.example/kontakt"] = shown.format(street)
        assert ask("https://a.example/")["address"] == found


def test_the_city_alone_is_not_the_name(place):
    here = place(name="Sangria Lounge", kind="bar")
    assert emails.has_its_name("sangria", here)
    assert not emails.has_its_name("berlin", here)


def test_an_old_domain_with_a_new_owner(sites, ask):
    pages, _ = sites
    pages["https://a.example/"] = '<a href="tel:+494099999">Call</a> info@a.example, High Street 1'
    found = ask("https://a.example/", phone="+49 30 123456")
    assert (found["email"], found["note"]) == ("", "the website may belong to another business")
    found = ask("https://a.example/", phone="+49 30 123456", map_email="praxis@gmx.de")
    assert (found["email"], found["email_status"], found["note"]) == (
        "praxis@gmx.de",
        "from the map only",
        "",
    )
    found = ask(
        "https://a.example/", phone="+49 30 123456", address="High Street 1"
    )  # only the phone is new
    assert found["email"] == "info@a.example"


@pytest.mark.parametrize(
    "email, changes, named",
    [
        ("beacon@a.com", {"name": "Beacon", "kind": "cafe"}, True),
        ("beacon@a.com", {"name": "The Beacon", "kind": "cafe"}, True),
        ("jostea@a.com", {"name": "Jo's Tea", "kind": "cafe"}, True),
        ("lamozzarella@a.com", {"name": "La Mozzarella", "kind": "restaurant"}, True),
        ("houseofflowers7@a.com", {"name": "House of Flowers", "kind": "florist"}, True),
        ("mainstreet1@a.com", {}, True),
        ("main1@a.com", {}, True),
        ("main@a.com", {}, False),
        ("schmidt@a.com", {"name": "Schmidt"}, False),  # a dentist called Schmidt is a person
        ("drschmidt@a.com", {"name": "Dr. Schmidt", "kind": "cafe"}, False),
        ("annaschmidt@a.com", {"name": "Anna Schmidt", "kind": "cafe"}, False),
    ],
)
def test_an_address_with_the_name_of_the_business(place, email, changes, named):
    assert emails.is_named_after(email, place(**changes)) is named


def test_every_empty_result_has_a_reason(sites, ask):
    pages, opened = sites
    failed = requests.Response()
    failed.status_code = 403
    pages.update(
        {
            "https://robots.example/": PermissionError("robots.txt does not allow this page"),
            "https://down.example/": requests.ConnectionError(),
            **{
                address: socket.gaierror()
                for address in websites.home_pages("https://gone.example/")
            },
            "https://blocked.example/": requests.HTTPError(response=failed),
            "https://odd.example/": RecursionError("too deep"),
            "https://person.example/": "anna.schmidt@person.example",
            "https://plain.example/": "word " * 30,
        }
    )
    for website, note in [
        ("robots", "robots.txt does not allow this page"),
        ("down", "the website did not answer"),
        ("gone", "the website no longer exists"),
        ("blocked", "the website answered with error 403"),
        ("odd", "the page cannot be read: too deep"),
        ("plain", "no email on the website"),
        ("person", "only addresses of people or other companies"),
        ("empty", "the website is empty without a browser"),
    ]:
        assert ask(f"https://{website}.example/")["note"] == note
    assert "possibly closed" in ask("https://gone.example/")["remarks"][0]
    before = len(opened)
    assert (
        ask("https://www.facebook.com/cafe")["note"]
        == "the link is a social network or a directory"
    )
    assert len(opened) == before


@pytest.mark.parametrize(
    "link",
    [
        "http://www.youtube.be/watch?v=1",
        "https://youtu.be/1",
        "https://smile.salonized.com/",
        "https://salonkee.be/salon/smile",
        "https://www.pagesjaunes.fr/pros/1",
        "https://www.planity.com/smile",
        "https://www.privateaser.com/lieu/1",
        "https://www.quandoo.de/place/smile",
        "https://bookings.zenchef.com/results?rid=1",
    ],
)
def test_a_page_on_another_platform_is_not_judged(sites, ask, link):
    assert ask(link)["note"] == websites.SOCIAL
    assert not sites[1]  # it was not even opened


def test_the_problems_of_a_website(sites, ask):
    pages, _ = sites
    good = (
        '<title>Smile Dental</title><meta name="viewport" content="width=device-width">'
        '<meta name="description" content="Dentist">' + "word " * 30
    )
    pages["https://a.example/"] = good + "info@a.example"
    pages["http://b.example/"] = good
    pages["https://b.example/"] = requests.exceptions.SSLError()
    pages["http://e.example/"] = pages["https://e.example/"] = good + "info@e.example"
    pages["https://c.example/"] = good + '<a href="/kontakt">Kontakt</a>'
    pages["https://c.example/kontakt"] = "<form><textarea></textarea></form>"
    pages["https://d.example/"] = good + '<a href="/kontakt">Kontakt</a>'
    pages["https://d.example/kontakt"] = requests.ConnectionError()
    assert ask("https://a.example/")["problems"] == []
    assert ask("http://b.example/")["problems"] == [
        "no secure connection",
        "no way to write, call or book",
    ]
    assert ask("http://e.example/")["problems"] == []  # it has a secure version
    assert ask("https://c.example/")["problems"] == []  # the form is on the contact page
    assert (
        ask("https://d.example/")["problems"] == []
    )  # the contact page did not open, so we don't know
    pages["https://c.example/kontakt"] = '<div class="sqs-block-form"></div>'
    assert ask("https://c.example/")["problems"] == []  # a script builds the form, so we don't know


@pytest.mark.parametrize(
    "link, known",
    [
        (
            '<a href="#menu">Menu</a> <a href="https://www.a.example">Home</a> <a href="/cake.jpg">Cake</a>',
            True,
        ),
        ('<a href="javascript:openMenu()">Menu</a>', True),
        (
            '<a href="https://other.example/">Our partner</a> <a href="https://[broken">Shop</a>',
            True,
        ),
        ('<a href="/order">Order a cake</a>', False),  # this page was not read, so we don't know
        ('<a href="https://other.example/">Contact us</a>', False),
    ],
)
def test_no_contact_is_said_only_if_every_page_was_read(sites, ask, link, known):
    pages, _ = sites
    pages["https://a.example/"] = "word " * 30 + link
    assert ("no way to write, call or book" in ask("https://a.example/")["problems"]) is known


def test_an_old_link_leads_to_the_home_page(sites, ask):
    pages, opened = sites
    failed = requests.Response()
    failed.status_code = 404
    pages["https://a.example/old"] = pages["https://b.example"] = requests.HTTPError(
        response=failed
    )
    pages["https://a.example/"] = "Kim's Cafe info@a.example"
    assert ask("https://a.example/old", name="Kim's Cafe")["email"] == "info@a.example"
    assert opened == ["https://a.example/old", "https://a.example/"]


def certificate(code):
    """The error of a real visit: requests and urllib3 each put their own error around it."""
    reason = ssl.SSLCertVerificationError(1, "certificate verify failed")
    reason.verify_code = code
    problem = requests.exceptions.SSLError()
    problem.__context__ = Exception()
    problem.__context__.__context__ = reason
    return problem


def answer(code):
    failed = requests.Response()
    failed.status_code = code
    return requests.HTTPError(response=failed)


def handshake(reason):
    problem = requests.exceptions.SSLError()
    problem.__context__ = ssl.SSLError(1, reason)
    problem.__context__.reason = reason
    return problem


@pytest.mark.parametrize(
    "problem, note",
    [
        (certificate(10), "browsers show a security warning"),
        (certificate(18), "browsers show a security warning"),
        (certificate(62), "browsers show a security warning"),
        (handshake("TLSV1_UNRECOGNIZED_NAME"), "browsers show a security warning"),
        (answer(404), "the home page says “not found”"),
        (answer(410), "the home page says “not found”"),
        (
            certificate(20),
            "the website did not answer",
        ),  # a part of the certificate is missing, browsers find it
        (
            certificate(19),
            "the website did not answer",
        ),  # can be the antivirus program of this computer
        (handshake("SSLV3_ALERT_HANDSHAKE_FAILURE"), "the website did not answer"),
        (requests.ConnectTimeout(), "the website did not answer"),
        (requests.ConnectionError(), "the website did not answer"),
        (answer(403), "the website answered with error 403"),
        (answer(522), "the website answered with error 522"),
        (
            PermissionError("robots.txt does not allow this page"),
            "robots.txt does not allow this page",
        ),
    ],
)
def test_a_website_is_broken_only_with_a_proof(sites, ask, problem, note):
    pages, _ = sites
    pages.update(dict.fromkeys(websites.home_pages("https://www.a.example/"), problem))
    assert ask("https://www.a.example/")["note"] == note


@pytest.mark.parametrize("problem", [certificate(62), answer(404), socket.gaierror()])
def test_a_broken_link_is_not_a_broken_website(sites, ask, problem):
    pages, _ = sites
    pages.update(dict.fromkeys(websites.home_pages("https://www.a.example/"), problem))
    pages["https://a.example/"] = "info@a.example"
    assert ask("https://www.a.example/")["email"] == "info@a.example"
    pages["https://a.example/"] = (
        requests.ConnectTimeout()
    )  # maybe it works for visitors, so we don't know
    assert ask("https://www.a.example/")["note"] == "the website did not answer"


@pytest.mark.parametrize(
    "text, changes, about",
    [
        ("Digital menus for restaurants", {}, False),
        ("Digital menus for restaurants", {"name": "Menu"}, True),  # menu.example
        ("Our salons: Smile, Beam", {"name": "Smile"}, True),
        ("Call 030 123456", {"phone": "+49 30 123456"}, True),
    ],
)
def test_a_home_page_about_somebody_else(sites, ask, text, changes, about):
    pages, _ = sites
    pages["https://menu.example/smile"] = answer(404)
    pages["https://menu.example/"] = text + " word" * 30
    found = ask("https://menu.example/smile", **changes)
    assert ("problems" in found, found["note"] == websites.OLD_LINK) == (about, not about)
    assert "problems" in ask("https://menu.example/", **changes), (
        "the map links to this page itself"
    )


HANDSHAKE = handshake("SSLV3_ALERT_HANDSHAKE_FAILURE")


@pytest.mark.parametrize(
    "problem, other, note",
    [
        (
            certificate(18),
            handshake("TLSV1_ALERT_INTERNAL_ERROR"),
            "browsers show a security warning",
        ),
        (
            answer(404),
            HANDSHAKE,
            "the home page says “not found”",
        ),  # www.name.wixsite.com can never work
        (
            HANDSHAKE,
            certificate(62),
            "the website did not answer",
        ),  # the proof is not about the name in the link
        (certificate(20), answer(404), "the website did not answer"),
        (socket.gaierror(), HANDSHAKE, "the website did not answer"),
        (certificate(62), requests.ConnectionError(), "the website did not answer"),
        (answer(404), answer(403), "the website answered with error 403"),
        (certificate(20), "Kim's Cafe info@a.example", ""),
    ],
)  # it works without www
def test_the_name_in_the_link_counts_most(sites, ask, problem, other, note):
    pages, _ = sites
    pages.update(
        {
            "https://www.a.example/old": problem,
            "https://www.a.example/": problem,
            "https://a.example/": other,
        }
    )
    assert ask("https://www.a.example/old", name="Kim's Cafe")["note"] == note


def test_many_websites_and_one_visitor_per_chain(sites, place):
    pages, _ = sites
    pages["https://a.example/"] = "info@a.example"
    pages["https://chain.example/1"] = "info@chain.example"
    websites = {
        "https://a.example/": [place(), place(name="Second name")],
        "https://chain.example/1": [place()],
        "https://chain.example/2": [place(latitude=52.6)],
        "https://b.example/": [place()],
    }
    results = dict(filter(None, visit_all(websites)))
    assert [len(results[website]) for website in websites] == [2, 1, 1, 1]
    assert results["https://a.example/"][0]["remarks"] == []
    assert "head office" in results["https://chain.example/1"][0]["remarks"][0]
    assert results["https://b.example/"][0]["read"] is False
    assert list(visit_all({})) == []


@pytest.mark.parametrize(
    "link",
    [
        '<a href="/kontakti">Контакти</a>',
        '<a href="/p7">お問い合わせ</a>',
        '<a href="/fale">Contato</a>',
        '<a href="/%D0%BA%D0%BE%D0%BD%D1%82%D0%B0%D0%BA%D1%82">...</a>',
        '<a href="/iletisim">Bize ulaşın</a>',
    ],
)
def test_contact_pages_in_other_languages(link):
    assert len(read_page(link.encode(), "https://a.example/")["links"]) == 1


def test_a_page_that_asks_if_you_are_a_person(sites, ask):
    pages, _ = sites
    pages["https://smile.example"] = "<title>Just a moment...</title>Checking your browser"
    found = ask("https://smile.example")
    assert not found["read"] and found["note"] == "the website only opens for people"


@pytest.mark.parametrize(
    "name, kind, domain, email, taken",
    [
        ("Sangria", "restaurant", "sangriagalway.com", "sangriagalway@gmail.com", True),
        ("Hotel Silva", "hotel", "hotelsilva.ro", "silva@hotelsilva.ro", True),
        ("Art Floral", "florist", "hochzeitsfloristik.de", "info@art-floral.de", True),
        ("Hotel Eden", "hotel", "eden.ro", "cazare@eden.ro", True),
        ("Sangria", "restaurant", "sangria.ie", "maria.sangria@gmail.com", False),
        ("Anna Schmidt", "restaurant", "annaschmidt.de", "anna@annaschmidt.de", False),
        (
            "Zahnarztpraxis Schmidt",
            "dentist",
            "zahnarzt-schmidt.de",
            "schmidt@zahnarzt-schmidt.de",
            False,
        ),
        ("Sangria", "restaurant", "sangria.ie", "info@webdesigner.ie", False),
        ("Hotel Kaden", "hotel", "hotel-kaden.de", "f.kaden@t-online.de", False),
    ],
)
def test_more_addresses_with_the_name(place, name, kind, domain, email, taken):
    here = place(name=name, kind=kind, city="Galway", address="Middle Street 19")
    assert choose_email([email], {domain}, here) == (email if taken else "")


def test_the_branch_in_this_city_is_better(place):
    here = place(name="Cocoon Hotel Hauptbahnhof", kind="hotel", city="Salzburg")
    emails = ["hauptbahnhof@cocoon.de", "salzburg@cocoon.de"]
    assert choose_email(emails, {"cocoon.de"}, here) == "salzburg@cocoon.de"


def test_the_contact_form(sites, ask):
    """Only if there is no email, and not on a website that may belong to somebody else."""
    pages, _ = sites
    form = (
        "We are glad to help you. " * 5
        + '<form><input name="name"><textarea name="message"></textarea></form>'
    )
    pages["https://a.example/"] = '<a href="/kontakt">Kontakt</a>'
    pages["https://a.example/kontakt"] = form
    assert ask("https://a.example/")["contact_form"] == "https://a.example/kontakt"
    pages["https://b.example/"] = form + '<a href="tel:+4930999999">Call</a>'
    assert ask("https://b.example/")["contact_form"] == "https://b.example/"
    assert ask("https://b.example/", phone="+49 30 123456")["contact_form"] == ""


def test_social_networks_on_the_website(sites, ask, place):
    pages, _ = sites
    link = '<a href="https://www.instagram.com/smile/">Instagram</a> <a href="kontakt">Kontakt</a>'
    pages["https://a.example/"] = "word " * 30 + link
    found = ask("https://a.example/")
    assert (found["instagram"], found["facebook"]) == ("https://www.instagram.com/smile", "")
    chain = visit("https://a.example/", [place()], chain=True)
    assert chain[0]["instagram"] == ""  # it is for all places of the chain
    pages["https://a.example/"] += '<a href="tel:+494099999">Call</a>'
    assert ask("https://a.example/", phone="+49 30 123456")["instagram"] == ""  # a stranger


@pytest.mark.parametrize(
    "name, kind, website, email, taken",
    [
        ("Blue Kettle Cuts", "hairdresser", "bluekettlecuts.ie", "bluekettlecuts@gmail.com", True),
        ("Dentaluna - Clinica", "dentist", "dentaluna.pt", "dentaluna@gmail.com", True),
        ("Pizzeria Luna", "restaurant", "pizzeria-luna.si", "pizzerijaluna@siol.net", True),
        ("Boa Mesa", "cafe", "boamesa21.wixsite.com", "boamesa21@gmail.com", True),
        ("Villa Kestrel", "hotel", "inns.example", "villakestrel@inns.example", True),
        ("Rose Garden", "hotel", "hotel-rosegarden-leeds.de", "info@hotel-rosegarden.de", True),
        ("Kettle", "cafe", "kettle.co.uk", "food@kettle.co.uk", True),
        ("Kettle", "cafe", "kettle.co.uk", "robert@kettle.co.uk", False),
        ("Figaro", "hairdresser", "figaro.ie", "brianfigaro@hotmail.com", False),
        ("Dr. Haase", "dentist", "drhaase.de", "drhaase@gmail.com", False),
        ("Haase", "lawyer", "haase-recht.de", "haaserecht@gmail.com", False),
        ("Anna Schmidt", "cafe", "annaschmidt.de", "annaschmidt@gmail.com", False),
        ("Villa Emma", "hotel", "inns.example", "villaemma@inns.example", False),
        ("Kettle", "cafe", "kettle.co.uk", "t.kaiser@kettle.co.uk", False),
    ],
)
def test_the_name_of_the_website(place, name, kind, website, email, taken):
    row = place(name=name, kind=kind, website=f"https://{website}")
    assert choose_email([email], {main_domain(website)}, row) == (email if taken else "")


def test_the_list_of_first_names():
    assert {"robert", "anna", "marko"} <= emails.first_names()
    assert not {"info", "pizzeria", "cafe"} & emails.first_names()


@pytest.mark.parametrize(
    "name, changes, email",
    [
        ("Fox Cafe", {"phone": "+49 30 999999"}, ""),  # the website of somebody else
        ("Fox Cafe", {"phone": "+49 30 123456"}, "info@atlasdeli.example"),
        ("Atlas Deli", {"phone": "+49 30 999999"}, "info@atlasdeli.example"),
        ("Fox Cafe", {}, "info@atlasdeli.example"),  # nothing to compare with
        ("Fox Cafe", {"phone": "+49 30 999999", "unsure_website": False}, "info@atlasdeli.example"),
    ],
)
def test_a_website_that_may_be_wrong(sites, place, name, changes, email):
    page = "word " * 30 + "info@atlasdeli.example Tel. 030 123456"
    sites[0]["https://atlasdeli.example"] = page
    row = {"name": name, "unsure_website": True, **changes}
    [found] = visit(
        "https://atlasdeli.example",
        [place(**{"phone": "", "address": "", "website": "https://atlasdeli.example", **row})],
    )
    assert found["email"] == email
    if not email:
        assert found["remarks"] == ["the website may belong to another business"]


def test_what_the_pages_show(sites, ask):
    """The phone counts, also if the map has another one."""
    pages, _ = sites
    pages["https://a.example/"] = "word " * 30 + '<a href="/kontakt">Kontakt</a> 030 9999999'
    pages["https://a.example/kontakt"] = "<form><textarea></textarea></form> fresha.com"
    found = ask("https://a.example/", phone="+49 30 123456")
    assert found["shows"] == {"phone": True, "writing": True}
    assert found["booking"] == ["Fresha"]
