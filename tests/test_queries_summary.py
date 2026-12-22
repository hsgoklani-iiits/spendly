from datetime import date

import database.db as db_module
from database.queries import get_summary_stats, get_user_by_id

SEED_USER_ID = 1


def _add_user(name="Other User", email="other@example.com"):
    conn = db_module.get_db()
    try:
        cur = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, "x"),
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


def test_get_user_by_id_valid(app):
    user = get_user_by_id(SEED_USER_ID)
    assert user["name"] == "Demo User"
    assert user["email"] == "demo@spendly.com"
    assert user["initials"] == "DU"
    assert user["member_since"] == date.today().strftime("%B %Y")


def test_get_user_by_id_missing_returns_none(app):
    assert get_user_by_id(9999) is None


def test_single_word_name_initials(app):
    uid = _add_user(name="Madonna")
    assert get_user_by_id(uid)["initials"] == "MA"


def test_seed_user_stats(app):
    stats = get_summary_stats(SEED_USER_ID)
    assert stats["total_spent"] == 350.25
    assert stats["transaction_count"] == 8
    assert stats["top_category"] == "Bills"


def test_user_without_expenses(app):
    stats = get_summary_stats(_add_user())
    assert stats == {"total_spent": 0.0, "transaction_count": 0, "top_category": "—"}


def test_top_category_tie_breaks_alphabetically(app):
    uid = _add_user()
    _add_expense(uid, 10, "Zoo")
    _add_expense(uid, 10, "Apples")
    assert get_summary_stats(uid)["top_category"] == "Apples"


def test_other_users_data_does_not_leak(app):
    uid = _add_user()
    _add_expense(uid, 1000, "Gold")
    assert get_summary_stats(SEED_USER_ID)["total_spent"] == 350.25
    assert get_summary_stats(uid)["total_spent"] == 1000.0
