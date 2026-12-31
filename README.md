# Business Finder

[![Tests](https://github.com/vladlox-creator/business-finder/actions/workflows/tests.yml/badge.svg)](https://github.com/vladlox-creator/business-finder/actions/workflows/tests.yml)

**In one sentence:** you type a city and a kind of business, for example "Graz, restaurant", and get an Excel list with phones, public emails, and which of them have no website or a broken one.

**[Try the demo](https://vladlox-creator.github.io/business-finder/demo/)** (all businesses in both are invented) · [See an example report](https://vladlox-creator.github.io/business-finder/)

[![The app: a list of cafes with why to contact them, their phone numbers and a status](docs/app.jpg)](https://vladlox-creator.github.io/business-finder/demo/)

Built by Vladislav with AI assistance.

## Two ways to use it

It is one program, and both ways do the same search:

| | Good for | Start |
|---|---|---|
| **App in the browser** | Looking at the businesses on a list and a map, and keeping notes about them | `python app.py` |
| **Commands** | Getting an Excel file, a CSV and a report page. [All options and examples](docs/command-line.md) | `python finder.py Berlin dentist` |

## What it does

- **It works for any city.** There are 29 kinds of business, from bakery to vet, and you can add others. The data comes from OpenStreetMap, the free map that anyone can edit. A second open source fills the gaps, and can add many more businesses: 181 dentists in Nairobi instead of 25
- **It checks each row.** It opens the website of the business and compares the phone, address and email. Next to each one you see "confirmed on the website", "different on the website" or "not checked"
- **It finds missing emails and phones.** For dentists in Berlin, the list went from 141 emails to 356, and got 62 more phone numbers
- **It saves businesses, not people.** `info@` is saved, `anna.schmidt@` never is
- **It checks the websites too.** Does the website still exist, does it open without a warning, and is it more than a page like "This domain is for sale"? Is there a version for phones, a secure connection, a way to write or call? You see every problem with an explanation. It says "no problem found" and not "good", because it doesn't look at speed or design
- **It shows who to contact first.** "Ready to contact" has the businesses with a reason and a phone or email. The most common reason is that the map has no website, so there is a button to search the web first. If you find one, paste it and the app checks it at once. Chains are skipped, because a branch doesn't buy a website
- **It warns about old entries.** You see "possibly closed" if the website is gone, and "Closed now" if the map says so. If there is no email, the list says why

## Run it

You need Python 3.11 or newer.

```
git clone https://github.com/vladlox-creator/business-finder.git
cd business-finder
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS and Linux
pip install -r requirements.txt

python app.py                   # then open http://127.0.0.1:5000
```

- **Find:** follow the progress, start with the businesses that are ready to contact, change their status in the list, see them on a map and download it as Excel
- **My list:** each business has a page for your status, notes and the date of the next contact
- **Work:** links to your freelance projects. If [Job Scraper](https://github.com/vladlox-creator/job-scraper) is in the folder next to this one, you see its open jobs there too

The app runs only on your computer. Your lists are in `app.db`: copy that file to keep a backup. To use it on a web server, read the first lines of `app.py`: it needs a password in front of it.

Tests need no internet: `pip install -r requirements-dev.txt`, then `python -m pytest`.

## How accurate is it?

200 random rows from two places that were not used while building it: restaurants in Lyon and hairdressers in Melbourne, each opened in a real browser. [Here is how](docs/accuracy.md):

| | Result |
|---|---|
| Phones and addresses marked "confirmed" that are really on the website | 143 of 143 |
| Emails that look like a person's or a web agency's | 0 of 46 |
| Emails that the website shows too | 26 of 46, the others come from the map |
| Business emails on the websites that it finds | 26 of 54 |
| Websites that no longer exist | 10% from OpenStreetMap, 23% from Overture |

It prefers a missing email to a wrong one. After this test I added more business words and better rules for addresses, so it now finds more. The marks were not checked in a browser again.

## How it works

```
city name -> its border (Nominatim) -> businesses inside it (Overpass, Overture) -> no repeats
          -> compare with their websites -> Excel, CSV, web page
```

| File | What it does |
|---|---|
| `finder.py` | Starts everything, removes repeats, prints the report |
| `places.py` | Asks OpenStreetMap. A new kind of business needs one line |
| `overture.py` | Asks Overture Maps and joins both lists |
| `websites.py` | Reads the websites and compares them with the map |
| `emails.py` | Decides which email belongs to the business |
| `words.py` | Lists of words, for example what a business email starts with. Add your language here |
| `check.py` | Compares phones and addresses with the website |
| `score.py` | Finds problems of a website, gives them points and explains them |
| `links.py` | Makes safe links to call and to write |
| `web.py` | Downloads pages politely and safely |
| `app.py`, `templates`, `static` | The app in the browser |
| `jobs.py` | Reads the open jobs of Job Scraper |
| `demo.py` | Builds the public demo in `docs/demo`. Run it again after changing a page |
| `background.py` | Runs a search for the app, one at a time |
| `appdata.py` | Remembers the searches of the app in `app.db` |
| `storage.py` | Remembers answers in `finder.db` |
| `export.py`, `report_template.html` | Write the files |

## Limits

- A website that is slow, or that doesn't let programs in, is not called broken. The list says "could not check"
- It knows only what is in the open data. In some cities and kinds of business, many are missing
- Very big searches can be too much for the free map service. Then it says so, and you can search one district
- If a practice is named after its owner, its public address can contain that name
- It knows the usual words for a business email in English, German, French, Spanish, Portuguese, Italian, Dutch and Polish. In other languages it finds fewer emails
- Websites that build their text in the browser look empty to it, so the list says "could not check"
- "Different on the website" can also mean that a street is written in another way. Look at those rows yourself
- It doesn't use Google Maps, LinkedIn or directories, because their rules don't allow it. It also doesn't decode addresses that a website hides from programs
- A public address is not a permission to send advertising. Check the rules of your country first, for example GDPR and the German UWG

## Data

© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under the [Open Database License](https://opendatacommons.org/licenses/odbl/). If you publish a list made with this program, keep this credit and share the list under the same license. The list also has data from [Overture Maps](https://docs.overturemaps.org/attribution/) (Meta, Microsoft, Foursquare and others, under CDLA-Permissive-2.0, Apache-2.0 or CC0). Each row names its source and license.

The searches use the public [Nominatim](https://operations.osmfoundation.org/policies/nominatim/) and [Overpass](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) services, which are for moderate use. You can also [use other servers](docs/command-line.md#other-servers).

[MIT license](LICENSE) for the code. The map in the app is made with [Leaflet](https://leafletjs.com) (BSD-2-Clause, in `static/leaflet`), the font is [Overpass](https://github.com/RedHatOfficial/Overpass) (SIL Open Font License, in `static/fonts`) and the icons are from [Lucide](https://lucide.dev) (ISC, in `static/icons.svg`).
