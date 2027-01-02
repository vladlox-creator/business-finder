"""The words that show what an email address or a link is about. Add your language here."""
import re

# The first part of a business address has one of these words: info@, praxis@, biuro@
BUSINESS_WORDS = {
    # English and general
    "bar", "bistro", "book", "booking", "bookings", "cafe", "clinic", "contact", "customerservice", "email",
    "enquiries", "enquiry", "events", "frontdesk", "general", "hello", "help", "hi", "hotel", "info", "information",
    "inquiries", "inquiry", "mail", "office", "order", "orders", "post", "reception", "reservation", "reservations",
    "restaurant", "sales", "salon", "service", "shop", "stay", "store", "studio", "support", "team", "webshop",
    "welcome",
    # German
    "anfrage", "anmeldung", "buchung", "empfang", "gasthof", "hallo", "kanzlei", "klinik", "kontakt",
    "kundenservice", "laden", "ordination", "reservierung", "rezeption", "termin", "termine", "urlaub", "verkauf",
    "verwaltung", "weingut", "willkommen", "zentrale",
    # French
    "accueil", "bistrot", "bonjour", "bureau", "commande", "commandes", "infos", "secretariat",
    # Spanish and Portuguese
    "atencion", "cita", "citas", "clinica", "consultas", "consultorio", "contacto", "contato", "correo",
    "farmacia", "geral", "hola", "informacion", "loja", "reservas", "restaurante", "secretaria", "tienda", "vendas",
    "ventas",
    # Italian
    "accoglienza", "ambulatorio", "amministrazione", "informazioni", "negozio", "prenotazioni", "ristorante",
    "segreteria",
    # Dutch
    "afspraak", "afspraken", "balie", "praktijk", "receptie", "reserveren", "tandarts", "welkom", "winkel",
    # Polish
    "biuro", "gabinet", "kancelaria", "lecznica", "przychodnia", "recepcja", "rejestracja", "restauracja", "rezerwacje",
    "sekretariat", "sklep",
    # Czech
    "penzion", "rezervace",
    # Romanian, Estonian and others
    "bakkerij", "cazare", "customercare", "kohvik", "pizzeria", "pub", "restoran", "rezervari", "ufficio",
}
# People also write such words together with others: zahnarztpraxis-mitte@
BUSINESS_PARTS = (
    "ambulator", "atendimento", "bakery", "booking", "buero", "cafe", "catering", "clinic", "coffee", "comercial",
    "contact", "dental", "dentar", "dentist", "enquir", "gabinet", "hotel", "kaffee", "klinik", "kontakt", "lecznic",
    "odonto", "ordinacij", "praxis", "przychodni", "recep", "rejestracj", "reserv", "restaurant", "ristorant", "salon",
    "stomat", "tandarts", "traiteur", "veterinar", "weteryn", "zahn",
)
NOT_FOR_CUSTOMERS = {
    "abuse", "bewerbung", "career", "careers", "datenschutz", "dpo", "gdpr", "hr", "iod", "jobs", "kadry", "karriere",
    "noreply", "postmaster", "press", "presse", "privacidad", "privacidade", "privacy", "reply", "rgpd", "rodo",
    "webmaster",
}

# Words that one source writes in the name and another one does not: Stein is Hotel Stein
GENERAL_WORDS = BUSINESS_WORDS | {
    "altstadthotel", "and", "apartment", "apartments", "barber", "barbershop", "boutique", "boutiquehotel", "center",
    "centre", "centro", "city", "coffee", "coiffeur", "coiffure", "das", "der", "die", "el", "els", "friseur",
    "friseursalon", "gasthaus", "guesthouse", "hair", "hairdresser", "hairdressers", "hostal", "hostel", "kapsalon",
    "la", "las", "le", "les", "los", "pension", "peluqueria", "ristorante", "the", "und", "y", "zentrum",
}

# No person has one of these words in the name
NOT_A_NAME = BUSINESS_WORDS | {
    "bakery", "bikes", "books", "coffee", "crepes", "cuisine", "cycles", "dental", "flowers", "hair", "kitchen", "loaf",
    "locanda", "osteria", "pizza", "pizzeria", "ramen", "roasters", "sushi", "tasca", "tea", "trattoria",
}
# Many restaurants have one of these in the name. Burger Shack is not The Burger Concept
FOOD_WORDS = {
    "american", "asian", "away", "barbecue", "bbq", "boucherie", "boulangerie", "brasserie", "burger", "burgers",
    "cantine", "caribbean", "chicken", "chinese", "chips", "cream", "creperie", "curry", "delice", "delices", "dessert",
    "desserts", "drikke", "express", "fish", "fishbar", "food", "foods", "fried", "good", "gourmand", "greek", "grill",
    "grillen", "house", "ice", "india", "indian", "italian", "italiano", "japanese", "kebab", "kebabs", "korean", "mad",
    "mexican", "new", "noodle", "noodles", "oriental", "patisserie", "pie", "pies", "poke", "quartier", "sandwich",
    "sandwiches", "spice", "spices", "steak", "steakhouse", "street", "streetfood", "tacos", "take", "takeaway",
    "tapas", "thai", "traiteur", "turkish", "vietnamese", "wok",
}
ARTICLES = {"cafe", "das", "der", "die", "el", "het", "il", "la", "las", "le", "les", "lo", "los", "os", "the"}
TITLES = {"dr", "dres", "dra", "prof"}  # Dr. Schmidt is a person, also when it is the name of a business
NAMED_AFTER_PEOPLE = {"beauty salon", "dentist", "doctor", "hairdresser", "lawyer", "photographer", "physiotherapist",
                      "tattoo studio", "vet"}

FREE_MAIL = re.compile(
    r"(aol|arcor|btinternet|email|freenet|gmail|gmx|googlemail|hotmail|icloud|interia|libero|live|mail|me|msn|o2"
    r"|(poczta\.)?onet|op|outlook|posteo|sapo|t-online|tiscali|web|wp|yahoo|ziggo)"
    r"\.(at|ch|co\.uk|com|de|es|fr|it|net|nl|org|pl|pt)")

# Social networks and directories: not the business's own website, and most of them ban programs.
# A name that ends with a dot has many endings: tripadvisor.com, tripadvisor.co.uk
DIRECTORIES = (
    "abnb.me", "airbnb.", "alihuaren.com", "bedsandhotels.com", "bio.site", "book.app", "booking.com", "booksy.",
    "calendly.com", "deliveroo.", "doctolib.", "facebook.com", "fb.com", "fb.me", "forms.gle", "fresha.com", "g.co",
    "g.page", "gmaps.top", "goo.gl", "google.", "hotelplanner.com", "iabilet.ro", "instagram.com", "jameda.de",
    "jany.io", "just-eat.", "lieferando.de", "linkedin.com", "linktr.ee", "lnk.bio", "myspace.com", "nearcut.com",
    "nordqr.com", "opentable.", "pagesjaunes.fr", "petitfute.com", "phorest.com", "placestars.com", "placeweb.site",
    "planity.com", "privateaser.com", "quandoo.", "restaurantsnapshot.com", "salonized.com", "salonkee.",
    "setmore.com", "share.google", "simplybook.it", "sumupbookings.com", "t.me", "tableonline.fi", "thefork.",
    "tiktok.com", "treatwell.", "tripadvisor.", "twitter.com", "ubereats.com", "wa.me", "whatsapp.com",
    "wikipedia.org", "x.com", "yell.com", "yelp.", "ymaps.top", "youtu.be", "youtube.be", "youtube.com",
    "zenchef.com",
)

# Words in links to a contact page, the best ones first
CONTACT_LINKS = (
    "kontakt", "contact", "contat", "impressum", "imprint", "контакт", "связ", "問い合わせ", "联系", "聯絡", "문의",
    "iletisim", "iletişim", "kapcsolat", "yhteys", "επικοιν", "اتصل", "צור קשר", "ติดต่อ", "lien-he", "liên hệ",
    "hubungi", "legal", "会社概要", "about",
)

# Links where customers can write or book. The first group is part of an address: smile.example/book-now
BOOKING_LINKS = (
    "afspraak", "appointment", "bestell", "book", "buch", "cita", "commande", "order", "prenot",
    "reserv", "rezerv", "rezerw", "termin", "wizyt",
    "booksy.com", "calendly.com", "deliveroo.", "doctolib.", "forms.gle", "fresha.com", "jameda.de", "just-eat.",
    "lieferando.", "opentable.", "quandoo.", "setmore.com", "simplybook.", "thefork.", "treatwell.", "ubereats.com",
    "wa.me", "whatsapp.com",
)


# Pages of a host or a domain seller. These words can also be the title of a long page
HOST_PAGES = (
    "account suspended", "apache2 debian default page", "apache2 ubuntu default page", "buy this domain",
    "default web site page", "diese domain wurde", "domain default page", "domain is for sale",
    "domain name is for sale", "hier entsteht eine neue", "holding page", "iis windows", "index of /", "parked domain",
    "web server is ready", "webserver is ready", "website inactive", "welcome to nginx",
)
# Titles of a page that wants to know if you are a person. The real website is behind it
ROBOT_CHECKS = ("attention required! | cloudflare", "client challenge", "just a moment...")
# These count only on a short page, because a normal website can say "new menu coming soon"
UNFINISHED_PAGES = (
    *HOST_PAGES, "coming soon", "domain is parked", "en construcción", "en construction", "im aufbau", "in aanbouw",
    "in costruzione", "links on all topics related to", "próximamente", "strona w budowie", "under construction",
    "website is parked",
)


def is_directory(host):
    """www.facebook.com is a directory, and so is maps.google.de. notfacebook.com is not."""
    host = f".{(host or '').lower()}"
    return any(f".{name}" in host if name.endswith(".") else host.endswith(f".{name}") for name in DIRECTORIES)
