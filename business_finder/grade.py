"""Give the website of a business a grade, like at school: A is very good, and F is very bad.

It only counts what the program has seen on the pages. It knows nothing about the speed, the design
or the pictures, so an A means "nothing of this is missing" and not "a beautiful website".
"""

from typing import Any

from business_finder.rows import Place

LETTERS = ((90, "A"), (75, "B"), (60, "C"), (40, "D"), (0, "F"))
# The parts of the grade: how much they count, and what they are about
PARTS = {
    "Website": (50, "Does it open safely, and does it fit on a phone?"),
    "Contact": (30, "Can a visitor call or write at once?"),
    "Search engines": (20, "Does Google get a title and a text to show?"),
}
BAD = {
    "broken": ("The website does not open", "Visitors see an error or a warning of the browser."),
    "gone": ("The website is gone", "The address does not exist any more."),
    "no real website": ("There is only a placeholder", "The address shows no real page yet."),
    "only on another platform": (
        "There is no website of its own",
        "The link leads to a page on another platform, with its rules and its advertising.",
    ),
}
# What is missing -> the part, the points that it costs there, and what to say about it
FIXES = {
    "no version for phones": (
        "Website", 45, "It does not fit on a phone",
        "A phone shows the page tiny, and visitors have to zoom in.",
    ),
    "no secure connection": (
        "Website", 35, "Browsers show “Not secure”",
        "The connection is not encrypted. A certificate is often free.",
    ),
    "old version": (
        "Website", 10, "The program behind the website is old",
        "It is a WordPress of about two years ago or older.",
    ),
    "old copyright year": (
        "Website", 10, "It looks forgotten", "The year at the bottom is several years old.",
    ),
    "no phone": ("Contact", 50, "The phone number is missing", "No page that was read shows it."),
    "no email": (
        "Contact", 50, "It is hard to write",
        "No page that was read shows an email or a form for a message.",
    ),
    "no useful title": (
        "Search engines", 50, "The title says too little",
        "Google shows the title as the big line of a result.",
    ),
    "no description for search engines": (
        "Search engines", 50, "There is no description",
        "Google gets no text to show under the title.",
    ),
}  # fmt: skip


def letter(score: float) -> str:
    return next(name for least, name in LETTERS if score >= least)


def missing(place: Place) -> list[str]:
    """Return what the website does not have, as names of FIXES."""
    found = [problem for problem in place["website_problems"].split("; ") if problem in FIXES]
    if place.get("old_version"):
        found.append("old version")
    if not place["shows"]["phone"]:
        found.append("no phone")
    if not place["shows"]["writing"]:
        found.append("no email")
    return found


def grade(place: Place) -> dict[str, Any] | None:
    """Return the score, the letter, the parts and what to fix first.

    None means that nobody can say it: there is no website, or it could not be read.
    """
    bad = BAD.get(place["website_check"])
    if bad:
        parts = [
            {"name": name, "score": 0, "letter": "F", "about": PARTS[name][1]} for name in PARTS
        ]
        return {"score": 0, "letter": "F", "parts": parts, "fixes": [bad]}
    if (
        "shows" not in place or place["website_points"] == ""
    ):  # or it was checked before version 1.5
        return None
    gaps = missing(place)
    parts, total = [], 0.0
    for name, (weight, about) in PARTS.items():
        score = max(0, 100 - sum(FIXES[gap][1] for gap in gaps if FIXES[gap][0] == name))
        total += score * weight / 100
        parts.append({"name": name, "score": score, "letter": letter(score), "about": about})
    # The biggest loss first
    gaps.sort(key=lambda gap: -FIXES[gap][1] * PARTS[FIXES[gap][0]][0])
    fixes = [FIXES[gap][2:] for gap in gaps]
    return {"score": round(total), "letter": letter(total), "parts": parts, "fixes": fixes}


def built_with(place: Place) -> str:
    """WordPress 5.8, or only Wix, because the others don't say their version."""
    return " ".join(filter(None, (place.get("builder"), place.get("version"))))


def average(places: list[Place]) -> dict[str, int]:
    """Return the usual score of these websites, in all and for every part. Empty if there is none."""
    marks = [mark for place in places if (mark := grade(place))]
    if not marks:
        return {}
    return {
        "all": round(sum(mark["score"] for mark in marks) / len(marks)),
        **{
            name: round(sum(mark["parts"][index]["score"] for mark in marks) / len(marks))
            for index, name in enumerate(PARTS)
        },
    }
