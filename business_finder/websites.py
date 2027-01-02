"""Read the websites of the businesses and compare them with the map."""

import logging
import queue
import re
import socket
import ssl
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from urllib.parse import unquote, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup, Tag

from business_finder import tech
from business_finder.check import (
    CONFIRMED,
    DIFFERENT,
    MAP_ONLY,
    TAKEN,
    check_address,
    check_phone,
    opening_hours,
    phone_key,
    simple_street,
    simplify,
    structured,
)
from business_finder.emails import EMAIL, choose_email, is_named_after, main_domain, map_email
from business_finder.overture import is_own_name
from business_finder.places import meters
from business_finder.rows import Place, Result, Site
from business_finder.score import (
    NOT_FOUND,
    PLACEHOLDER,
    PROBLEMS,
    WARNING,
    find_problems,
    has_form,
    has_message_form,
    is_placeholder,
    is_robot_check,
    may_have_form,
    shows_phone,
)
from business_finder.social import only_page
from business_finder.web import get_page, time_limit
from business_finder.words import CONTACT_LINKS, is_directory

logging.getLogger("bs4.dammit").setLevel(
    logging.ERROR
)  # one strange letter on a page is not worth a message
LONGEST = 180  # seconds for one website. Some ask for a pause of 30 seconds between two pages
WORKERS = 8  # websites read at the same time. One website always gets one visitor
CONTACT_PAGES = 3  # how many more pages to open when the first page does not show everything


def contact_link(link: Tag, address: str) -> tuple[int, str] | None:
    """Return how good a contact link is and its full address, or None."""
    href = str(link["href"]).strip()
    text = f"{link.get_text(' ')} {unquote(href)}".lower()
    ranks = [rank for rank, word in enumerate(CONTACT_LINKS) if word in text]
    if not ranks:
        return None
    try:
        url = urljoin(address, href).split("#")[0]
        same_site = main_domain(urlsplit(url).hostname) == main_domain(urlsplit(address).hostname)
    except ValueError:  # not a real address
        return None
    if not same_site or not url.startswith("http") or url == address.split("#")[0]:
        return None
    return ranks[0], url


def page_name(url: str) -> str:
    """The same page can have many addresses: http://www.a.example/shop/ and https://a.example/shop#top."""
    return re.sub(r"^https?://(www\.)?", "", url.split("#")[0]).rstrip("/")


def other_page(link: Tag, address: str) -> str | None:
    """Return the name of another page of this site, or None.

    A contact link to another site is called "contact".
    """
    href = str(link["href"]).strip()
    try:
        url = urljoin(address, href)
        same_site = main_domain(urlsplit(url).hostname) == main_domain(urlsplit(address).hostname)
    except ValueError:  # not a real address
        return None
    if not url.startswith("http") or page_name(url) == page_name(address):
        return None
    if same_site:
        return (
            None
            if re.search(r"\.(avif|gif|jpe?g|png|svg|webp)$", urlsplit(url).path, re.I)
            else page_name(url)
        )
    return "contact" if re.search(r"contact|kontakt", link.get_text(" "), re.I) else None


def read_page(page: str | bytes, address: str) -> Site:
    """Return what a page shows: the text, emails, phones, addresses and the links to contact pages.

    Only addresses that the page shows openly. If a site hides them from programs, that is its
    choice, so tricks like "info [at] example.com" are not decoded.
    """
    code = page if isinstance(page, str) else page.decode("utf-8", errors="ignore")
    soup = BeautifulSoup(page, "html.parser")
    found, phones, addresses = structured(soup)
    hours = opening_hours(soup)
    form, hidden_form = has_form(soup), may_have_form(soup)
    contact_form = address if has_message_form(soup) else ""
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    links, others, hrefs = [], set(), set()
    for link in soup.find_all("a", href=True):
        others.add(other_page(link, address))
        href = str(link["href"]).strip()
        hrefs.add(href)
        if href.lower().startswith("mailto:"):
            found.append(unquote(href[7:].split("?")[0]))
        elif href.lower().startswith("tel:"):
            number = unquote(href[4:]).strip()
            if phone_key(number):
                phones.append(number)
        elif contact := contact_link(link, address):
            links.append(contact)
    text = soup.get_text(" ")
    links.sort(key=lambda link: link[0])
    return {
        "text": text,
        "tech": tech.find(code),
        "placeholder": is_placeholder(soup, text),
        "robot_check": is_robot_check(soup),
        "form": form,
        "hidden_form": hidden_form,
        "contact_form": contact_form,
        "problems": find_problems(soup, text, address, date.today().year),
        "emails": [email.lower() for part in [*found, text] for email in EMAIL.findall(part)],
        "phones": phones,
        "addresses": addresses,
        "hours": hours,
        "others": others - {None},
        "hrefs": hrefs,
        "links": list(dict.fromkeys(url for _, url in links)),
    }


def is_about(place: Place, site: Site, result: Result, domains: set[str]) -> bool:
    """The page shows the name or a detail of the business, or its address has the name.

    Smile.example.
    """
    return (
        CONFIRMED in (result["email_status"], result["phone_status"], result["address_status"])
        or simplify(place["name"]) in simplify(site["text"])
        or any(is_named_after(domain.split(".")[0] + "@", place) for domain in domains)
    )


def cannot_contact(site: Site) -> bool:
    """Say if the pages show no email, phone, form or booking link.

    A script could also build a form later, so then the answer is no.
    """
    return not (
        site["emails"]
        or site["phones"]
        or site["form"]
        or site["hidden_form"]
        or shows_phone(site["text"])
    )


def why_no_email(site: Site, stranger: bool) -> str:
    if stranger:
        return "the website may belong to another business"
    if site["emails"]:
        return "only addresses of people or other companies"
    return "no email on the website"


def compare(place: Place, site: Site, domains: set[str], chain: bool) -> Result:
    """Return the details of a business after reading its website, with a status for each."""
    known = map_email(place["map_email"])
    known_is_shown = known in site["emails"]
    phone, phone_status = check_phone(place["phone"], site, chain)
    address, postcode, address_status = check_address(place, site, chain)

    # Old domains get new owners. If something is different and nothing is the same, take nothing
    # from there
    something_same = known_is_shown or CONFIRMED in (phone_status, address_status)
    stranger = DIFFERENT in (phone_status, address_status) and not something_same
    # Overture sometimes has the website of somebody else
    nothing_same = MAP_ONLY in (phone_status, address_status) and not something_same
    if place.get("unsure_website") and nothing_same and not is_own_name(place["website"], place):
        stranger = True
    if stranger and phone_status == TAKEN:
        phone, phone_status = "", ""

    new = "" if stranger or known_is_shown else choose_email(site["emails"], domains, place)
    if known_is_shown:
        email, email_status = known, CONFIRMED
    elif new:
        email, email_status = new, TAKEN
    else:
        email, email_status = known, MAP_ONLY if known else ""

    # The page of a chain is for all its places, and that of a stranger for somebody else
    hrefs = () if stranger or chain else site["hrefs"]
    remarks = []
    if stranger:
        remarks.append("the website may belong to another business")
    if new and known:
        remarks.append(f"the map has the email {known}")
    if phone_status == DIFFERENT:
        remarks.append(f"the website shows the phone {site['phones'][0]}")
    if address_status == DIFFERENT:
        remarks.append(f"the website shows the address {site['addresses'][0]['street']}")
    if chain and email_status in (CONFIRMED, TAKEN) and not is_named_after(email, place):
        remarks.append("the email is for the head office or for several places")
    return {
        "email": email,
        "phone": phone,
        "address": address,
        "postcode": postcode,
        "email_status": email_status,
        "phone_status": phone_status,
        "address_status": address_status,
        "remarks": remarks,
        "read": True,
        "contact_form": "" if stranger else site["contact_form"],
        "facebook": only_page("facebook", hrefs),
        "instagram": only_page("instagram", hrefs),
        "site_hours": "" if stranger or chain else site["hours"],
        "note": "" if email else why_no_email(site, stranger),
    }


def has_secure_version(address: str) -> bool:
    """Some websites have https:// but don't send visitors there. Browsers often find it themselves."""
    try:
        return get_page("https://" + address.split("://")[1]).url.startswith("https://")
    except Exception:  # no certificate, a wrong one, or no answer
        return False


def is_finished(result: Result) -> bool:
    """There is no reason to open more pages: nothing is missing or in doubt."""
    return all(
        result[status] in (CONFIRMED, TAKEN)
        for status in ("email_status", "phone_status", "address_status")
    )


SOCIAL = "the link is a social network or a directory"
OLD_LINK = "the link is old, and the home page does not show this business"

BAD_CERTIFICATE = (
    10,
    18,
    62,
)  # OpenSSL's numbers for: too old, made by the website itself, for another name


def what_is_broken(problem: Exception) -> str:
    """Return what every visitor sees, or "" if maybe only this program has a problem.

    A slow answer, error 403 or an incomplete certificate is no proof: browsers can still open such
    a website.
    """
    if isinstance(problem, requests.HTTPError):
        return NOT_FOUND if problem.response.status_code in (404, 410) else ""
    cause: BaseException | None = problem
    while cause and not isinstance(cause, ssl.SSLError):  # requests puts its own errors around it
        cause = cause.__context__
    bad = getattr(cause, "verify_code", 0) in BAD_CERTIFICATE
    return WARNING if bad or getattr(cause, "reason", "") == "TLSV1_UNRECOGNIZED_NAME" else ""


def home_pages(website: str) -> list[str]:
    """Return the ways to the home page: as in the link, and secure with and without www.

    Not http:// for a link with https://. Browsers warn there too, and it often shows only a page of
    the host.
    """
    host = urlsplit(website).hostname or ""
    other = host.removeprefix("www.") if host.startswith("www.") else f"www.{host}"
    return [urljoin(website, "/"), f"https://{host}/", f"https://{other}/"]


def first_page(website: str) -> tuple[requests.Response, str]:
    """Return the page of the link and its address.

    For an old or broken link, try every way to the home page. So a website is only called broken or
    gone if no way leads to it. The name in the link counts most: if it has a proof, it does not
    matter that the name with or without www has no secure connection at all.
    """
    unclear: Exception | None = None
    proof: Exception | None = None
    unclear_too: Exception | None = None
    gone: Exception | None = None
    for address in dict.fromkeys([website, *home_pages(website)]):
        try:
            return get_page(address), address
        except socket.gaierror as problem:  # many websites exist only with or only without www
            gone = gone or problem
        except requests.RequestException as problem:
            if what_is_broken(problem):
                proof = proof or problem
            elif not isinstance(problem, requests.exceptions.SSLError):
                raise
            elif urlsplit(address).hostname == urlsplit(website).hostname:
                unclear = unclear or problem
            else:
                unclear_too = problem
    raise unclear or proof or unclear_too or gone or ValueError("no address to try")


def not_read(note: str, *remarks: str) -> Result:
    return {"note": note, "remarks": list(remarks), "read": False}


def why_it_failed(problem: Exception) -> Result:
    """Turn the error of a website into a note for the list."""
    if isinstance(problem, PermissionError):
        return not_read(str(problem))
    if isinstance(problem, socket.gaierror):
        gone = "the website no longer exists"
        return not_read(gone, f"possibly closed: {gone}")
    if isinstance(problem, requests.HTTPError) and not what_is_broken(problem):
        return not_read(f"the website answered with error {problem.response.status_code}")
    if isinstance(problem, (OSError, requests.RequestException)):
        return not_read(what_is_broken(problem) or "the website did not answer")
    return not_read(f"the page cannot be read: {problem}"[:120])


def add_page(site: Site, more: Site) -> None:
    """Add what another page of the same website shows."""
    site["text"] += " " + more["text"]
    site["emails"] += more["emails"]
    site["phones"] += more["phones"]
    site["addresses"] += [one for one in more["addresses"] if one not in site["addresses"]]
    site["others"] |= more["others"]
    site["hrefs"] |= more["hrefs"]
    for name in "booking", "ads":
        new = [one for one in more["tech"][name] if one not in site["tech"][name]]
        site["tech"][name] += new
    for name in "hours", "form", "hidden_form", "contact_form":
        site[name] = site[name] or more[name]


def find_all_problems(site: Site, address: str, pages: set[str]) -> list[str]:
    """Return the problems of a website, the worst first. Pages are the ones that were read."""
    problems = list(site["problems"])
    if "no secure connection" in problems and has_secure_version(address):
        problems.remove("no secure connection")
    read_everything = site["others"] <= pages  # another page can still have a phone number
    if cannot_contact(site) and read_everything:
        problems.append("no way to write, call or book")
    return sorted(problems, key=list(PROBLEMS).index)


def visit(website: str, places: list[Place], chain: bool = False) -> list[Result]:
    """Read a website and compare it with its places.

    Return one result for each, or why it did not work.
    """

    def for_all(result: Result) -> list[Result]:
        return [result] * len(places)

    if is_directory(urlsplit(website).hostname):
        return for_all(not_read(SOCIAL))
    try:
        first, address = first_page(website)
        domains = {main_domain(urlsplit(url).hostname) for url in (website, first.url)}
        site = read_page(first.content, first.url)
    except Exception as problem:  # strange websites must not stop the others
        return for_all(why_it_failed(problem))
    if site["robot_check"]:
        return for_all(not_read("the website only opens for people"))
    if site["placeholder"]:
        return for_all(not_read(PLACEHOLDER))

    results = [compare(place, site, domains, chain) for place in places]
    pages = {page_name(first.url)}
    for link in site["links"][:CONTACT_PAGES]:
        if all(map(is_finished, results)):
            break
        try:
            page = get_page(link)
            more = read_page(page.content, page.url)
        except Exception:  # the other contact pages can still have it
            continue
        pages |= {page_name(link), page_name(page.url)}
        add_page(site, more)
        results = [compare(place, site, domains, chain) for place in places]

    if len(site["text"].split()) < 20 and not site["emails"]:
        return for_all(not_read("the website is empty without a browser"))
    problems = find_all_problems(site, first.url, pages)
    shows = {
        "phone": bool(site["phones"]) or shows_phone(site["text"]),
        "writing": bool(site["emails"] or site["form"] or site["hidden_form"]),
    }
    # An old link can lead to the home page of a menu service. That says nothing about the business
    old_link = page_name(address) != page_name(website)
    return [
        not_read(OLD_LINK)
        if old_link and not is_about(place, site, result, domains)
        else {**result, "problems": problems, "shows": shows, **site["tech"]}
        for place, result in zip(places, results, strict=True)
    ]


def visit_all(websites: dict[str, list[Place]]) -> Iterator[tuple[str, list[Result]] | None]:
    """Read many websites at once. websites is {address: its places}.

    Yield (address, results) as soon as one is done, and None after every second without news.
    """
    groups: dict[str, list[str]] = {}
    for website in websites:  # one worker reads all pages of a chain, so it never gets two visitors
        groups.setdefault(main_domain(urlsplit(website).hostname), []).append(website)
    done: queue.Queue[tuple[str, list[dict]]] = queue.Queue()

    def work(group):
        for website in group:
            with time_limit(LONGEST):
                results = visit(website, websites[website], is_chain(website, websites))
            done.put((website, results))

    pool = ThreadPoolExecutor(WORKERS)
    try:
        for group in groups.values():
            pool.submit(work, group)
        left = len(websites)
        while left:
            try:
                yield done.get(timeout=1)  # wake up every second, so Ctrl+C works on Windows
                left -= 1
            except queue.Empty:
                yield None  # so the caller can stop, also if the last websites are slow
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def are_apart(place: Place, other: Place) -> bool:
    """Your own list has no positions. There, another address is another place."""
    if place["latitude"] or other["latitude"]:
        return meters(place, other) > 100
    return simple_street(place["address"]) != simple_street(other["address"])


def is_chain(website: str, websites: dict[str, list[Place]]) -> bool:
    """One website for businesses in different streets: its details can be those of another branch."""
    host = urlsplit(website).hostname
    places = [
        place
        for other, group in websites.items()
        if urlsplit(other).hostname == host
        for place in group
    ]
    return any(are_apart(places[0], place) for place in places)
