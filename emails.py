"""Read the website of a business: find its public email, and check its phone and address.

Only addresses of the business itself count, such as info@ or praxis@. An address that looks like
a person's (anna.schmidt@) is never saved, even if it is the only one on the page.
"""
import logging
import queue
import re
import socket
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import unquote, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

from check import CONFIRMED, DIFFERENT, MAP_ONLY, TAKEN, check_address, check_phone, phone_key, simple, structured
from places import meters
from web import get_page

logging.getLogger("bs4.dammit").setLevel(logging.ERROR)  # one strange letter on a page is not worth a message
WORKERS = 8  # websites read at the same time. One website always gets one visitor
CONTACT_PAGES = 3  # how many more pages to open when the first page does not show everything

EMAIL = re.compile(r"(?<![\w.+-])[a-z0-9][\w.+-]*@(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}(?![\w-])", re.I)
# The first part of the address must have one of these words...
ROLES = {"accueil", "anfrage", "anmeldung", "bar", "bistro", "bistrot", "bonjour", "book", "booking", "bookings",
         "buchung", "bureau", "cafe", "clinic", "commande", "commandes", "contact", "contacto", "email", "empfang",
         "enquiries", "enquiry", "events", "general", "hallo", "hello", "help", "hi", "hola", "hotel", "info", "infos",
         "inquiries", "inquiry", "kanzlei", "klinik", "kontakt", "laden", "mail", "office", "order", "orders", "post",
         "reception", "reservation", "reservations", "reservierung", "restaurant", "rezeption", "sales", "salon",
         "service", "shop", "store", "studio", "support", "team", "termin", "termine", "verwaltung", "willkommen",
         "zentrale",
         # Polish, Portuguese and Spanish, Italian, Dutch
         "biuro", "gabinet", "lecznica", "przychodnia", "recepcja", "rejestracja", "restauracja", "sekretariat",
         "sklep",
         "atencion", "cita", "citas", "clinica", "consultorio", "correo", "farmacia", "geral", "informacion", "loja", "reservas",
         "restaurante", "tienda",
         "accoglienza", "ambulatorio", "amministrazione", "informazioni", "negozio", "prenotazioni", "ristorante",
         "segreteria",
         "afspraak", "afspraken", "balie", "praktijk", "receptie", "reserveren", "tandarts", "welkom", "winkel"}
# ...or contain one of these, because people write them together: zahnarztpraxis-mitte@
ROLE_PARTS = ("ambulator", "praxis", "zahn", "dental", "dentist", "kontakt", "contact", "enquir", "reserv", "booking", "buero",
              "atendimento", "bakery", "cafe", "catering", "clinic", "coffee", "comercial", "dentar", "hotel", "kaffee",
              "gabinet", "klinik", "lecznic", "odonto", "ordinacij", "przychodni", "recep", "rejestracj", "restaurant",
              "ristorant", "salon", "stomat", "tandarts", "traiteur", "veterinar", "weteryn")
TITLES = {"dr", "dres", "dra", "prof"}  # Dr. Schmidt is a person, also when it is the name of a business
NAMED_AFTER_PEOPLE = {"beauty salon", "dentist", "doctor", "hairdresser", "lawyer", "photographer",
                      "physiotherapist", "tattoo studio", "vet"}
ARTICLES = {"cafe", "das", "der", "die", "el", "het", "il", "la", "las", "le", "les", "lo", "los",
            "os", "the"}
# No person has one of these words in the name
GENERIC = ROLES | {"bakery", "bikes", "bistro", "books", "coffee", "crepes", "cuisine", "cycles", "dental", "flowers",
                   "hair", "kitchen", "loaf", "locanda", "osteria", "pizza", "pizzeria", "ramen", "roasters", "sushi",
                   "tasca", "tea", "trattoria"}
NOT_FOR_CUSTOMERS = {"abuse", "bewerbung", "career", "careers", "datenschutz", "dpo", "gdpr", "hr", "iod", "jobs",
                     "kadry", "karriere", "noreply", "postmaster", "press", "presse", "privacidad", "privacidade",
                     "privacy", "reply", "rgpd", "rodo", "webmaster"}
FREE_MAIL = re.compile(r"(aol|arcor|btinternet|email|freenet|gmail|gmx|googlemail|hotmail|icloud|interia|libero"
                       r"|live|mail|me|msn|o2|(poczta\.)?onet|op|outlook|posteo|sapo|t-online|tiscali|web|wp|yahoo|ziggo)"
                       r"\.(at|ch|co\.uk|com|de|es|fr|it|net|nl|org|pl|pt)")
# Social networks and directories: not the business's own website, and most of them ban programs
NOT_OWN = re.compile(r"(^|\.)(booking\.com|booksy\.com|deliveroo\.\w+|doctolib\.\w+|facebook\.com|fb\.com|fb\.me"
                     r"|fresha\.com|g\.page|goo\.gl|google\.[\w.]+|instagram\.com|jameda\.de|just-eat\.[\w.]+|lieferando\.de"
                     r"|hotelplanner\.com|linkedin\.com|linktr\.ee|myspace\.com|petitfute\.com|opentable\.[\w.]+|thefork\.[\w.]+|tiktok\.com|treatwell\.[\w.]+"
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


def is_named_after(email, place):
    """beacon@ belongs to a cafe called Beacon, and highstreet12@ to the one in High Street 12.

    An address that could be a person's does not count. So a name of one word is not enough for a
    dentist or a lawyer, because schmidt@ is Dr. Schmidt.
    """
    name = re.sub(r"\W|_", "", simple(email.split("@")[0]))
    full = simple(re.sub("['’]", "", place["name"])).split()
    words = full[1:] if len(full) > 1 and full[0] in ("the", "cafe") else full
    street = simple(place["address"]).split()
    if name in ("".join(street), "".join(street[:1] + street[-1:])) and any(map(str.isdigit, street)):
        return True
    if len(name) < 4 or re.sub(r"\d+$", "", name) not in ("".join(full), "".join(words)) or TITLES & set(words):
        return False
    if GENERIC & set(words):
        return True
    # Two words can be a first name and a surname. With an article they can't: La Mozzarella
    return place["kind"] not in NAMED_AFTER_PEOPLE and (len(full) != 2 or full[0] in ARTICLES)


def choose_email(emails, domains=(), place=None):
    """Return the best business address, or "".

    With domains, the address must be on one of them or at a free service like Gmail. Another
    domain is often the company that made the website.
    """
    good = []
    for email in dict.fromkeys(email.lower() for email in emails):
        domain = email.split("@")[1]
        own = same_owner(domain, domains)
        # leeds@ is the Leeds branch of a chain
        branch = bool(place) and own and simple(email.split("@")[0]) == simple(place["city"])
        named = bool(place) and (branch or is_named_after(email, place))
        if (named or is_business_email(email)) and (own or not domains or FREE_MAIL.fullmatch(domain)):
            good.append((not own, not named, not email.startswith("info@"), len(good), email))
    return min(good)[-1] if good else ""


def map_email(text):
    """Return the email that is already on the map, if it belongs to the business."""
    return choose_email(EMAIL.findall(text))


def read_page(page, address):
    """Return what a page shows: the text, emails, phones, addresses and the links to contact pages.

    Only addresses that the page shows openly. If a site hides them from programs, that is its
    choice, so tricks like "info [at] example.com" are not decoded.
    """
    soup = BeautifulSoup(page, "html.parser")
    found, phones, addresses = structured(soup)
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    links = []
    for link in soup.find_all("a", href=True):
        href = str(link["href"]).strip()
        if href.lower().startswith("mailto:"):
            found.append(unquote(href[7:].split("?")[0]))
            continue
        if href.lower().startswith("tel:"):
            phones += [number for number in [unquote(href[4:]).strip()] if phone_key(number)]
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
    text = soup.get_text(" ")
    ranked = [url for _, url in sorted(links, key=lambda link: link[0])]
    return {"text": text, "emails": [email.lower() for part in [*found, text] for email in EMAIL.findall(part)],
            "phones": phones, "addresses": addresses, "links": list(dict.fromkeys(ranked))}


def compare(place, site, domains, chain):
    """Return the details of a business after reading its website, with a status for each."""
    known = map_email(place["map_email"])
    phone, phone_status = check_phone(place["phone"], site, chain)
    address, postcode, address_status = check_address(place, site, chain)
    # Old domains get new owners. If something is different and nothing is the same, take nothing from there
    statuses = {phone_status, address_status, CONFIRMED if known in site["emails"] else ""}
    stranger = DIFFERENT in statuses and CONFIRMED not in statuses
    if stranger and phone_status == TAKEN:
        phone, phone_status = "", ""
    email = known if known in site["emails"] else "" if stranger else choose_email(site["emails"], domains, place)
    remarks = []
    if stranger:
        remarks.append("the website may belong to another business")
    if email and known and email != known:
        remarks.append(f"the map has the email {known}")
    if phone_status == DIFFERENT:
        remarks.append(f"the website shows the phone {site['phones'][0]}")
    if address_status == DIFFERENT:
        remarks.append(f"the website shows the address {site['addresses'][0]['street']}")
    if email and chain and not is_named_after(email, place):
        remarks.append("the email is for the head office or for several places")
    return {
        "email": email or known, "phone": phone, "address": address, "postcode": postcode,
        "email_status": (CONFIRMED if email == known else TAKEN) if email else MAP_ONLY if known else "",
        "phone_status": phone_status, "address_status": address_status, "remarks": remarks, "read": True,
        "note": "" if email or known else "the website may belong to another business" if stranger
                else "only addresses of people or other companies" if site["emails"]
                else "no email on the website"}


def is_finished(result):
    """There is no reason to open more pages: nothing is missing or in doubt."""
    return all(result[status] in (CONFIRMED, TAKEN) for status in ("email_status", "phone_status", "address_status"))


def visit(website, places, chain=False):
    """Read a website and compare it with its places. Return one result for each, or why it did not work."""
    def failed(note, *remarks):
        return [{"note": note, "remarks": list(remarks), "read": False}] * len(places)
    if NOT_OWN.search(urlsplit(website).hostname or ""):
        return failed("the link is a social network or a directory")
    try:
        first = get_page(website)
        domains = {main_domain(urlsplit(url).hostname) for url in (website, first.url)}
        site = read_page(first.content, first.url)
    except PermissionError as problem:
        return failed(str(problem))
    except socket.gaierror:
        return failed("the website no longer exists", "possibly closed: the website no longer exists")
    except requests.HTTPError as problem:
        return failed(f"the website answered with error {problem.response.status_code}")
    except (OSError, requests.RequestException):
        return failed("the website did not answer")
    except Exception as problem:  # strange websites must not stop the others
        return failed(f"the page cannot be read: {problem}"[:120])

    results = [compare(place, site, domains, chain) for place in places]
    for link in site["links"][:CONTACT_PAGES]:
        if all(map(is_finished, results)):
            break
        try:
            page = get_page(link)
            more = read_page(page.content, page.url)
        except Exception:  # the other contact pages can still have it
            continue
        site["text"] += " " + more["text"]
        site["emails"] += more["emails"]
        site["phones"] += more["phones"]
        site["addresses"] += [item for item in more["addresses"] if item not in site["addresses"]]
        results = [compare(place, site, domains, chain) for place in places]
    if len(site["text"].split()) < 20 and not site["emails"]:
        return failed("the website is empty without a browser")
    return results


def visit_all(websites):
    """Read many websites at once. websites is {address: its places}.

    Yield (address, results) as soon as one is done.
    """
    groups: dict[str, list[str]] = {}
    for website in websites:  # one worker reads all pages of a chain, so it never gets two visitors
        groups.setdefault(main_domain(urlsplit(website).hostname), []).append(website)
    done: queue.Queue[tuple[str, list[dict]]] = queue.Queue()

    def work(group):
        for website in group:
            done.put((website, visit(website, websites[website], is_chain(website, websites))))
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


def is_chain(website, websites):
    """One website for businesses in different streets: its details can be those of another branch."""
    host = urlsplit(website).hostname
    places = [place for other, group in websites.items() if urlsplit(other).hostname == host for place in group]
    return any(meters(places[0], place) > 100 for place in places)
