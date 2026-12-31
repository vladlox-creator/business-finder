"""Decide which email belongs to a business.

Only addresses of the business itself count, such as info@ or praxis@. An address that looks like
a person's (anna.schmidt@) is never saved, even if it is the only one on the page.
"""
import re

from business_finder.check import simplify
from business_finder.words import (
    ARTICLES,
    BUSINESS_PARTS,
    BUSINESS_WORDS,
    FREE_MAIL,
    NAMED_AFTER_PEOPLE,
    NOT_A_NAME,
    NOT_FOR_CUSTOMERS,
    TITLES,
)

EMAIL = re.compile(r"(?<![\w.+-])[a-z0-9][\w.+-]*@(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}(?![\w-])", re.I)


def is_business_email(email):
    """info@ and zahnarztpraxis-mitte@ belong to a business, anna.schmidt@ belongs to a person."""
    name = email.split("@")[0].lower()
    words = set(re.split(r"[\W\d_]+", name))
    if words & NOT_FOR_CUSTOMERS or "noreply" in re.sub(r"\W", "", name):
        return False
    return bool(words & BUSINESS_WORDS) or any(part in name for part in BUSINESS_PARTS)


def main_domain(host):
    """www.shop.example.co.uk -> example.co.uk"""
    parts = (host or "").lower().rstrip(".").split(".")
    short = len(parts) > 2 and len(parts[-1]) == 2 and parts[-2] in ("ac", "co", "com", "gov", "net", "org")
    return ".".join(parts[-3 if short else -2:])


def same_owner(domain, own_domains):
    """city-dent.de and city-dent.com have one owner, and so have praxis-mitte.de and praxismitte.de."""
    def brand(name):
        name = name.split(".")[0]
        if name.startswith("xn--"):  # how the internet writes names with letters like ä
            name = name[4:].encode().decode("punycode", errors="replace")
        for letter, plain in ("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("-", ""):
            name = name.replace(letter, plain)
        return name
    domain = main_domain(domain)
    return domain in own_domains or (len(brand(domain)) > 5 and brand(domain) in map(brand, own_domains))


def is_named_after(email, place):
    """beacon@ belongs to a cafe called Beacon, and highstreet12@ to the one in High Street 12.

    An address that could be a person's does not count. So a name of one word is not enough for a
    dentist or a lawyer, because schmidt@ is Dr. Schmidt.
    """
    name = re.sub(r"\W|_", "", simplify(email.split("@")[0]))
    full = simplify(re.sub("['’]", "", place["name"])).split()
    words = full[1:] if len(full) > 1 and full[0] in ("the", "cafe") else full
    street = simplify(place["address"]).split()
    if name in ("".join(street), "".join(street[:1] + street[-1:])) and any(map(str.isdigit, street)):
        return True
    if len(name) < 4 or re.sub(r"\d+$", "", name) not in ("".join(full), "".join(words)) or TITLES & set(words):
        return False
    if NOT_A_NAME & set(words):
        return True
    # Two words can be a first name and a surname. With an article they can't: La Mozzarella
    return place["kind"] not in NAMED_AFTER_PEOPLE and (len(full) != 2 or full[0] in ARTICLES)


def is_branch(email, place):
    """leeds@ is the Leeds branch of a chain."""
    return simplify(email.split("@")[0]) == simplify(place["city"])


def choose_email(emails, domains=(), place=None):
    """Return the best business address, or "".

    With domains, the address must be on one of them or at a free service like Gmail. Another
    domain is often the company that made the website.
    """
    best, best_points = "", 0
    for email in emails:
        email = email.lower()
        domain = email.split("@")[1]
        own = same_owner(domain, domains)
        if domains and not own and not FREE_MAIL.fullmatch(domain):
            continue
        named = place is not None and (is_named_after(email, place) or (own and is_branch(email, place)))
        if not named and not is_business_email(email):
            continue
        # The own domain matters most, then the name of the business, then info@. The first one wins a draw
        points = 1 + 4 * own + 2 * named + email.startswith("info@")
        if points > best_points:
            best, best_points = email, points
    return best


def website_of(text):
    """The email on the map can name the website: info@smile.example belongs to smile.example. Return its address."""
    domains = [email.lower().split("@")[1] for email in EMAIL.findall(text)]
    return next((f"http://{domain}" for domain in domains if not FREE_MAIL.fullmatch(domain)), "")


def map_email(text):
    """Return the email that is already on the map, if it belongs to the business."""
    return choose_email(EMAIL.findall(text))
