"""See what a website is built with. Every sign is in the page that was read anyway."""

import re
from typing import Any

import requests

from business_finder.web import api

# What made the website. A sign is a part of the page, in small letters
BUILDERS = {
    "Wix": ("static.parastorage.com", "wix.com website builder"),
    "Squarespace": ("static1.squarespace.com", "squarespace-cdn.com"),
    "Shopify": ("cdn.shopify.com",),
    "Jimdo": ("assets.jimstatic.com", "jimdo creator", "jimdo-storage"),
    "Webflow": ("assets.website-files.com", "data-wf-page", "cdn.prod.website-files.com"),
    "Weebly": ("editmysite.com",),
    "GoDaddy": ("img1.wsimg.com",),
    "IONOS": ("ionos mywebsite",),
    "Framer": ("framerusercontent.com",),
    "Webnode": ("webnode.",),
    "Joomla": ("joomla!", "/media/jui/", "/media/system/js/"),
    "TYPO3": ("typo3 cms", "typo3temp/", "/_assets/"),
    "Drupal": ("drupal-settings-json", "/sites/default/files/"),
    "Contao": ("contao open source cms",),
    "WordPress": ("/wp-content/", "/wp-includes/"),
}
# A visitor can book or order there without a call
BOOKING = {
    "Booksy": ("booksy.com",),
    "Calendly": ("calendly.com",),
    "Doctolib": ("doctolib.",),
    "Fresha": ("fresha.com",),
    "OpenTable": ("opentable.",),
    "Phorest": ("phorest.com",),
    "Resy": ("resy.com",),
    "SimplyBook": ("simplybook.",),
    "TheFork": ("thefork.", "lafourchette."),
    "Treatwell": ("treatwell.",),
    "OnePageBooking": ("onepagebooking.com",),
}
# The business wants to know where its visitors come from, so it probably pays for advertising
ADS = {
    "Google Ads": ("googleadservices.com", "gtag('config', 'aw-", 'gtag("config","aw-', "'aw-"),
    "Meta Pixel": ("connect.facebook.net/en_us/fbevents.js", "fbq('init'", 'fbq("init"'),
    "TikTok Pixel": ("analytics.tiktok.com",),
}
WORDPRESS = re.compile(r'content=["\']wordpress (\d+\.\d+)', re.I)
NEWEST = "https://api.wordpress.org/core/version-check/1.7/"
RELEASES_BEHIND = 5  # WordPress has two or three a year, so this is about two years


def find(page: str) -> dict[str, Any]:
    """Return the builder, its version, the booking tools and the signs of advertising."""
    small = page.lower()

    def names(signs):
        return [name for name, parts in signs.items() if any(part in small for part in parts)]

    builder = next(iter(names(BUILDERS)), "")
    version = WORDPRESS.search(page) if builder == "WordPress" else None
    return {
        "builder": builder,
        "version": version[1] if version else "",
        "booking": names(BOOKING),
        "ads": names(ADS),
    }


def newest_wordpress() -> str:
    """Ask WordPress for its newest version, for example 7.2. Without an answer, nothing is old."""
    try:
        response = api.get(NEWEST, timeout=20)
        response.raise_for_status()
        return ".".join(response.json()["offers"][0]["current"].split(".")[:2])
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
        return ""


def is_old(version: str, newest: str) -> bool:
    """Is a version of WordPress about two years old? After 6.9 comes 7.0."""

    def number(text):
        first, second = text.split(".")
        return int(first) * 10 + int(second)

    return bool(version and newest) and number(newest) - number(version) >= RELEASES_BEHIND
