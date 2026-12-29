import pytest

from check import check_address, check_phone
from emails import read_page

PAGE = """<script type="application/ld+json">{"@graph": [{"@type": "Dentist", "telephone": "+49 30 123456",
"email": "mailto:info@a.example", "address": {"streetAddress": "Haupt-Str. 12", "postalCode": "10115",
"addressLocality": "Berlin"}, "employee": {"@type": "Person", "telephone": "0170 9999999"}}]}</script>
<script type="application/ld+json">{broken</script>"""


def test_the_details_for_search_engines():
    site = read_page(PAGE, "https://a.example/")
    assert (site["emails"], site["phones"]) == (["info@a.example"], ["+49 30 123456"])
    assert site["addresses"] == [{"street": "Haupt-Str. 12", "postcode": "10115", "city": "Berlin"}]


def make_site(text="", phones=(), streets=()):
    return {"text": text, "phones": list(phones),
            "addresses": [{"street": street, "postcode": "10115", "city": "Berlin"} for street in streets]}


@pytest.mark.parametrize("phone, site, chain, result", [
    ("+49 30 123456", make_site("Tel. 030 / 12 34 56"), False, ("+49 30 123456", "confirmed on the website")),
    ("+49 30 1, +49 30 123456", make_site("(030) 123456"), False,
     ("+49 30 1, +49 30 123456", "confirmed on the website")),
    ("+49 30 123456", make_site(phones=["030 999999"]), False, ("+49 30 123456", "different on the website")),
    ("+49 30 123456", make_site(phones=["030 999999"]), True, ("+49 30 123456", "from the map only")),
    ("+49 30 123456", make_site("no number"), False, ("+49 30 123456", "from the map only")),
    ("", make_site(phones=["030 999999", "+49 30 999999"]), False, ("030 999999", "from the website")),
    ("", make_site(phones=["030 999999", "030 888888"]), False, ("", "")),
    ("", make_site(phones=["030 999999"]), True, ("", ""))])
def test_phones(phone, site, chain, result):
    assert check_phone(phone, site, chain) == result


@pytest.mark.parametrize("address, site, chain, status", [
    ("Berliner Straße 12", make_site("Berliner Str. 12, Berlin"), False, "confirmed on the website"),
    ("12 High Street", make_site("Visit us: High St. 12"), False, "confirmed on the website"),
    ("1 Pl. du Marché", make_site("1 Place du Marché"), False, "confirmed on the website"),
    ("High Street 12", make_site("Visit us: 12 High Street"), False, "confirmed on the website"),
    ("Center, High Street 12, 2nd floor", make_site("12 High Street"), False, "confirmed on the website"),
    ("High Street 12", make_site("High Street 120"), False, "from the map only"),
    ("High Street", make_site("High Street"), False, "from the map only"),
    ("High Street 12", make_site(streets=["Low Road 3"]), False, "different on the website"),
    ("High Street 12", make_site(streets=["Low Road 3"]), True, "from the map only"),
    ("", make_site(streets=["Low Road 3"]), False, "from the website"),
    ("", make_site(streets=["Low Road 3", "Hill 5"]), False, ""),
    ("", make_site(streets=["Low Road 3"]), True, "")])
def test_addresses(place, address, site, chain, status):
    row = place(address=address, postcode="")
    found, postcode, result = check_address(row, site, chain)
    assert result == status
    assert (found, postcode) == (("Low Road 3", "10115") if status == "from the website" else (address, ""))
