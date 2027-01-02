"""Recognize the page of a business on Facebook and Instagram. The pages themselves are not opened."""

import re
from collections.abc import Iterable
from urllib.parse import urlsplit

from business_finder.emails import main_domain

NETWORKS = {"facebook": "facebook.com", "instagram": "instagram.com"}
# Parts of the networks that are not the page of a business: a button to share, one post, a person
NOT_A_PAGE = {
    "accounts", "business", "developers", "dialog", "events", "explore", "groups", "hashtag",
    "help", "home.php", "legal", "login", "login.php", "p", "people", "photo", "photo.php",
    "photos", "plugins", "policies", "policy.php", "posts", "privacy", "profile.php", "reel",
    "reels", "share", "share.php", "sharer", "sharer.php", "stories", "terms", "tr", "tv",
    "watch",
}  # fmt: skip
# The companies behind the website often leave their own links there
WEBSITE_BUILDERS = {
    "elementor", "facebook", "facebookapp", "godaddy", "instagram", "jimdo", "shopify",
    "squarespace", "webflow", "weebly", "wix", "wixstudio", "wordpress", "wordpressdotcom",
}  # fmt: skip


def social_page(network: str, text: str, name_is_enough: bool = False) -> str:
    """Return the address of a page on this network in one form, or "" if it is something else.

    The map often has only the name of the page: smilecafe or @smilecafe. Somewhere else, such a
    word can be anything.
    """
    text = text.strip()
    domain = NETWORKS[network]
    if name_is_enough and re.fullmatch(r"@?[\w.-]+", text, re.ASCII):
        path = [text.removeprefix("@")]
    else:
        try:
            url = urlsplit(text if "://" in text else f"https://{text.removeprefix('//')}")
        except ValueError:
            return ""
        if main_domain(url.hostname).replace("fb.com", "facebook.com") != domain:
            return ""
        path = [part for part in url.path.split("/") if part]
    if path and path[0].lower() == "pg":  # an older form of the address
        path = path[1:]
    if not path or path[0].lower() in NOT_A_PAGE | WEBSITE_BUILDERS:
        return ""
    # facebook.com/pages/Smile-Cafe/123456
    kept = path[:3] if path[0].lower() == "pages" else path[:1]
    if kept[0].lower() == "pages" and len(kept) < 3:
        return ""
    if not all(re.fullmatch(r"[\w.%-]+", part) for part in kept):
        return ""
    return f"https://www.{domain}/{'/'.join(kept)}"


def only_page(network: str, links: Iterable[str]) -> str:
    """Return the page that these links lead to. With several, nobody can say which one is right."""
    pages = {page.lower(): page for link in links if (page := social_page(network, link))}
    return min(pages.values()) if len(pages) == 1 else ""
