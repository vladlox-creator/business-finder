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
           "c": "calle"}


def simple(text):
    """Make texts comparable: "Café Müller" and "cafe muller" become the same."""
    text = unicodedata.normalize("NFKD", text.casefold())
    return " ".join(re.findall(r"\w+", "".join(letter for letter in text if not unicodedata.combining(letter))))


def simple_street(text):
    """Berliner Str. 12 and Berliner-Straße 12 become the same."""
    words = [re.sub(r"str$", "strasse", STREETS.get(word, word)) for word in simple(text).split()]
    return " ".join(words).replace(" strasse", "strasse")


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
        street = simple_street(next((part for part in address.split(",") if re.search(r"\d", part)), ""))
        # 12 High Street or High Street 12
        turned = re.sub(r"^(\d+\w?) (.+)$|^(\D+) (\d+\w?)$",
                        lambda found: f"{found[2] or found[4]} {found[1] or found[3]}", street)
        text = f" {simple_street(' '.join([site['text'], *(item['street'] for item in shown)]))} "
        if street and (f" {street} " in text or f" {turned} " in text):
            return address, postcode, CONFIRMED
        # Without a house number there is too little to compare
        return address, postcode, DIFFERENT if street and len(shown) == 1 and not chain else MAP_ONLY
    if not chain and len(shown) == 1:
        [only] = shown
        same_postcode = postcode and simple(postcode) == simple(only["postcode"])
        if same_postcode or simple(only["city"]) == simple(place["city"]):
            return only["street"], postcode or only["postcode"], TAKEN
    return "", postcode, ""
