import pytest

from links import call_links, search_link, write_link


@pytest.mark.parametrize("phone, links", [
    ("+44 117 496 0160", ["tel:+441174960160"]),
    ("(030) 123 45-67", ["tel:0301234567"]),
    ("+44 (0)117 496 0160", ["tel:+441174960160"]),
    ("+49 30 123456, +49 30 654321", ["tel:+4930123456", "tel:+4930654321"]),
    ("0800 FLOWERS", [""]),
    ("112", [""]),
    ('+44 117"><script>', [""]),
    ("", []),
])
def test_call_links(phone, links):
    assert [link for _, link in call_links(phone)] == links


@pytest.mark.parametrize("email, link", [
    ("hello@smile-dental.co.uk", "mailto:hello@smile-dental.co.uk"),
    ("info+web@smile.example", "mailto:info+web@smile.example"),
    ("info@smile.example?bcc=me@evil.example", ""),
    ("a@smile.example,b@evil.example", ""),
    ('"><script>@smile.example', ""),
    ("info@smile.example\n", ""),
    ("", ""),
])
def test_write_link(email, link):
    assert write_link(email) == link


def test_search_link(place):
    link = search_link(place(name="Tom & Kim's Café", address=""))
    assert link == "https://www.google.com/search?q=Tom+%26+Kim%27s+Caf%C3%A9+Berlin"
