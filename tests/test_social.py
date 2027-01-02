import pytest

from business_finder.social import only_page, social_page


@pytest.mark.parametrize(
    "text, page",
    [
        ("https://www.facebook.com/smilecafe/", "https://www.facebook.com/smilecafe"),
        ("http://de-de.facebook.com/smilecafe?ref=ts", "https://www.facebook.com/smilecafe"),
        ("facebook.com/pg/smilecafe/about", "https://www.facebook.com/smilecafe"),
        ("fb.com/smilecafe", "https://www.facebook.com/smilecafe"),
        ("//m.facebook.com/smilecafe", "https://www.facebook.com/smilecafe"),
        ("https://facebook.com/pages/Smile/123", "https://www.facebook.com/pages/Smile/123"),
        ("https://www.facebook.com/sharer/sharer.php?u=https://smile.example", ""),
        ("https://www.facebook.com/people/Anna-Schmidt/1000", ""),
        ("https://www.facebook.com/wix", ""),
        ("https://www.facebook.com/", ""),
        ("https://www.facebook.com/pages/Smile", ""),
        ("https://www.instagram.com/smilecafe", ""),
        ("https://facebook.com.evil.example/smilecafe", ""),
        ("https://www.facebook.com/<script>", ""),
        ("https://[broken", ""),
        ("Smile Cafe Leeds", ""),
        ("kontakt", ""),  # a link to another page of the website
        ("smile.example", ""),
        ("", ""),
    ],
)
def test_facebook(text, page):
    assert social_page("facebook", text) == page


@pytest.mark.parametrize("text", ["smilecafe", "@smilecafe", "https://facebook.com/smilecafe"])
def test_the_field_of_the_map(text):
    """There, the name of the page is enough."""
    page = social_page("facebook", text, name_is_enough=True)
    assert page == "https://www.facebook.com/smilecafe"


def test_instagram():
    assert social_page("instagram", "https://instagram.com/smile.cafe/?hl=en") == (
        "https://www.instagram.com/smile.cafe"
    )
    assert social_page("instagram", "https://www.instagram.com/p/Cxyz/") == ""


def test_several_pages_are_not_clear():
    smile = "https://www.facebook.com/smile"
    assert only_page("facebook", [smile, "https://facebook.com/Smile/", "https://a.example"])
    assert only_page("facebook", [smile, "https://facebook.com/other"]) == ""
    assert only_page("facebook", []) == ""
