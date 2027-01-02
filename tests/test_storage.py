from business_finder.storage import (
    check_name,
    days_ago,
    forget_old,
    known_check,
    open_db,
    remember,
    save,
)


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


def test_websites_are_checked_again_later(place):
    db, down = open_db(":memory:"), place(website="https://down.example")
    save(db, check_name(place()), {"read": True, "problems": []})
    save(db, check_name(down), {"read": False})
    assert known_check(db, place()) and known_check(db, down)
    assert not known_check(
        db, place(phone="+49 30 9")
    )  # the map has changed, so the answer is too old
    db.execute("UPDATE answers SET saved_at = ?", (days_ago(2),))
    assert known_check(db, place()) and not known_check(db, down)
    db.execute("UPDATE answers SET saved_at = ?", (days_ago(31),))
    assert not known_check(db, place())


def test_a_new_check_replaces_the_old_one(place):
    db = open_db(":memory:")
    save(db, check_name(place()), {"read": False})
    save(db, check_name(place()), {"read": True, "problems": []})
    assert known_check(db, place())[0] == {"read": True, "problems": []}


def test_answers_of_an_older_version_are_asked_again(place):
    db = open_db(":memory:")
    save(db, check_name(place()), {"read": True})
    assert not known_check(db, place())


def test_old_answers_are_deleted():
    db = open_db(":memory:")
    for question, days in ("old", 32), ("new", 30):
        save(db, question, "yes")
        db.execute("UPDATE answers SET saved_at = ? WHERE question = ?", (days_ago(days), question))
    forget_old(db)
    assert db.execute("SELECT question FROM answers").fetchall() == [("new",)]
