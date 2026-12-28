"""Find the public email of a business on its own website.

Only addresses of the business itself count, such as info@ or praxis@. An address that looks like
a person's (anna.schmidt@) is never saved, even if it is the only one on the page.
"""
import logging
import queue
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import unquote, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

from web import get_page

logging.getLogger("bs4.dammit").setLevel(logging.ERROR)  # one strange letter on a page is not worth a message
WORKERS = 8  # websites read at the same time. One website always gets one visitor
CONTACT_PAGES = 3  # how many more pages to open when the first page has no email

EMAIL = re.compile(r"(?<![\w.+-])[a-z0-9][\w.+-]*@(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}(?![\w-])", re.I)
# The first part of the address must have one of these words...
ROLES = {"accueil", "anfrage", "anmeldung", "bar", "book", "booking", "bookings", "buchung", "bureau", "cafe",
         "clinic", "contact", "contacto", "email", "empfang", "enquiries", "enquiry", "events", "general", "hallo",
         "hello", "help", "hi", "hola", "hotel", "info", "infos", "inquiries", "inquiry", "kanzlei", "klinik",
         "kontakt", "laden", "mail", "office", "order", "orders", "post", "reception", "reservation",
         "reservations", "reservierung", "restaurant", "rezeption", "sales", "salon", "service", "shop", "store",
         "studio", "support", "team", "termin", "termine", "verwaltung", "willkommen", "zentrale"}
# ...or contain one of these, because people write them together: zahnarztpraxis-mitte@
ROLE_PARTS = ("praxis", "zahn", "dental", "dentist", "kontakt", "contact", "enquir", "reserv", "booking", "buero",
              "atendimento", "bakery", "cafe", "catering", "clinic", "coffee", "comercial", "dentar", "hotel", "kaffee",
              "odonto", "ordinacij", "recepc", "restaurant", "salon", "stomat")
NOT_FOR_CUSTOMERS = {"abuse", "bewerbung", "career", "careers", "datenschutz", "dpo", "gdpr", "hr", "jobs", "karriere",
                     "noreply", "postmaster", "press", "presse", "privacy", "reply", "webmaster"}
FREE_MAIL = re.compile(r"(aol|arcor|btinternet|email|freenet|gmail|gmx|googlemail|hotmail|icloud|live|mail|me|msn"
                       r"|outlook|posteo|t-online|web|yahoo)\.(at|ch|co\.uk|com|de|fr|net|org)")
# Social networks and directories: not the business's own website, and most of them ban programs
NOT_OWN = re.compile(r"(^|\.)(booking\.com|booksy\.com|deliveroo\.\w+|doctolib\.\w+|facebook\.com|fb\.com|fb\.me"
                     r"|fresha\.com|g\.page|goo\.gl|google\.[\w.]+|instagram\.com|jameda\.de|just-eat\.[\w.]+|lieferando\.de"
                     r"|linkedin\.com|linktr\.ee|opentable\.[\w.]+|thefork\.[\w.]+|tiktok\.com|treatwell\.[\w.]+"
                     r"|tripadvisor\.[\w.]+|twitter\.com|ubereats\.com|wa\.me|whatsapp\.com|x\.com|yell\.com|yelp\.[\w.]+"
                     r"|youtube\.com)$", re.I)
CONTACT = ("kontakt", "contact", "contat", "impressum", "imprint", "контакт", "связ", "問い合わせ", "联系", "聯絡",
           "문의", "iletisim", "iletişim", "kapcsolat", "yhteys", "επικοιν", "اتصل", "צור קשר", "ติดต่อ", "lien-he",
           "liên hệ", "hubungi", "legal", "会社概要", "about")  # the best links first


def is_business_email(email):
    """info@ and zahnarztpraxis-mitte@ belong to a business, anna.schmidt@ belongs to a person."""
    name = email.split("@")[0].lower()
    words = set(re.split(r"[\W\d_]+", name))
    if words & NOT_FOR_CUSTOMERS or "noreply" in re.sub(r"\W", "", name):
        return False
    return bool(words & ROLES) or any(part in name for part in ROLE_PARTS)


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


def choose_email(emails, domains=()):
    """Return the best business address, or "".

    With domains, the address must be on one of them or at a free service like Gmail. Another
    domain is often the company that made the website.
    """
    good = []
    for email in dict.fromkeys(email.lower() for email in emails):
        domain = email.split("@")[1]
        own = same_owner(domain, domains)
        if is_business_email(email) and (own or not domains or FREE_MAIL.fullmatch(domain)):
            good.append((not own, not email.startswith("info@"), len(good), email))
    return min(good)[-1] if good else ""


def map_email(text):
    """Return the email that is already on the map, if it belongs to the business."""
    return choose_email(EMAIL.findall(text))


def read_page(page, address):
    """Return the emails and the contact links of a page.

    Only addresses that the page shows openly. If a site hides them from programs, that is its
    choice, so tricks like "info [at] example.com" are not decoded.
    """
    soup = BeautifulSoup(page, "html.parser")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    emails, links = [], []
    for link in soup.find_all("a", href=True):
        href = str(link["href"]).strip()
        if href.lower().startswith("mailto:"):
            emails += EMAIL.findall(unquote(href[7:].split("?")[0]))
            continue
        text = f"{link.get_text(' ')} {unquote(href)}".lower()
        rank = next((number for number, word in enumerate(CONTACT) if word in text), None)
        if rank is None:
            continue
        try:
            url = urljoin(address, href).split("#")[0]
            same_site = main_domain(urlsplit(url).hostname) == main_domain(urlsplit(address).hostname)
        except ValueError:
            continue
        if same_site and url.startswith("http") and url != address.split("#")[0]:
            links.append((rank, url))
    emails += EMAIL.findall(soup.get_text(" "))
    ranked = [url for _, url in sorted(links, key=lambda link: link[0])]
    return emails, list(dict.fromkeys(ranked))


def visit(website):
    """Look for the email of one business. Return it with the reason why there is none."""
    if NOT_OWN.search(urlsplit(website).hostname or ""):
        return "", "the link is a social network or a directory"
    try:
        first = get_page(website)
        domains = {main_domain(urlsplit(url).hostname) for url in (website, first.url)}
        emails, links = read_page(first.content, first.url)
    except PermissionError as problem:
        return "", str(problem)
    except requests.HTTPError as problem:
        return "", f"the website answered with error {problem.response.status_code}"
    except (OSError, requests.RequestException):
        return "", "the website did not answer"
    except Exception as problem:  # strange websites must not stop the others
        return "", f"the page cannot be read: {problem}"[:120]

    found = choose_email(emails, domains)
    for link in links[:CONTACT_PAGES]:
        if found:
            break
        try:
            page = get_page(link)
            more, _ = read_page(page.content, page.url)
        except Exception:  # the other contact pages can still have it
            continue
        emails += more
        found = choose_email(emails, domains)
    if found:
        return found, ""
    return "", "only addresses of people or other companies" if emails else "no email on the website"


def visit_all(websites):
    """Read many websites at once. Yield (website, email, note) as soon as one is done."""
    groups: dict[str, list[str]] = {}
    for website in websites:  # one worker reads all pages of a chain, so it never gets two visitors
        groups.setdefault(main_domain(urlsplit(website).hostname), []).append(website)
    done: queue.Queue[tuple[str, str, str]] = queue.Queue()

    def work(group):
        for website in group:
            done.put((website, *visit(website)))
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
                pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
