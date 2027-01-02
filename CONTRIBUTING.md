# Contributing

Thank you for helping! Small changes are very welcome, and you don't need to ask first.

## The easiest ways to help

- **Tell me about a wrong result.** Use the [form](https://github.com/vladlox-creator/business-finder/issues/new/choose) and add the city and the kind of business
- **Add words of your language.** `business_finder/words.py` has the lists, for example what a business email starts with
- **Add a kind of business.** It needs one line in `business_finder/places.py`, and one in each list of `overture.py` if Overture Maps knows it too
- **Something is missing on the map?** Add it to [OpenStreetMap](https://www.openstreetmap.org) itself, then everybody has it

## Change the code

1. Install what the tests need: `python -m pip install -r requirements-dev.txt`
2. Make your change, and add a test for it. Tests need no internet
3. Run `ruff format .`, `ruff check .`, `mypy finder.py app.py` and `python -m pytest`
4. If you changed a page of the app, run `python demo.py`
5. Open a pull request and say in a few words what is better now

## Where is what

```
city name -> its border (Nominatim) -> businesses inside it (Overpass, Overture) -> no repeats
          -> compare with their websites -> Excel, CSV, web page
```

The code is in the folder `business_finder`. `app.py` and `finder.py` next to it only start it.

| File | What it does |
|---|---|
| `finder.py` | Starts everything, removes repeats, prints the report |
| `rows.py` | What a business, a city and an entry in an official list consist of. A good place to start |
| `places.py` | Asks OpenStreetMap. A new kind of business needs one line |
| `overture.py` | Asks Overture Maps and joins both lists |
| `registers.py` | Reads the official lists of the UK, France, Denmark, Norway and New York City. Another country needs one function there |
| `trust.py` | Says how sure it is that a business is open |
| `guess.py` | Looks for websites that are not on the map |
| `websites.py` | Reads the websites and compares them with the map |
| `emails.py` | Decides which email belongs to the business |
| `timing.py` | Guesses how long a search still takes |
| `changes.py` | Compares a search with the one before |
| `ownlist.py` | Reads a CSV or Excel file that you already have |
| `social.py` | Recognizes the page of a business on Facebook and Instagram |
| `words.py` | Lists of words, for example what a business email starts with. Add your language here |
| `check.py` | Compares phones and addresses with the website |
| `score.py` | Finds problems of a website, gives them points and explains them |
| `grade.py` | Gives a website a grade from A to F, and says what to fix first |
| `tech.py` | Sees what a website is built with |
| `links.py` | Makes safe links to call and to write |
| `web.py` | Downloads pages politely and safely |
| `app.py` | Puts the app together, and protects it from other websites |
| `pages.py`, `templates`, `static` | The pages of the app, in four groups: search, business, my list and work |
| `desktop.py` | The window and the icon on the desktop |
| `jobs.py` | Reads the open jobs of Job Scraper |
| `demo.py` | Builds the public demo in `docs/demo`. Run it again after changing a page |
| `background.py` | Runs a search for the app, one at a time |
| `appdata.py` | Remembers the searches of the app in `app.db` |
| `storage.py` | Remembers answers in `finder.db` |
| `export.py`, `report_template.html` | Write the files |

## What I will not add

- Google Maps, LinkedIn or directories as a source: their rules don't allow it
- Email addresses of people, or ways around robots.txt and pages that ask if you are a person
