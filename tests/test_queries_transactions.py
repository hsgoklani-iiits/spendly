import database.db as db_module
from database.queries import get_recent_transactions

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


def _add_expense(user_id, amount, category, date, description):
    conn = db_module.get_db()
    try:
        conn.execute(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, amount, category, date, description),
        )
        conn.commit()
    finally:
        conn.close()


def test_seed_user_gets_all_rows_newest_first(app):
    rows = get_recent_transactions(SEED_USER_ID)
    assert len(rows) == 8
    assert rows[0]["description"] == "Groceries"
    assert rows[-1]["description"] == "Lunch at cafe"
    dates = [r["date"] for r in rows]
    assert dates == sorted(dates, reverse=True)


def test_rows_have_expected_keys_and_types(app):
    row = get_recent_transactions(SEED_USER_ID)[0]
    assert set(row) == {"id", "date", "description", "category", "slug", "amount"}
    assert isinstance(row["amount"], float)
    assert row["slug"] == "food"


def test_limit_is_respected(app):
    assert len(get_recent_transactions(SEED_USER_ID, limit=3)) == 3


def test_null_description_becomes_empty_string(app):
    rows = get_recent_transactions(SEED_USER_ID)
    other = [r for r in rows if r["category"] == "Other"]
    assert other[0]["description"] == ""


def test_user_without_expenses_gets_empty_list(app):
    assert get_recent_transactions(_add_user()) == []


def test_other_users_expenses_do_not_leak(app):
    uid = _add_user()
    _add_expense(uid, 99.0, "Food", "2030-01-01", "Secret")
    assert all(r["description"] != "Secret" for r in get_recent_transactions(SEED_USER_ID))
    assert [r["description"] for r in get_recent_transactions(uid)] == ["Secret"]
