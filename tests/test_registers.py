import pytest

from business_finder import registers


class Answer:
    def __init__(self, data):
        self.data = data
        self.content = data.encode("utf-8-sig") if isinstance(data, str) else b""

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


@pytest.fixture
def ask(monkeypatch, place):
    """Read a register that gives these answers. Return the entries and the questions."""

    def read(country, answer, kind="cafe"):
        asked = []

        def get(url, params=None, **kwargs):
            asked.append(params)
            return Answer(answer(params))

        monkeypatch.setattr(registers.api, "get", get)
        places = [place(latitude=53.8, longitude=-1.5), place(latitude=53.9, longitude=-1.5)]
        return registers.REGISTERS[country].read(places, kind, lambda text: None), asked

    return read


def test_the_british_list(ask, monkeypatch):
    def line(number, **changes):
        return {
            "FHRSID": number,
            "BusinessName": "Smile Cafe",
            "AddressLine1": "5 High Street",
            "AddressLine2": None,
            "AddressLine3": "Leeds",
            "RatingDate": "1901-01-01T00:00:00",
            "geocode": {"latitude": "53.8", "longitude": "-1.5"},
            **changes,
        }

    monkeypatch.setattr(registers, "PAGE", 2)
    full = [line(1), line(2, geocode={"latitude": None, "longitude": None})]
    [found], asked = ask(
        "gb",
        lambda params: {
            "establishments": full if params["businessTypeId"] == params["pageNumber"] == 1 else []
        },
    )
    assert (found["id"], found["address"], found["checked"]) == ("1", "5 High Street, Leeds", "")
    assert (
        len(asked) == len(registers.BRITISH_TYPES) + 1
    )  # a full page means that there can be one more
    assert asked[0]["maxDistanceLimit"] == 4  # 5.5 km around the middle


def company(number, **changes):
    place = {
        "siret": number,
        "liste_enseignes": ["CHEZ ANNE"],
        "nom_commercial": None,
        "etat_administratif": "A",
        "date_fermeture": None,
        "adresse": "5 RUE DU LAC 44000 NANTES",
        "code_postal": "44000",
        "latitude": "47.2",
        "longitude": "-1.5",
    }
    return {
        "nature_juridique": "5710",
        "nom_raison_sociale": "LAC SAS",
        "sigle": None,
        "matching_etablissements": [{**place, **changes}],
    }


def test_the_french_list(ask):
    person = {
        **company("2", latitude="[NON-DIFFUSIBLE]"),
        "nature_juridique": "1000",
        "nom_raison_sociale": "ANNE B",
    }
    nameless = {
        **company("3", liste_enseignes=None),
        "nature_juridique": "1000",
        "nom_raison_sociale": "PAUL C",
    }
    closed = company("4", etat_administratif="F", date_fermeture="2025-06-30")
    found, asked = ask(
        "fr",
        lambda params: {
            "total_results": 30,
            "total_pages": 2,
            "results": [company("1"), person] if params["page"] == 1 else [nameless, closed],
        },
        "hairdresser",
    )
    assert [(one["id"], one["names"], one["closed"]) for one in found] == [
        ("1", ["CHEZ ANNE", "LAC SAS"], ""),
        ("2", ["CHEZ ANNE"], ""),  # the names of people are never kept
        ("4", ["CHEZ ANNE", "LAC SAS"], "2025-06-30"),
    ]
    assert found[0]["address"] == "5 RUE DU LAC" and found[1]["latitude"] is None
    assert [params["page"] for params in asked] == [1, 2] and asked[0][
        "activite_principale"
    ] == "96.02A"
    assert registers.FRENCH_WORKERS / registers.FRENCH_PAUSE < 7  # more is not allowed


def test_a_big_french_city_is_read_in_parts(ask):
    def answer(params):
        big = params["radius"] > 5
        return {
            "total_results": 10_000 if big else 1,
            "total_pages": 400 if big else 1,
            "results": [company(f"{params['lat']:.3f} {params['long']:.3f}")],
        }

    found, asked = ask("fr", answer, "hairdresser")
    assert len(found) == 4 and len(asked) == 5
    assert asked[0]["radius"] > asked[1]["radius"] > asked[0]["radius"] / 2


def test_the_danish_list(ask):
    row = (
        "<row><ID_nummer>{}</ID_nummer><Virksomhedstype>{}</Virksomhedstype><Virksomhed>Café Å</Virksomhed>"
        "<Adresse>Torvet 1</Adresse><Postnummer>8000</Postnummer><By>Aarhus C</By>"
        "<Seneste_kontrol_dato>05/03/2026</Seneste_kontrol_dato>"
        "<Reklamebeskyttelse>1</Reklamebeskyttelse></row>"
    )
    [found], _ = ask(
        "dk",
        lambda params: f"<document>{row.format(1, 'Detail')}{row.format(2, 'Engros')}</document>",
    )
    assert (found["names"], found["checked"], found["no_ads"]) == (["Café Å"], "2026-05-03", True)


def test_the_norwegian_list(ask):
    """One line for every inspection, and the newest counts."""
    text = (
        "tilsynsobjektid;navn;adrlinje1;postnr;poststed;dato\n"
        "1;Soya;Finnegårdsgaten 6;5003;Bergen;20112026\n"
        "1;Soya;Finnegårdsgaten 6;5003;Bergen;01022024\n"
    )
    [found], _ = ask("no", lambda params: text)
    assert (found["names"], found["address"], found["checked"]) == (
        ["Soya"],
        "Finnegårdsgaten 6",
        "2026-11-20",
    )


def test_every_french_kind_is_a_kind():
    from business_finder.places import KINDS

    assert registers.FRENCH.keys() <= KINDS.keys()


def test_one_bad_line_does_not_stop_the_others(ask):
    """A missing name, an impossible day or a short line."""
    found, _ = ask(
        "no",
        lambda params: (
            "tilsynsobjektid;navn;adrlinje1;postnr;poststed;dato\n"
            "1;A\n2;B;C 1;5;X;99999999\n3;;D 1;5;X;01012026\n"
        ),
    )
    assert [(one["id"], one["names"], one["checked"]) for one in found] == [
        ("1", ["A"], ""),
        ("2", ["B"], ""),
        ("3", [], "2026-01-01"),
    ]
    found, _ = ask(
        "dk",
        lambda params: (
            "<a><row><Virksomhedstype>Detail</Virksomhedstype></row><row><ID_nummer>1"
            "</ID_nummer><Virksomhedstype>Detail</Virksomhedstype></row></a>"
        ),
    )
    assert [(one["id"], one["names"]) for one in found] == [("1", [])]
    broken = {"nature_juridique": "5710", "matching_etablissements": None}
    found, _ = ask(
        "fr",
        lambda params: {
            "total_results": 2,
            "total_pages": 1,
            "results": [
                broken,
                {"nom_raison_sociale": "LAC", "matching_etablissements": [{"siret": "1"}]},
            ],
        },
        "florist",
    )
    assert [(one["id"], one["names"], one["address"]) for one in found] == [("1", ["LAC"], "")]


def test_new_york(ask):
    def line(number, **changes):
        return {
            "camis": number,
            "dba": "SMILE CAFE",
            "building": "5",
            "street": "HIGH STREET",
            "zipcode": "11201",
            "phone": "7185550100",
            "latitude": "40.69",
            "longitude": "-73.99",
            "inspection_date": "1900-01-01T00:00:00.000",
            **changes,
        }

    lines = [line("1"), line("2", latitude="0", longitude="0"), {"camis": "3"}]
    lines.append(line("4", inspection_date="2026-05-03T00:00:00.000"))
    [new, checked], [question] = ask("us", lambda params: lines)
    assert (new["id"], new["address"], new["checked"]) == ("1", "5 HIGH STREET", "")
    assert checked["checked"] == "2026-05-03"
    assert "7185550100" not in str(new)  # it can be the private number of the owner
    assert question["$group"] == "camis"


@pytest.mark.parametrize(
    "country, name, found",
    [
        ("us", "City of New York, New York, United States", True),
        ("us", "Brooklyn, Kings County, New York, United States", True),
        ("us", "Brooklyn, Windham County, Connecticut, United States", False),
        ("us", "Buffalo, Erie County, New York, United States", False),
        ("gb", "Leeds, United Kingdom", True),
        ("de", "Berlin, Germany", False),
    ],
)
def test_which_cities_have_a_list(country, name, found):
    register = registers.register_of({"country": country, "full_name": name})
    assert bool(register) is found
