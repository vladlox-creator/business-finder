"""Download pages politely and safely: every request of this program goes through here."""

import contextlib
import functools
import html
import ipaddress
import re
import socket
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from typing import Any
from urllib.parse import urljoin, urlsplit

import requests
from protego import Protego
from requests.adapters import HTTPAdapter
from urllib3.exceptions import HTTPError
from urllib3.util.retry import Retry

from business_finder import __version__
from business_finder.rows import Site

BOT_NAME = "business-finder"
USER_AGENT = f"{BOT_NAME}/{__version__} (portfolio project)"
PAUSE = 2  # seconds between two pages of one website
LONGEST_PAUSE = 30  # a site that asks for more is skipped
MAX_BYTES = 3_000_000
MAX_SECONDS = 30
WITH_IPV4 = ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("::/96")

# A small page that only sends the browser to another one: <meta http-equiv="refresh" content="0;
# url=/start">
FORWARD = re.compile(
    r"""<meta[^>]*http-equiv=["']?refresh\b[^>]*content=["']?\s*[0-3]\s*;"""
    r"""\s*url=\s*["']?([^"'>\s]+)""",
    re.I,
)

# The two OpenStreetMap services get a second chance when they are busy. Small websites don't:
# if one does not answer, it is better to leave it alone.
api = requests.Session()
api.headers["User-Agent"] = USER_AGENT
api.mount(
    "https://",
    HTTPAdapter(
        max_retries=Retry(
            total=4,
            backoff_factor=5,
            status_forcelist=[429, 502, 503, 504],
            allowed_methods=["GET", "POST"],
            retry_after_max=90,
        )
    ),
)

Question = Mapping[str, str | float]  # what we ask a service

TIMEOUT = 8, 15  # seconds to connect, and to wait for the next part of the page
SILENT = 300  # seconds in which a server that did not answer is not asked again
silent: dict[str, float] = {}  # website -> when it did not answer
last_visit: dict[str, float] = {}  # website -> when we last asked it for something
own = threading.local()


def session() -> requests.Session:
    """Give every thread its own session, because one session is not made for several threads."""
    if not hasattr(own, "session"):
        own.session = requests.Session()
        own.session.headers["User-Agent"] = USER_AGENT
    return own.session


@contextlib.contextmanager
def time_limit(seconds: float) -> Iterator[None]:
    """After this time, this thread opens no more pages. One bad server must not hold up a search."""
    own.end = time.monotonic() + seconds
    try:
        yield
    finally:
        del own.end


def look_up(host: str) -> list[Any]:
    """Ask twice before saying that a name does not exist.

    Under load, the first answer can be wrong.
    """
    try:
        return socket.getaddrinfo(host, None)
    except socket.gaierror:
        time.sleep(5)
        return socket.getaddrinfo(host, None)


def is_public(address: str) -> bool:
    """Also for the IPv6 forms with an IPv4 address inside.

    64:ff9b::7f00:1 and ::7f00:1 can mean 127.0.0.1.
    """
    ip = ipaddress.ip_address(address)
    if ip.version == 6 and any(ip in network for network in WITH_IPV4):
        ip = ipaddress.ip_address(int(ip) & 0xFFFF_FFFF)
    return ip.is_global


def check_address(url: str) -> None:
    """Allow only normal public websites.

    Anyone can write any link on the map, also http://192.168.1.1 or http://localhost, and a
    program must not open those on your own network. (The name is looked up once here and once by
    the download, so a very determined attacker could still answer differently the second time.)
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise PermissionError("not a web address")
    if parts.port not in (None, 80, 443):
        raise PermissionError("not a normal website port")
    for *_, address in look_up(parts.hostname):
        if not is_public(address[0]):
            raise PermissionError("not a public website")


def download(url: str) -> requests.Response:
    """Get one address, without following redirects, and stop if it is too big or too slow."""
    check_address(url)
    site = "{0.scheme}://{0.netloc}".format(urlsplit(url))
    if hasattr(own, "end") and time.monotonic() > own.end:
        raise requests.ConnectTimeout("this website takes too long")
    if time.monotonic() - silent.get(site, -SILENT) < SILENT:
        raise requests.ConnectTimeout(f"{site} did not answer before")
    if site in last_visit:
        time.sleep(max(0, last_visit[site] + PAUSE - time.monotonic()))
    end = time.monotonic() + MAX_SECONDS
    try:
        with session().get(url, timeout=TIMEOUT, stream=True, allow_redirects=False) as response:
            body = b""
            # read1 returns what has arrived. To wait for a full part could take hours if a website
            # is very slow
            while part := response.raw.read1(50_000, decode_content=True):
                body += part
                if len(body) > MAX_BYTES or time.monotonic() > end:
                    raise ValueError("the page is too big or too slow")
    except requests.ConnectTimeout:
        silent[site] = time.monotonic()
        raise
    except HTTPError as problem:  # requests changes these errors only if it reads the page itself
        raise requests.ConnectionError(problem) from problem
    finally:
        last_visit[site] = time.monotonic()
    response._content = body
    return response


def follow(url: str, check: Callable[[str], object]) -> requests.Response:
    """Get a page and up to 5 redirects. check() sees every address before it is opened."""
    for step in range(6):
        try:
            check(url)
            response = download(url)
        except socket.gaierror as problem:
            if step == 0:
                raise
            # The first name exists. A forward to a wrong one does not mean that the website is gone
            raise requests.ConnectionError(
                f"it forwards to a name that does not exist: {url}"
            ) from problem
        if not response.is_redirect:
            response.url = url
            return response
        url = urljoin(url, response.headers["location"])
    raise ValueError("too many redirects")


@functools.lru_cache(maxsize=10_000)
def robots(site: Site) -> Protego:
    """Read the rules a website has for programs. No robots.txt means everything is allowed."""
    response = follow(f"{site}/robots.txt", lambda url: None)
    if 400 <= response.status_code < 500:
        return Protego.parse("")
    response.raise_for_status()
    return Protego.parse(response.text)


def check_robots(url: str) -> None:
    check_address(url)
    rules = robots("{0.scheme}://{0.netloc}".format(urlsplit(url)))
    if not rules.can_fetch(url, BOT_NAME):
        raise PermissionError("robots.txt does not allow this page")
    delay = rules.crawl_delay(BOT_NAME) or 0
    if delay > LONGEST_PAUSE:
        raise PermissionError("robots.txt asks for very long pauses")
    time.sleep(max(0, delay - PAUSE))


def get_page(url: str, again: bool = True) -> requests.Response:
    """Download a page of a business website, only if its robots.txt allows it.

    Go on once if it only forwards.
    """
    response = follow(url, check_robots)
    response.raise_for_status()
    if "html" not in response.headers.get("content-type", "html"):
        raise ValueError("not a web page")
    small = response.text if again and len(response.content) < 3000 else ""
    # Inside of <noscript> it is only for browsers without scripts
    if (forward := FORWARD.search(small)) and "<noscript" not in small.lower():
        return get_page(urljoin(response.url, html.unescape(forward[1])), again=False)
    return response
