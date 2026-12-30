"""Look at the first page of a website and find what is wrong with it."""

# Titles that a website program writes when nobody changed them
EMPTY_TITLES = {"home", "home page", "homepage", "index", "my site", "new page", "startseite", "untitled",
                "untitled document", "website", "welcome"}


def no_phone_version(soup):
    """Without this setting, a phone shows the page tiny, as on a computer."""
    tag = soup.find("meta", attrs={"name": lambda name: name and name.lower() == "viewport"})
    return not tag or "width" not in (tag.get("content") or "").lower()


def not_secure(address):
    """The address after all redirects: many old links start with http:// and end up on https://."""
    return address.lower().startswith("http://")


def no_title(soup):
    """The title is the blue line in a Google result. "Home" says nothing about the business."""
    tag = next((tag for tag in soup.find_all("title") if not tag.find_parent("svg")), None)  # drawings have titles too
    title = " ".join(tag.get_text().split()).lower() if tag else ""
    return len(title) < 3 or title in EMPTY_TITLES


def no_description(soup):
    """Google often shows this text under the title."""
    names = {"description", "og:description"}
    return not any(names & {(tag.get("name") or "").lower(), (tag.get("property") or "").lower()}
                   and (tag.get("content") or "").strip() for tag in soup.find_all("meta"))
