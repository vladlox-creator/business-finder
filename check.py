"""Compare what the map says about a business with what its own website says."""
import json
import re
import unicodedata

CONFIRMED = "confirmed on the website"  # the map and the website say the same
TAKEN = "from the website"  # the map had nothing, or an older email
MAP_ONLY = "from the map only"  # the website was read, but does not show it
DIFFERENT = "different on the website"
NOT_CHECKED = "not checked"  # there is no website, or it could not be read

NUMBER = re.compile(r"\+?\(?\d[\d\s()./\u2010-\u2013-]{5,24}\d")
# People write one street in several ways
STREETS = {"str": "strasse", "st": "street", "saint": "street", "rd": "road", "ave": "avenue", "av": "avenue",
           "sq": "square", "ln": "lane", "dr": "drive", "hwy": "highway", "blvd": "boulevard", "bd": "boulevard",
           "bvd": "boulevard", "pl": "place", "platz": "place", "chem": "chemin", "rte": "route", "ul": "ulica",
           "c": "calle", "carrer": "calle", "avenida": "avenue", "avinguda": "avenue", "al": "aleja", "aleje": "aleja",
           "plac": "place", "placa": "place", "plaza": "place", "piazza": "place", "praca": "place", "r": "rue",
           "rua": "rue", "os": "osiedle", "sw": "swietego", "prof": "professor"}
SMALL_WORDS = {"d", "da", "das", "de", "del", "della", "des", "di", "do", "dos", "du", "el", "la", "les"}


def simplify(text):
    """Make texts comparable: "Café Müller" and "cafe muller" become the same."""
    text = unicodedata.normalize("NFKD", text.casefold())
    return " ".join(re.findall(r"\w+", "".join(letter for letter in text if not unicodedata.combining(letter))))


def simple_street(text):
    """Berliner Str. 12 and Berliner-Straße 12 become the same, and so do Rua do Norte 5 and R. Norte, nº 5."""
    text = re.sub(r"\b(n ?o?|nr|numero) (?=\d)|\bno(?=\d)", "", simplify(text))
    words = [re.sub(r"str$", "strasse", STREETS.get(word, word)) for word in text.split() if word not in SMALL_WORDS]
    return " ".join(words).replace(" strasse", "strasse")


def is_shown(address, text):
    """Is this address in the text? Both come from simple_street."""
    turned = re.sub(r"^(\d+\w?) (.+)$|^(\D+) (\d+\w?)$",  # 12 High Street or High Street 12
                    lambda found: f"{found[2] or found[4]} {found[1] or found[3]}", address)
    if any(f" {way} " in f" {text} " for way in (address, turned)):
        return True
    # Teofila Lenartowicza 13 is often written ul. Lenartowicza 13 or T. Lenartowicza 13
    short = re.search(r"\w (\w{4,} \d+\w?)$", address)
    return bool(short and re.search(rf"\b(ulica|[^\W\d]) {short[1]}\b", text))


def phone_key(number):
    """The last 8 digits, because people write the start in different ways, like +49 30 and 030."""
    digits = re.sub(r"\D", "", number)
    return digits[-8:] if len(digits) >= 7 else ""


def structured(soup):
    """Return the emails, phones and addresses that a page gives to search engines (schema.org).

    Details of single people, for example the doctors of a practice, are left out.
    """
    emails, phones, addresses = [], [], []

    def walk(node):
        for child in node if isinstance(node, list) else []:
            walk(child)
        if not isinstance(node, dict) or "Person" in str(node.get("@type")):
            return
        texts = {key: " ".join(value.split()) for key, value in node.items() if isinstance(value, str)}
        emails.append(texts.get("email", ""))
        if phone_key(texts.get("telephone", "")):
            phones.append(texts["telephone"])
        if texts.get("streetAddress"):
            addresses.append({"street": texts["streetAddress"], "postcode": texts.get("postalCode", ""),
                              "city": texts.get("addressLocality", "")})
        for child in node.values():
            walk(child)
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            walk(json.loads(script.string or ""))
        except (ValueError, RecursionError):  # many websites write this with mistakes
            continue
    return emails, phones, addresses


def check_phone(phone, site, chain):
    """Return the phone and its status. If the map has none, take it from a website that shows only one."""
    numbers = "|".join(re.sub(r"\D", "", number) for number in NUMBER.findall(site["text"]) + site["phones"])
    if phone:
        if any(key and key in numbers for key in map(phone_key, phone.split(","))):
            return phone, CONFIRMED
        return phone, DIFFERENT if site["phones"] and not chain else MAP_ONLY
    if not chain and len(set(map(phone_key, site["phones"]))) == 1:
        return site["phones"][0], TAKEN
    return "", ""


def check_address(place, site, chain):
    """Return the address, the postcode and the status of the address."""
    address, postcode, shown = place["address"], place["postcode"], site["addresses"]
    if address:
        # Without a street name or a house number there is too little to compare
        street = simple_street(next((part for part in address.split(",")
                                     if re.search(r"\d", part) and re.search(r"[^\W\d]{3}", part)), ""))
        if street and is_shown(street, simple_street(" ".join([site["text"], *(item["street"] for item in shown)]))):
            return address, postcode, CONFIRMED
        # Main Street 12 and Main Street 12-14 can be the same building
        other = simple_street(shown[0]["street"]) if len(shown) == 1 and not chain else ""
        differs = street and other and not (street.startswith(other) or other.startswith(street))
        return address, postcode, DIFFERENT if differs else MAP_ONLY
    if not chain and len(shown) == 1:
        [only] = shown
        same_postcode = postcode and simplify(postcode) == simplify(only["postcode"])
        if same_postcode or simplify(only["city"]) == simplify(place["city"]):
            return only["street"], postcode or only["postcode"], TAKEN
    return "", postcode, ""
