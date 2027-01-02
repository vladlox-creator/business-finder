"""Look for the websites that no map knows.

The Restaurant Dragon Peak in Ireland could have dragonpeak.ie. Such a website only counts if it
shows the phone number or the address of the business. So a wrong guess costs a little time, but
never brings a wrong website.
"""

import re
import socket
import threading
from collections import defaultdict
from collections.abc import Iterator
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

from business_finder.check import CONFIRMED, simplify
from business_finder.rows import Place, Result
from business_finder.web import time_limit
from business_finder.websites import visit
from business_finder.words import GENERAL_WORDS

WORKERS = 12
LONGEST = 60  # seconds for one business
TRIES = 4  # websites to open for one business
# Countries where the websites of businesses have another ending than the code of the country
ENDINGS = {
    "gb": "co.uk",
    "au": "com.au",
    "nz": "co.nz",
    "za": "co.za",
    "br": "com.br",
    "jp": "co.jp",
    "tr": "com.tr",
    "us": "com",
    "in": "in",
    "mx": "com.mx",
    "ar": "com.ar",
    "ke": "co.ke",
    "il": "co.il",
    "kr": "co.kr",
}
locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def addresses(name: str, city: str, country: str) -> list[str]:
    """Return the likely names of a website, the best first.

    Dragonpeak.ie, dragon-peak.ie, dragonpeak.com...
    """
    found = []
    for text in dict.fromkeys((name.casefold().translate(UMLAUTS), name)):
        full = simplify(re.sub("['’`´]", "", text)).split()
        short = [word for word in full if word not in GENERAL_WORDS]
        place = simplify(city).split()
        for words in (full, short, full + place, short + place):
            for sign in ("", "-"):
                label = sign.join(words)
                if short and label.isascii() and 4 <= len(label) <= 50:
                    found.append(label)
    endings = dict.fromkeys((ENDINGS.get(country, country), "com"))
    return [f"{label}.{ending}" for label in dict.fromkeys(found) for ending in endings if ending]


def exists(host: str) -> bool:
    try:
        return bool(socket.getaddrinfo(host, 80))
    except (OSError, UnicodeError):
        return False


def find_website(place: Place) -> tuple[str, Result] | None:
    """Return the website of a business and what it says, or None."""
    live = (
        host for host in addresses(place["name"], place["city"], place["country"]) if exists(host)
    )
    with time_limit(LONGEST):
        for _, host in zip(range(TRIES), live):
            website = f"http://{host}"
            # Two businesses with one name have the same ideas, but a website gets one visitor at a time
            with locks[host]:
                [result] = visit(website, [{**place, "website": website}])
            if CONFIRMED in (result.get("phone_status"), result.get("address_status")):
                return website, result
    return None


def can_be_proved(place: Place) -> bool:
    return bool(place["phone"] or re.search(r"\d", place["address"])) and not place.get("chain")


def find_all(places: list[Place]) -> Iterator[tuple[Place, tuple[str, Result] | None] | None]:
    """Look for many websites at once.

    Yield (place, what was found) as soon as one is done, and None after every second without news.
    """
    pool = ThreadPoolExecutor(WORKERS)
    try:
        searches = {pool.submit(find_website, place): place for place in places}
        left = set(searches)
        while left:
            done, left = wait(left, timeout=1, return_when=FIRST_COMPLETED)
            for search in done:
                yield searches[search], search.result()
            if not done:
                yield None
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
