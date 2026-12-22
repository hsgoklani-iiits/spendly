import database.db as db_module
from database.queries import get_category_breakdown

SEED_USER_ID = 1


def _add_user(email="other@example.com"):
    conn = db_module.get_db()
    try:
        cur = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            ("Other User", email, "x"),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def _add_expense(user_id, amount, category):
    conn = db_module.get_db()
    try:
        conn.execute(
            "INSERT INTO expenses (user_id, amount, category, date) VALUES (?, ?, ?, ?)",
            (user_id, amount, category, "2030-01-01"),
        )
        conn.commit()
    finally:
        conn.close()


def test_seed_user_breakdown(app):
    rows = get_category_breakdown(SEED_USER_ID)
    assert len(rows) == 7
    assert rows[0]["name"] == "Bills"
    assert rows[0]["amount"] == 120.0
    amounts = [r["amount"] for r in rows]
    assert amounts == sorted(amounts, reverse=True)


def test_percentages_are_ints_summing_to_100(app):
    percents = [r["percent"] for r in get_category_breakdown(SEED_USER_ID)]
    assert all(isinstance(p, int) for p in percents)
    assert sum(percents) == 100


def test_equal_thirds_sum_to_100_remainder_on_first(app):
    uid = _add_user()
    for cat in ("A", "B", "C"):
        _add_expense(uid, 10, cat)
    rows = get_category_breakdown(uid)
    assert [r["percent"] for r in rows] == [34, 33, 33]
    assert sum(r["percent"] for r in rows) == 100


def test_user_without_expenses(app):
    assert get_category_breakdown(_add_user()) == []


def test_other_users_data_does_not_leak(app):
    uid = _add_user()
    _add_expense(uid, 500, "Gold")
    assert "Gold" not in [r["name"] for r in get_category_breakdown(SEED_USER_ID)]
    assert [r["name"] for r in get_category_breakdown(uid)] == ["Gold"]


def test_slugs_are_lowercase_and_class_safe(app):
    uid = _add_user()
    _add_expense(uid, 5, "Eating Out!")
    assert get_category_breakdown(uid)[0]["slug"] == "eating-out"
