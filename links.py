"""Links to call, to write and to search. The text comes from maps and websites, so only clear details get one."""
import re
from urllib.parse import urlencode


def call_links(phone):
    """Return every number with its link. A number that is not clear, like 0800 FLOWERS, has an empty link."""
    links = []
    for number in filter(None, (part.strip() for part in re.split("[;,]", phone))):
        plain = re.sub(r"(?<=\d)\s*\(0\)", "", number)  # +44 (0)117: the 0 is only for calls inside the country
        digits = re.sub(r"\D", "", plain)
        clear = re.fullmatch(r"\+?[\d\s()./-]+", plain) and 5 <= len(digits) <= 15
        links.append((number, f"tel:{'+' if plain.startswith('+') else ''}{digits}" if clear else ""))
    return links


def write_link(email):
    """Strange characters could add a copy to somebody else or a text, so such an address stays plain text."""
    return f"mailto:{email}" if re.fullmatch(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", email, re.ASCII) else ""


def search_link(place):
    """Search the web for a business. Nothing is sent until you click."""
    words = " ".join(filter(None, (place["name"], place["address"], place["city"])))
    return "https://www.google.com/search?" + urlencode({"q": words})
