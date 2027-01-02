import pytest
from bs4 import BeautifulSoup

from business_finder.check import (
    MAP_ONLY,
    TAKEN,
    check_address,
    check_phone,
    is_shown,
    opening_hours,
    simple_street,
)
from business_finder.websites import read_page

PAGE = """<script type="application/ld+json">{"@graph": [{"@type": "Dentist", "telephone": "+49 30 123456",
"email": "mailto:info@a.example", "address": {"streetAddress": "Haupt-Str. 12", "postalCode": "10115",
"addressLocality": "Berlin"}, "employee": {"@type": "Person", "telephone": "0170 9999999"}}]}</script>
<script type="application/ld+json">{broken</script>"""


def test_the_details_for_search_engines():
    site = read_page(PAGE, "https://a.example/")
    assert (site["emails"], site["phones"]) == (["info@a.example"], ["+49 30 123456"])
    assert site["addresses"] == [{"street": "Haupt-Str. 12", "postcode": "10115", "city": "Berlin"}]


def make_site(text="", phones=(), streets=()):
    return {
        "text": text,
        "phones": list(phones),
        "addresses": [
            {"street": street, "postcode": "10115", "city": "Berlin"} for street in streets
        ],
    }


@pytest.mark.parametrize(
    "phone, site, chain, result",
    [
        (
            "+49 30 123456",
            make_site("Tel. 030 / 12 34 56"),
            False,
            ("+49 30 123456", "confirmed on the website"),
        ),
        (
            "+49 30 1, +49 30 123456",
            make_site("(030) 123456"),
            False,
            ("+49 30 1, +49 30 123456", "confirmed on the website"),
        ),
        (
            "+49 30 123456",
            make_site(phones=["030 999999"]),
            False,
            ("+49 30 123456", "different on the website"),
        ),
        (
            "+49 30 123456",
            make_site(phones=["030 999999"]),
            True,
            ("+49 30 123456", "from the map only"),
        ),
        ("+49 30 123456", make_site("no number"), False, ("+49 30 123456", "from the map only")),
        (
            "",
            make_site(phones=["030 999999", "+49 30 999999"]),
            False,
            ("030 999999", "from the website"),
        ),
        ("", make_site(phones=["030 999999", "030 888888"]), False, ("", "")),
        ("", make_site(phones=["030 999999"]), True, ("", "")),
    ],
)
def test_phones(phone, site, chain, result):
    assert check_phone(phone, site, chain) == result


@pytest.mark.parametrize(
    "address, site, chain, status",
    [
        (
            "Berliner Straße 12",
            make_site("Berliner Str. 12, Berlin"),
            False,
            "confirmed on the website",
        ),
        ("12 High Street", make_site("Visit us: High St. 12"), False, "confirmed on the website"),
        ("1 Pl. du Marché", make_site("1 Place du Marché"), False, "confirmed on the website"),
        (
            "High Street 12",
            make_site("Visit us: 12 High Street"),
            False,
            "confirmed on the website",
        ),
        (
            "Center, High Street 12, 2nd floor",
            make_site("12 High Street"),
            False,
            "confirmed on the website",
        ),
        ("High Street 12", make_site("High Street 120"), False, "from the map only"),
        ("High Street", make_site("High Street"), False, "from the map only"),
        ("High Street 12", make_site(streets=["Low Road 3"]), False, "different on the website"),
        ("High Street 12", make_site(streets=["Low Road 3"]), True, "from the map only"),
        ("594", make_site("Call 594 now"), False, "from the map only"),
        (
            "Rua de Brito Capelo 1340",
            make_site("Rua Brito Capelo, nº 1340"),
            False,
            "confirmed on the website",
        ),
        (
            "Avenida da Trofa Velha 107",
            make_site("Av. Trofa Velha 107"),
            False,
            "confirmed on the website",
        ),
        ("Carrer de Millars 1", make_site("C/ Millars 1"), False, "confirmed on the website"),
        (
            "Teofila Lenartowicza 13",
            make_site("ul. Lenartowicza 13"),
            False,
            "confirmed on the website",
        ),
        ("Antoniego Szyllinga 3", make_site("A. Szyllinga 3"), False, "confirmed on the website"),
        ("Teofila Lenartowicza 13", make_site("ul. Lenartowicza 130"), False, "from the map only"),
        ("Queen Street 13", make_site("King Street 13"), False, "from the map only"),
        ("High Street 12-14", make_site(streets=["High Street 12"]), False, "from the map only"),
        ("", make_site(streets=["Low Road 3"]), False, "from the website"),
        ("", make_site(streets=["Low Road 3", "Hill 5"]), False, ""),
        ("", make_site(streets=["Low Road 3"]), True, ""),
    ],
)
def test_addresses(place, address, site, chain, status):
    row = place(address=address, postcode="")
    found, postcode, result = check_address(row, site, chain)
    assert result == status
    assert (found, postcode) == (
        ("Low Road 3", "10115") if status == "from the website" else (address, "")
    )


MONDAY = '{"opens": "09:00", "closes": "18:00", "dayOfWeek": "https://schema.org/Monday"}'
WEEK = (
    '{"openingHoursSpecification": [{"opens": "9:00", "closes": "18:00:00", "dayOfWeek": ["Monday", "Tuesday",'
    ' "Wednesday"]}, {"opens": "10:00", "closes": "14:00", "dayOfWeek": "Saturday"}]}'
)


@pytest.mark.parametrize(
    "data, hours",
    [
        (WEEK, "Mo-We 09:00-18:00; Sa 10:00-14:00"),
        ('{"openingHoursSpecification": ' + MONDAY + "}", "Mo 09:00-18:00"),
        (
            '{"@graph": [{"openingHours": ["Mo-Fr 09:00-18:00", "Sa 10:00-14:00"]}]}',
            "Mo-Fr 09:00-18:00; Sa 10:00-14:00",
        ),
        (
            '{"openingHoursSpecification": '
            + MONDAY
            + ', "department": {"openingHours": "Tu 08:00-10:00"}}',
            "",
        ),
        (
            '{"openingHoursSpecification": {"opens": "09:00", "closes": "18:00", "validFrom": "2026-12-24"}}',
            "",
        ),
        ('{"openingHoursSpecification": {"opens": "soon"}}', ""),
        ('{"openingHours": "call us"}', ""),
        (
            '{"openingHoursSpecification": ['
            + MONDAY
            + ', {"opens": "00:00", "closes": "00:00", "dayOfWeek": "Sunday"}]}',
            "Mo 09:00-18:00",
        ),  # closed on Sunday
        ("[1, null", ""),
        ('{"openingHours": "Mo,Tu,We,Th,Fr,Sa,Su 09:00-17:00"}', ""),  # nobody filled it in
        (
            '{"openingHours": "Mo-Fr 09:00-17:00; Sa 10:00-14:00"}',
            "Mo-Fr 09:00-17:00; Sa 10:00-14:00",
        ),
    ],
)
def test_opening_hours(data, hours):
    page = BeautifulSoup(f'<script type="application/ld+json">{data}</script>', "html.parser")
    assert opening_hours(page) == hours


def test_a_phone_number_without_a_link():
    """It fills an empty cell, but it is no reason to say that the number on the map is wrong."""
    site = make_site("Tel.: +49 30 123 456, VAT 999 888 777 666")
    assert check_phone("", site, chain=False) == ("+49 30 123 456", TAKEN)
    assert check_phone("+49 30 999999", site, chain=False) == ("+49 30 999999", MAP_ONLY)
    assert check_phone("", make_site("Tel. 030 123456, Tel. 030 654321"), chain=False) == ("", "")


@pytest.mark.parametrize(
    "text, shown",
    [
        ("Visit us: 1 High Street, Leeds", True),
        ("1 High Street West, Leeds", False),
        ("1 High Street West, LS1 4AB", False),
        ("1 High Street West", False),
        ("1 High Street, North Shields", True),
        ("1 High Street West, Leeds. Our new cafe: 1 High Street, Leeds", True),
        ("11 High Street, Leeds", False),
    ],
)
def test_the_west_of_a_street(text, shown):
    assert is_shown("1 high street", simple_street(text), "Leeds") is shown
