import pytest
import requests

import emails
from emails import choose_email, is_business_email, main_domain, map_email, read_page, visit, visit_all


@pytest.mark.parametrize("email", [
    "info@a.de", "Kontakt@a.de", "praxis.mueller@gmx.de", "zahnarztpraxis-mitte@a.de", "hello@a.com",
    "office.berlin@a.de", "bookings2@a.co.uk", "info-mitte@a.de", "twodaycoffee@gmail.com"])
def test_addresses_of_a_business(email):
    assert is_business_email(email)


@pytest.mark.parametrize("email", [
    "anna.schmidt@a.de", "a.schmidt@a.de", "schmidt@a.de", "barbara@a.de", "maria.shopova@a.com", "bishop@a.com",
    "noreply@a.de", "no-reply@a.de", "datenschutz@a.de", "jobs@a.de", "webmaster@a.de"])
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


@pytest.mark.parametrize("domain, website, same", [
    ("city-dent.de", "city-dent.com", True),
    ("high-end-dent.de", "highend-dent.de", True),
    ("prenzlzahnaerzte.de", "xn--prenzlzahnrzte-fib.de", True),
    ("mail.city-dent.de", "city-dent.de", True),
    ("webagency.com", "city-dent.com", False),
    ("dent.com", "dent.de", False),  # short names often belong to different companies
])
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


def test_reading_a_page():
    found, links = read_page(PAGE, "https://a.example/")
    assert found == ["info@a.example", "team@a.example", "hallo@a.example"]
    assert links == ["https://a.example/kontakt", "https://a.example/legal/impressum"]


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
    monkeypatch.setattr(emails, "get_page", get_page)
    return pages, opened


def test_the_contact_page_is_opened_only_when_needed(sites):
    pages, opened = sites
    pages["https://a.example/"] = '<a href="/kontakt">Kontakt</a> info@a.example'
    pages["https://b.example/"] = '<a href="/kontakt">Kontakt</a> <a href="/impressum">Impressum</a>'
    pages["https://b.example/kontakt"] = requests.ConnectionError()
    pages["https://b.example/impressum"] = "post@b.example"
    assert visit("https://a.example/") == ("info@a.example", "")
    assert opened == ["https://a.example/"]
    assert visit("https://b.example/") == ("post@b.example", "")


def test_every_empty_result_has_a_reason(sites):
    pages, opened = sites
    failed = requests.Response()
    failed.status_code = 403
    pages.update({
        "https://robots.example/": PermissionError("robots.txt does not allow this page"),
        "https://down.example/": requests.ConnectionError(),
        "https://closed.example/": requests.HTTPError(response=failed),
        "https://odd.example/": RecursionError("too deep"),
        "https://person.example/": "anna.schmidt@person.example"})
    assert visit("https://robots.example/") == ("", "robots.txt does not allow this page")
    assert visit("https://down.example/") == ("", "the website did not answer")
    assert visit("https://closed.example/") == ("", "the website answered with error 403")
    assert visit("https://odd.example/") == ("", "the page cannot be read: too deep")
    assert visit("https://person.example/") == ("", "only addresses of people or other companies")
    assert visit("https://empty.example/") == ("", "no email on the website")
    before = len(opened)
    assert visit("https://www.facebook.com/cafe")[1] == "the link is a social network or a directory"
    assert len(opened) == before


def test_many_websites_and_one_visitor_per_chain(sites):
    pages, _ = sites
    pages["https://a.example/"] = "info@a.example"
    pages["https://chain.example/1"] = "mitte.info@chain.example"
    websites = ["https://a.example/", "https://chain.example/1", "https://chain.example/2", "https://b.example/"]
    results = {website: email for website, email, _ in visit_all(websites)}
    assert results == {"https://a.example/": "info@a.example", "https://chain.example/1": "mitte.info@chain.example",
                       "https://chain.example/2": "", "https://b.example/": ""}
    assert list(visit_all([])) == []


@pytest.mark.parametrize("link", [
    '<a href="/kontakti">Контакти</a>', '<a href="/p7">お問い合わせ</a>', '<a href="/fale">Contato</a>',
    '<a href="/%D0%BA%D0%BE%D0%BD%D1%82%D0%B0%D0%BA%D1%82">...</a>', '<a href="/iletisim">Bize ulaşın</a>'])
def test_contact_pages_in_other_languages(link):
    assert len(emails.read_page(link.encode(), "https://a.example/")[1]) == 1
