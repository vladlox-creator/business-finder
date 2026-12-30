"""Look at the first page of a website and find what is wrong with it."""


def no_phone_version(soup):
    """Without this setting, a phone shows the page tiny, as on a computer."""
    tag = soup.find("meta", attrs={"name": lambda name: name and name.lower() == "viewport"})
    return not tag or "width" not in (tag.get("content") or "").lower()
