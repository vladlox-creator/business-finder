import socket

import pytest
from requests import Response
from requests.structures import CaseInsensitiveDict

from business_finder import web


def answer(status=200, text="", **headers):
    response = Response()
    response.status_code = status
    response._content = text.encode()
    response.headers = CaseInsensitiveDict({"content-type": "text/html", **headers})
    return response


@pytest.fixture
def internet(monkeypatch):
    """A small pretend internet: address -> answer. Remembers what was opened."""
    pages, opened = {}, []

    def download(url):
        web.check_address(url)
        opened.append(url)
        if url not in pages:
            return answer(404)
        return pages[url]

    monkeypatch.setattr(web, "download", download)
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port: [
            (0, 0, 0, "", ("192.168.1.1" if host == "router.example" else "93.184.215.14", 0))
        ],
    )
    web.robots.cache_clear()
    return pages, opened


def test_robots_is_read_first_and_obeyed(internet):
    pages, opened = internet
    pages["https://a.example/robots.txt"] = answer(text="User-agent: *\nDisallow: /private")
    pages["https://a.example/"] = answer(text="hello")
    assert web.get_page("https://a.example/").text == "hello"
    assert opened == ["https://a.example/robots.txt", "https://a.example/"]
    with pytest.raises(PermissionError, match="does not allow"):
        web.get_page("https://a.example/private/team")
    assert opened[-1] == "https://a.example/", "the page itself was never opened"


def test_a_site_with_broken_robots_is_left_alone(internet):
    pages, opened = internet
    pages["https://a.example/robots.txt"] = answer(503)
    with pytest.raises(OSError):
        web.get_page("https://a.example/")
    assert opened == ["https://a.example/robots.txt"]


def test_the_rules_of_the_new_site_count_after_a_redirect(internet):
    pages, _ = internet
    pages["https://a.example/"] = answer(301, location="https://b.example/home")
    pages["https://b.example/robots.txt"] = answer(text="User-agent: *\nDisallow: /")
    pages["https://b.example/home"] = answer(text="secret")
    with pytest.raises(PermissionError):
        web.get_page("https://a.example/")


def test_a_page_that_only_forwards(internet):
    pages, _ = internet
    forward = '<META HTTP-EQUIV="refresh" CONTENT="0;URL=/start?a=1&amp;b=2">'
    pages["https://a.example/"] = answer(text=forward)
    pages["https://a.example/start?a=1&b=2"] = answer(text=forward.replace("/start", "/again"))
    assert web.get_page("https://a.example/").url == "https://a.example/start?a=1&b=2", "only once"
    for other in (
        f"<noscript>{forward}</noscript>",
        forward.replace('"0;', '"300;'),
        forward + "word " * 1000,
    ):
        pages["https://b.example/"] = answer(text=other)
        assert web.get_page("https://b.example/").url == "https://b.example/"
    pages["https://b.example/"] = answer(text=forward.replace("/start", "http://router.example/"))
    with pytest.raises(PermissionError, match="not a public"):
        web.get_page("https://b.example/")


def test_a_forward_to_a_wrong_name_is_not_a_missing_website(internet, monkeypatch):
    pages, _ = internet
    known = socket.getaddrinfo

    def getaddrinfo(host, port):
        if host.endswith("robots.txt") or host == "gone.example":
            raise socket.gaierror
        return known(host, port)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(web.time, "sleep", lambda seconds: None)
    pages["https://a.example/robots.txt"] = answer(301, location="https://www.a.examplerobots.txt")
    with pytest.raises(web.requests.ConnectionError):
        web.get_page("https://a.example/")
    with pytest.raises(socket.gaierror):
        web.get_page("https://gone.example/")


def test_a_redirect_loop_ends(internet):
    pages, _ = internet
    pages["https://a.example/"] = answer(302, location="/")
    with pytest.raises(ValueError, match="too many"):
        web.get_page("https://a.example/")


@pytest.mark.parametrize(
    "url",
    ["http://router.example/", "file:///etc/passwd", "http://a.example:8080/", "ftp://a.example/"],
)
def test_only_public_websites_are_opened(internet, url):
    with pytest.raises(PermissionError):
        web.get_page(url)
    assert internet[1] == []


def test_a_redirect_to_the_home_network_is_refused(internet):
    pages, opened = internet
    pages["https://a.example/"] = answer(302, location="http://router.example/")
    with pytest.raises(PermissionError, match="public"):
        web.get_page("https://a.example/")
    assert "http://router.example/" not in opened


def test_files_are_not_pages(internet):
    internet[0]["https://a.example/menu"] = answer(**{"content-type": "application/pdf"})
    with pytest.raises(ValueError, match="not a web page"):
        web.get_page("https://a.example/menu")


def test_long_pauses_and_crawl_delay(internet, monkeypatch):
    waited = []
    monkeypatch.setattr(web.time, "sleep", waited.append)
    pages, _ = internet
    pages["https://a.example/robots.txt"] = answer(text="User-agent: *\nCrawl-delay: 10")
    pages["https://a.example/"] = answer(text="hello")
    web.get_page("https://a.example/")
    assert waited == [10 - web.PAUSE]
    pages["https://b.example/robots.txt"] = answer(text="User-agent: *\nCrawl-delay: 600")
    with pytest.raises(PermissionError, match="long"):
        web.get_page("https://b.example/")


class Stream:
    """A server that never stops sending."""

    is_redirect = False

    def __init__(self, size=50_000):
        self.size, self.raw = size, self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def read1(self, size, decode_content):
        return b"x" * min(size, self.size)


def test_endless_pages_are_cut_off_and_visits_are_spaced(monkeypatch):
    waited = []
    monkeypatch.setattr(web, "check_address", lambda url: None)
    monkeypatch.setattr(web.time, "sleep", waited.append)
    monkeypatch.setattr(web.requests.Session, "get", lambda self, url, **options: Stream())
    for _ in range(2):
        with pytest.raises(ValueError, match="too big"):
            web.download("https://endless.example/")
    assert len(waited) == 1 and 1 < waited[0] <= web.PAUSE


def test_a_page_that_comes_byte_by_byte(monkeypatch):
    """A limit that is only checked after a big part would wait for hours."""
    clock = iter(range(1000))
    monkeypatch.setattr(web, "check_address", lambda url: None)
    monkeypatch.setattr(web.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(web.requests.Session, "get", lambda self, url, **options: Stream(size=1))
    with pytest.raises(ValueError, match="too slow"):
        web.download("https://slow.example/")
    assert next(clock) < web.MAX_SECONDS + 5


def test_a_website_that_hangs_up(monkeypatch):
    def read1(*args, **options):
        raise web.HTTPError("the other side hung up")

    broken = Stream()
    broken.read1 = read1
    monkeypatch.setattr(web, "check_address", lambda url: None)
    monkeypatch.setattr(web.requests.Session, "get", lambda self, url, **options: broken)
    with pytest.raises(web.requests.ConnectionError):
        web.download("https://broken.example/")


def test_a_name_is_looked_up_twice(monkeypatch):
    answers = [socket.gaierror(), ["found"], socket.gaierror(), socket.gaierror()]

    def getaddrinfo(host, port):
        result = answers.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    assert web.look_up("busy.example") == ["found"]
    with pytest.raises(socket.gaierror):
        web.look_up("gone.example")


@pytest.mark.parametrize(
    "address, public",
    [
        ("93.184.215.14", True),
        ("2606:4700::1111", True),
        ("64:ff9b::5db8:d70e", True),
        ("127.0.0.1", False),
        ("::1", False),
        ("::ffff:10.0.0.1", False),
        ("64:ff9b::7f00:1", False),
        ("::7f00:1", False),
    ],
)
def test_addresses_in_your_own_network(address, public):
    assert web.is_public(address) is public


def test_a_server_that_does_not_answer_is_not_asked_again(monkeypatch):
    """Every try can take a minute, and a search waits for the slowest website."""
    asked = []

    def get(self, url, **options):
        asked.append(url)
        raise web.requests.ConnectTimeout

    monkeypatch.setattr(web, "check_address", lambda url: None)
    monkeypatch.setattr(web.requests.Session, "get", get)
    monkeypatch.setattr(web, "silent", {})
    for address in "http://dead.example/", "http://dead.example/kontakt", "https://dead.example/":
        with pytest.raises(web.requests.ConnectTimeout):
            web.download(address)
    assert asked == ["http://dead.example/", "https://dead.example/"]  # https can still work
    monkeypatch.setattr(web, "SILENT", 0)
    with pytest.raises(web.requests.ConnectTimeout):
        web.download("http://dead.example/")
    assert len(asked) == 3


def test_a_time_limit_for_one_website(monkeypatch):
    clock, asked = [0.0], []

    def get(self, url, **options):
        asked.append(url)
        clock[0] += 50  # every answer takes this long
        raise web.requests.exceptions.SSLError

    monkeypatch.setattr(web, "check_address", lambda url: None)
    monkeypatch.setattr(web.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(web.requests.Session, "get", get)
    with web.time_limit(60):
        for number in range(5):
            with pytest.raises(web.requests.RequestException):
                web.download(f"https://slow{number}.example/")
    assert len(asked) == 2
    with pytest.raises(web.requests.RequestException):
        web.download("https://next.example/")
    assert len(asked) == 3  # the limit is over
