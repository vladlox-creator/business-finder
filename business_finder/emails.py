"""Decide which email belongs to a business.

Only addresses of the business itself count, such as info@ or praxis@. An address that looks like
a person's (anna.schmidt@) is never saved, even if it is the only one on the page.
"""

import functools
import re
from collections.abc import Collection
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlsplit

from business_finder.check import simplify
from business_finder.rows import Place
from business_finder.words import (
    ARTICLES,
    BUSINESS_PARTS,
    BUSINESS_WORDS,
    FREE_MAIL,
    GENERAL_WORDS,
    NAMED_AFTER_PEOPLE,
    NOT_A_NAME,
    NOT_FOR_CUSTOMERS,
    TITLES,
)

EMAIL = re.compile(
    r"(?<![\w.+-])[a-z0-9][\w.+-]*@(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}(?![\w-])", re.I
)


def is_business_email(email: str) -> bool:
    """info@ and zahnarztpraxis-mitte@ belong to a business, anna.schmidt@ belongs to a person."""
    name = email.split("@")[0].lower()
    words = set(re.split(r"[\W\d_]+", name))
    if words & NOT_FOR_CUSTOMERS or "noreply" in re.sub(r"\W", "", name):
        return False
    return bool(words & BUSINESS_WORDS) or any(part in name for part in BUSINESS_PARTS)


@functools.lru_cache(maxsize=1)
def first_names() -> frozenset[str]:
    lines = Path(__file__).with_name("first_names.txt").read_text(encoding="utf-8").splitlines()
    return frozenset(line for line in lines if not line.startswith("#"))


def looks_like_a_person(start: str) -> bool:
    """robert@, brianfigaro@, anna-schmidt@ and f.kaden@ are people. So a few businesses are lost."""
    words = [word for word in re.split(r"[\W\d_]+", simplify(start)) if word]
    if any(word in first_names() for word in words):
        return True
    if len(words) == 2 and min(map(len, words)) == 1:  # the first letter of the first name
        return True
    whole = "".join(words)
    return any(
        whole[:length] in first_names() or whole[-length:] in first_names()
        for length in range(5, len(whole))
    )


def main_domain(host: str | None) -> str:
    """www.shop.example.co.uk -> example.co.uk"""
    parts = (host or "").lower().rstrip(".").split(".")
    short = (
        len(parts) > 2
        and len(parts[-1]) == 2
        and parts[-2] in ("ac", "co", "com", "gov", "net", "org")
    )
    return ".".join(parts[-3 if short else -2 :])


def same_owner(domain: str, own_domains: Collection[str]) -> bool:
    """Say if two domains have one owner, like city-dent.de and city-dent.com."""

    def brand(name):
        name = name.split(".")[0]
        if name.startswith("xn--"):  # how the internet writes names with letters like ä
            name = name[4:].encode().decode("punycode", errors="replace")
        for letter, plain in ("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("-", ""):
            name = name.replace(letter, plain)
        return name

    domain = main_domain(domain)
    if domain in own_domains:
        return True
    name = brand(domain)
    # hotel-rose-garden.de is also the owner of hotel-rose-garden-leeds.de
    return any(
        (len(name) > 5 and name == brand(own)) or (len(name) > 11 and brand(own).startswith(name))
        for own in own_domains
    )


def is_named_after(email: str, place: Place) -> bool:
    """beacon@ belongs to a cafe called Beacon, and highstreet12@ to the one in High Street 12.

    An address that could be a person's does not count. So a name of one word is not enough for a
    dentist or a lawyer, because schmidt@ is Dr. Schmidt.
    """
    name = re.sub(r"\W|_", "", simplify(email.split("@")[0]))
    full = simplify(re.sub("['’]", "", place["name"])).split()
    words = full[1:] if len(full) > 1 and full[0] in ("the", "cafe") else full
    street = simplify(place["address"]).split()
    if name in ("".join(street), "".join(street[:1] + street[-1:])) and any(
        map(str.isdigit, street)
    ):
        return True
    if (
        len(name) < 4
        or re.sub(r"\d+$", "", name) not in ("".join(full), "".join(words))
        or TITLES & set(words)
    ):
        return False
    if NOT_A_NAME & set(words):
        return True
    # Two words can be a first name and a surname. With an article they can't: La Mozzarella
    return place["kind"] not in NAMED_AFTER_PEOPLE and (len(full) != 2 or full[0] in ARTICLES)


def is_made_of(text: str, place: Place, other_letters: int = 3) -> bool:
    """hotel-stein-graz has only words of Hotel Stein in Graz and general ones.

    Stein-band has another one.
    """
    own = {
        word
        for word in simplify(f"{place['name']} {place['city']} {place['address']}").split()
        if len(word) > 1
    }
    general = {
        word for word in NOT_A_NAME | GENERAL_WORDS if len(word) > 3
    }  # a short one is in many others
    text = re.sub(r"[\W\d_]", "", simplify(text))
    for word in sorted(own | general, key=len, reverse=True):
        text = text.replace(word, " ")
    return len(text.replace(" ", "")) <= other_letters


def name_words(place: Place) -> list[str]:
    """The words of the name that are not general: sangria for the Restaurant Sangria."""
    return [
        word
        for word in simplify(re.sub("['’]", "", place["name"])).split()
        if word not in GENERAL_WORDS and len(word) > 2
    ]


def can_be_a_person(place: Place) -> bool:
    """Anna Schmidt is a person, also when it is the name of a business.

    Gatto Rosso can't be told apart from that.
    """
    words = simplify(re.sub("['’]", "", place["name"])).split()
    return place["kind"] in NAMED_AFTER_PEOPLE or (
        len(words) == 2
        and not set(words) & (NOT_A_NAME | ARTICLES)
        and all(map(str.isalpha, words))
    )


def has_its_name(text: str, place: Place, other_letters: int = 3) -> bool:
    """sangriagalway and thepurpledooryork.

    The name of the business, the city and general words, but nothing else.
    """
    plain = re.sub(r"[\W_]", "", simplify(text))
    words = name_words(place)
    return (
        bool(words)
        and is_made_of(text, place, other_letters)
        and ("".join(words) in plain or any(len(word) >= 5 and word in plain for word in words))
    )


def is_branch(email: str, place: Place) -> bool:
    """leeds@ is the Leeds branch of a chain."""
    return simplify(email.split("@")[0]) == simplify(place["city"])


def is_the_website(start: str, domains: Collection[str], place: Place) -> bool:
    """oralklass@gmail.com is the address of oralklass.pt, and pizzerijaverdi@ of pizzeria-verdi.si."""
    if looks_like_a_person(start) or set(simplify(place["name"]).split()) & first_names():
        return False
    # Dr. Haase can have haase.de and haase@gmail.com
    full = simplify(place["name"]).split()
    if place["kind"] in NAMED_AFTER_PEOPLE and len(full) < 3 and not set(full) & NOT_A_NAME:
        return False
    plain = re.sub(r"[\W\d_]", "", simplify(start))
    # smilecafe.wixsite.com has its name in front
    host = (urlsplit(place["website"]).hostname or "").removeprefix("www.")
    for domain in {*domains, host}:
        label = re.sub(r"[\W\d_]", "", domain.split(".")[0])
        if min(len(plain), len(label)) < 6:
            continue
        longer, shorter = sorted((plain, label), key=len, reverse=True)
        if longer.startswith(shorter) and len(longer) - len(shorter) <= 8:
            return True
        if SequenceMatcher(None, plain, label).ratio() >= 0.88:
            return True
    return False


def has_name_of(email: str, place: Place, own: bool, domains: Collection[str] = ()) -> bool:
    """Say if the part before the @ is the name of the business. f.kaden@ is a person."""
    if is_named_after(email, place) or (own and is_branch(email, place)):
        return True
    start = email.split("@")[0]
    for_others = NOT_FOR_CUSTOMERS & set(re.split(r"[\W\d_]+", start))
    if for_others:
        return False
    if is_the_website(start, domains, place):
        return True
    full = simplify(place["name"])
    if own and simplify(start).replace(" ", "") == full.replace(" ", "") and len(full) > 5:
        return not (set(full.split()) & first_names() or place["kind"] in NAMED_AFTER_PEOPLE)
    if can_be_a_person(place):
        return False
    return has_its_name(start, place, other_letters=0)


def choose_email(
    emails: list[str], domains: Collection[str] = (), place: Place | None = None
) -> str:
    """Return the best business address, or "".

    With domains, the address must be on one of them or at a free service like Gmail. Another
    domain is often the company that made the website.
    """
    best, best_points = "", 0
    for email in emails:
        email = email.lower()
        domain = email.split("@")[1]
        free = FREE_MAIL.fullmatch(domain)
        own = same_owner(domain, domains)
        if place and domains and not own and not free:  # art-floral.de also belongs to Art Floral
            own = has_its_name(main_domain(domain).split(".")[0], place)
        if domains and not own and not free:
            continue
        named = place is not None and has_name_of(email, place, own, domains)
        if not named and not is_business_email(email):
            continue
        # The own domain matters most, then the name of the business, then info@. The first one wins
        # a draw
        branch = (
            own and place is not None and is_branch(email, place)
        )  # salzburg@ is better than hauptbahnhof@
        points = 1 + 4 * own + 2 * named + branch + email.startswith("info@")
        if points > best_points:
            best, best_points = email, points
    return best


def website_of(text: str) -> str:
    """The email on the map can name the website.

    Info@smile.example belongs to smile.example. Return its address.
    """
    domains = [email.lower().split("@")[1] for email in EMAIL.findall(text)]
    return next((f"http://{domain}" for domain in domains if not FREE_MAIL.fullmatch(domain)), "")


def map_email(text: str) -> str:
    """Return the email that is already on the map, if it belongs to the business."""
    return choose_email(EMAIL.findall(text))
