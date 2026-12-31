# Contributing

Thank you for helping! Small changes are very welcome, and you don't need to ask first.

## The easiest ways to help

- **Tell me about a wrong result.** Use the [form](https://github.com/vladlox-creator/business-finder/issues/new/choose) and add the city and the kind of business
- **Add words of your language.** `words.py` has the lists, for example what a business email starts with
- **Add a kind of business.** It needs one line in `places.py`, and one in `overture.py` if Overture Maps knows it too
- **Something is missing on the map?** Add it to [OpenStreetMap](https://www.openstreetmap.org) itself, then everybody has it

## Change the code

1. Install what the tests need: `pip install -r requirements-dev.txt`
2. Make your change, and add a test for it. Tests need no internet
3. Run `ruff check .`, `mypy finder.py app.py` and `python -m pytest`
4. If you changed a page of the app, run `python demo.py`
5. Open a pull request and say in a few words what is better now

## What I will not add

- Google Maps, LinkedIn or directories as a source: their rules don't allow it
- Email addresses of people, or ways around robots.txt and pages that ask if you are a person
