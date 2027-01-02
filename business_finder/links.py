"""Links to call, to write and to search.

The text comes from maps and websites, so only clear details get one.
"""

import re
from urllib.parse import urlencode

from business_finder.rows import Place

# +441179515489 is hard to read. The countries with 1 or 2 digits, all others have 3
COUNTRY = re.compile(
    r"\+(1|7|2[07]|3[0-469]|4[013-9]|5[1-8]|6[0-6]|8[1246]|9[0-58]|\d{3})(?=\d{5,}$)"
)


def call_links(phone: str) -> list[tuple[str, str]]:
    """Return every number with its link.

    A number that is not clear, like 0800 FLOWERS, has an empty link.
    """
    links = []
    for number in filter(None, (part.strip() for part in re.split("[;,]", phone))):
        plain = re.sub(
            r"(?<=\d)\s*\(0\)", "", number
        )  # +44 (0)117: the 0 is only for calls inside the country
        digits = re.sub(r"\D", "", plain)
        clear = (
            re.fullmatch(r"(\+\s*[1-9]|[\d(])[\d\s()./-]+", plain) and 5 <= len(digits) <= 15
        )  # no country has +0
        shown = COUNTRY.sub(r"+\1 ", number)
        links.append(
            (shown, f"tel:{'+' if plain.startswith('+') else ''}{digits}" if clear else "")
        )
    return links


def write_link(email: str) -> str:
    """Return a mailto link, or "" for an address with strange characters.

    They could add a text, or a copy to somebody else.
    """
    return f"mailto:{email}" if re.fullmatch(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", email, re.ASCII) else ""


def form_link(place: Place) -> str:
    """Where to write to a business that shows no email.

    Lists from older versions don't have this yet.
    """
    address = place.get("contact_form") or ""
    return address if address.startswith(("http://", "https://")) else ""


def google_maps_link(place: Place) -> str:
    """Look at a business on Google Maps yourself.

    The app itself reads nothing there, because the rules forbid it.
    """
    words = " ".join(
        filter(
            None, (place["name"], place["address"] or place.get("nearest_address"), place["city"])
        )
    )
    return "https://www.google.com/maps/search/?" + urlencode({"api": 1, "query": words})


def search_link(place: Place) -> str:
    """Search the web for a business. Nothing is sent until you click."""
    words = " ".join(filter(None, (place["name"], place["address"], place["city"])))
    return "https://www.google.com/search?" + urlencode({"q": words})
