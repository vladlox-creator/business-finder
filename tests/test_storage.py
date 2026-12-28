from storage import days_ago, known_websites, open_db, remember, save_website


def test_a_question_is_asked_once_a_week():
    db, asked = open_db(":memory:"), []

    def ask():
        asked.append(1)
        return ["café"]
    assert remember(db, "Berlin", ask, days=7) == ["café"]
    assert remember(db, "Berlin", ask, days=7) == ["café"]
    assert len(asked) == 1
    db.execute("UPDATE answers SET saved_at = ?", (days_ago(8),))
    remember(db, "Berlin", ask, days=7)
    assert len(asked) == 2


def test_an_empty_answer_is_not_remembered():
    db = open_db(":memory:")
    assert remember(db, "Berlni", lambda: None, days=7) is None
    assert remember(db, "Berlni", lambda: ["now it works"], days=7) == ["now it works"]


def test_websites_are_visited_again_later():
    db = open_db(":memory:")
    save_website(db, "https://a.example", "info@a.example", "")
    save_website(db, "https://down.example", "", "the website did not answer")
    assert known_websites(db) == {"https://a.example": ("info@a.example", ""),
                                  "https://down.example": ("", "the website did not answer")}
    db.execute("UPDATE websites SET checked_at = ?", (days_ago(2),))
    assert list(known_websites(db)) == ["https://a.example"]
    db.execute("UPDATE websites SET checked_at = ?", (days_ago(31),))
    assert known_websites(db) == {}


def test_a_new_visit_replaces_the_old_result():
    db = open_db(":memory:")
    save_website(db, "https://a.example", "", "the website did not answer")
    save_website(db, "https://a.example", "info@a.example", "")
    assert known_websites(db) == {"https://a.example": ("info@a.example", "")}
