"""Look at the first page of a website and find what is wrong with it."""

import re

from business_finder.trust import OPEN, RANK, UNSURE, no_ads, trust
from business_finder.words import BOOKING_LINKS, HOST_PAGES, ROBOT_CHECKS, UNFINISHED_PAGES

# Titles that a website program writes when nobody changed them
EMPTY_TITLES = {
    "home",
    "home page",
    "homepage",
    "index",
    "my site",
    "new page",
    "startseite",
    "untitled",
    "untitled document",
    "website",
    "welcome",
}
# what can be wrong -> points. Together 100, more points means that the website needs more work
PROBLEMS = {
    "no version for phones": 30,
    "no secure connection": 25,
    "no way to write, call or book": 20,
    "old copyright year": 10,
    "no useful title": 8,
    "no description for search engines": 7,
}
SENTENCES = {
    "no version for phones": "The page has no setting for phones, so a phone shows it tiny, like on a computer.",
    "no secure connection": "The address starts with http, so browsers show “Not secure” next to it.",
    "no way to write, call or book": "The pages that were read show no email, phone number, form or booking link.",
    "old copyright year": "The year at the bottom is several years old, so the website looks forgotten.",
    "no useful title": "Google shows the title as the big line. Here it is missing or only says something like “Home”.",
    "no description for search engines": "The website gives Google no text to show under its title.",
}
OLD = 4  # years
FORM_WORD = re.compile(r"(?<![a-z])forms?(?![a-z])|hsforms|jotform|typeform")
NO_MESSAGE = re.compile(r"comment|review|g-recaptcha|search|checkout|cart|guestbook")
SCRIPT_ROOTS = [
    "root",
    "app",
    "__next",
    "__nuxt",
    "___gatsby",
    "SITE_CONTAINER",
]  # a script writes the page in here
YEAR = r"((?:19|20)\d\d)"
# "© 2019", "© Smile Dental 2015-2019", "2019 ©". The dash is kept, see copyright_year
COPYRIGHT = re.compile(
    rf"(?:©|\(c\)|copyright)\D{{0,60}}{YEAR}(?!\d)(\s*[-–—]\s*{YEAR}?)?|{YEAR}\s*©", re.I
)


def no_phone_version(soup):
    """Without this setting, a phone shows the page tiny, as on a computer."""
    tag = soup.find("meta", attrs={"name": lambda name: name and name.lower() == "viewport"})
    content = (tag.get("content") or "").lower() if tag else ""
    return "width" not in content and "initial-scale" not in content


def not_secure(address):
    """The address after all redirects: many old links start with http:// and end up on https://."""
    return address.lower().startswith("http://")


def no_title(soup):
    """The title is the blue line in a Google result. "Home" says nothing about the business."""
    tag = next(
        (tag for tag in soup.find_all("title") if not tag.find_parent("svg")), None
    )  # drawings have titles too
    title = " ".join(tag.get_text().split()).lower() if tag else ""
    return len(title) < 3 or title in EMPTY_TITLES


def title_of(soup):
    return " ".join(soup.title.get_text().split()).lower() if soup.title else ""


def is_robot_check(soup):
    return title_of(soup).startswith(ROBOT_CHECKS)


def is_placeholder(soup, text):
    """Say if there is only a page of the host or of a domain seller, or "coming soon"."""
    title = title_of(soup)
    if any(words in title for words in HOST_PAGES):
        return True
    about = soup.find(
        "meta", attrs={"name": "description"}
    )  # some pages write their text with a script
    text = " ".join(text.split() + ((about.get("content") or "").split() if about else [])).lower()
    return len(text.split()) < 40 and any(words in text for words in UNFINISHED_PAGES)


def no_description(soup):
    """Google often shows this text under the title."""
    names = {"description", "og:description"}
    return not any(
        names & {(tag.get("name") or "").lower(), (tag.get("property") or "").lower()}
        and (tag.get("content") or "").strip()
        for tag in soup.find_all("meta")
    )


def copyright_year(text, this_year):
    """Return the newest year after a ©, or None if there is none or if it is not clear.

    "© 2010 - " with nothing behind it can mean that a script writes the current year there.
    """
    years = []
    for first, dash, last, before in COPYRIGHT.findall(text):
        if dash and not last:
            return None
        years.append(int(last or first or before))
    return max((year for year in years if year <= this_year), default=None)


def has_form(soup):
    """A form to write a message, or a link or a window to book something.

    A search box is not enough.
    """
    if soup.find("textarea") or soup.find("input", type="email"):
        return True
    links = [link.get("href") or link.get("src") or "" for link in soup.find_all(["a", "iframe"])]
    return any(
        word in link.lower() for link in links if "facebook." not in link for word in BOOKING_LINKS
    )


def has_message_form(soup):
    """A form to write a message to the business.

    A comment, a review or a newsletter is something else.
    """
    for text in soup.find_all("textarea"):
        form = text.find_parent("form")
        if not form:
            continue
        names = [
            word
            for tag in (form, text)
            for word in (
                *tag.get("class", []),
                *(tag.get(name, "") for name in ("id", "name", "action")),
            )
        ]
        if not NO_MESSAGE.search(" ".join(names).lower()):
            return True
    return False


def may_have_form(soup):
    """Many website builders add the form with a script.

    Then the page has no fields yet, only a place for them.
    """
    if soup.find(id=SCRIPT_ROOTS):
        return True
    for tag in soup.find_all(True):
        if tag.name in ("html", "body") or tag.name == "form" or tag.find_parent("form"):
            # a real form was already read, and the class of the whole page only names its style
            continue
        names = [
            *tag.get("class", []),
            *(tag.get(name, "") for name in ("id", "src", "data-definition-name")),
        ]
        if FORM_WORD.search(" ".join(names).lower()):
            return True
    return False


def find_problems(soup, text, address, this_year):
    """Return what is wrong with a page, the most important first.

    If you can call or write needs more pages.
    """
    year = copyright_year(text, this_year)
    found = {
        "no version for phones": no_phone_version(soup),
        "no secure connection": not_secure(address),
        "old copyright year": year is not None and this_year - year > OLD,
        "no useful title": no_title(soup),
        "no description for search engines": no_description(soup),
    }
    return [problem for problem in PROBLEMS if found.get(problem)]


def points(problems):
    return sum(PROBLEMS[problem] for problem in problems)


def shows_phone(text):
    """A number like (030) 123 45 67.

    Dates can look the same, but it is better to miss a problem than to invent one.
    """
    return any(
        len(re.sub(r"\D", "", number)) >= 7
        for number in re.findall(r"\+?[\d(][\d ()/.-]{5,}\d", text)
    )


NOT_FOUND, WARNING = "the home page says “not found”", "browsers show a security warning"
PLACEHOLDER = "the address shows only a placeholder"
NOT_READ = {  # why a website was not read -> what the list says
    NOT_FOUND: "broken",
    WARNING: "broken",
    PLACEHOLDER: "no real website",
    "no website known": "no website known",
    "the website no longer exists": "gone",
    "the link is a social network or a directory": "only on another platform",
    "website not visited": "not checked",
}
# Everything that the list can say about a website, the most useful for you first
CHECKS = (
    "broken",
    "no real website",
    "needs work",
    "gone",
    "only on another platform",
    "no website known",
    "small fixes",
    "could not check",
    "not checked",
    "no problem found",
)
REASONS = CHECKS[:6]  # good reasons to contact a business
LOOK_FIRST = tuple(
    check for check in REASONS if check != "needs work"
)  # there can be a better website somewhere
OPENED = (
    "broken",
    "no real website",
    "gone",
)  # the app did not read the website, but it knows what a visitor sees
NEEDS_WORK = 20  # points: one big problem is enough


def explain(place):
    """Return why to contact a business.

    The colour, the reason in a few words, and what else there is to say.
    """
    check = place["website_check"]
    if place.get("closed"):
        return "", "Closed now", "The map says so. It may open again"
    if place.get("chain"):
        return "", explain({**place, "chain": False})[1], "Part of a chain"
    if no_ads(place):
        return "", "Wants no advertising", "The Danish register says so"
    if place.get("namesake"):
        return "", "A place with this name has a website", "It is probably the same business"
    first, *others = place["website_problems"].split("; ")
    if first:
        return (
            "bad" if check == "needs work" else "",
            first.capitalize(),
            ", ".join(others).capitalize(),
        )
    failed = place.get("website_note") or place["note"] or place["remarks"]
    return {
        "broken": ("bad", "Website is broken", failed.capitalize()),
        "no real website": ("bad", "No real website yet", failed.capitalize()),
        "gone": (
            "warn",
            "Website is gone",
            "It can have a new website"
            if trust(place)[0] == OPEN
            else "It may be closed, or have a new website",
        ),
        "only on another platform": (
            "warn",
            "Only on another platform",
            "The map has no website of its own",
        ),
        "no website known": ("", "No website on the map", "It can still have one"),
        "not checked": ("", "Not checked yet", ""),
        "no problem found": ("", "No problem found", "The app does not look at speed or design"),
    }.get(check, ("", "Could not check the website", failed.capitalize()))


LEADS = ("ready", "no contact", "not sure", "skipped")


def lead(place):
    """Return the group of a business: can you contact it, and is there a reason to?"""
    if (
        place["website_check"] not in REASONS
        or place.get("chain")
        or place.get("namesake")
        or place.get("closed")
    ):
        return "skipped"  # a branch of a chain does not buy a website
    if no_ads(place):
        return "skipped"
    if trust(place)[0] == UNSURE:
        return "not sure"  # it may be closed, so look first
    return (
        "ready" if place["phone"] or place["email"] or place.get("contact_form") else "no contact"
    )


def order(place):
    """Sort with this: the most useful businesses first, and chains last."""
    last = bool(place.get("chain")), bool(place.get("namesake"))
    sure = RANK.index(trust(place)[0])
    return (
        *last,
        CHECKS.index(place["website_check"]),
        sure,
        -(place["website_points"] or 0),
        place["name"].casefold(),
    )


def by_group(place):
    """Sort with this: first the businesses that are ready to contact, then the others."""
    return LEADS.index(lead(place)), order(place)


def rate(result):
    """Return one word for the website of a business, with its points and problems."""
    problems, stranger = result.get("problems"), "the website may belong to another business"
    if problems is None or stranger in result["remarks"]:
        return {
            "website_check": NOT_READ.get(result["note"], "could not check"),
            "website_points": "",
            "website_problems": "",
            "website_note": stranger if stranger in result["remarks"] else result["note"],
        }
    total = points(problems)
    check = "needs work" if total >= NEEDS_WORK else "small fixes" if total else "no problem found"
    return {
        "website_check": check,
        "website_points": total,
        "website_problems": "; ".join(problems),
        "website_note": "",
    }
