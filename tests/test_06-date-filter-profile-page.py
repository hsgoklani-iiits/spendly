"""Tests for .claude/specs/06-date-filter-profile-page.md.

The `app` and `client` fixtures come from tests/conftest.py, which gives every
test a freshly seeded temporary database.
"""

import html
import os
import re
import sys

import pytest

import database.db as db_module
from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
)

DEMO = {"email": "demo@spendly.com", "password": "demo123"}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------------ #
# Fixtures and helpers                                                #
# ------------------------------------------------------------------ #

def run_sql(sql, params=()):
    conn = db_module.get_db()
    try:
        rows = conn.execute(sql, params).fetchall()
        conn.commit()
        return rows
    finally:
        conn.close()


def add_expense(user_id, amount, category, day, description):
    run_sql(
        "INSERT INTO expenses (user_id, amount, category, date, description) "
        "VALUES (?, ?, ?, ?, ?)",
        (user_id, amount, category, day, description),
    )


def expense_snapshot():
    return [tuple(r) for r in run_sql("SELECT * FROM expenses ORDER BY id")]


@pytest.fixture
def auth_client(client):
    resp = client.post("/login", data=DEMO)
    assert resp.status_code == 302, "Demo login should succeed"
    return client


@pytest.fixture
def demo_id(app):
    return run_sql("SELECT id FROM users WHERE email = ?", (DEMO["email"],))[0][0]


@pytest.fixture
def day(app):
    """day(n) is day n of the seed month, read from the DB itself."""
    month = run_sql("SELECT MIN(date) FROM expenses")[0][0][:7]
    return lambda n: f"{month}-{n:02d}"


def fetch(client, **params):
    """GET /profile with `from_` / `to` query parameters; expect 200."""
    if "from_" in params:
        params["from"] = params.pop("from_")
    resp = client.get("/profile", query_string=params)
    assert resp.status_code == 200, f"Expected 200 for {params}"
    return resp.get_data(as_text=True)


def text_of(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def stats(page):
    labels = re.findall(r'class="dash-stat-label">(.*?)</div>', page, re.S)
    values = re.findall(r'class="dash-stat-value">(.*?)</div>', page, re.S)
    return {text_of(k): text_of(v) for k, v in zip(labels, values)}


def assert_stats(page, total, count, top):
    assert stats(page) == {
        "Total spent": total,
        "Transactions": str(count),
        "Top category": top,
    }


def transaction_dates(page):
    return re.findall(r'<time datetime="([^"]+)"', page)


def category_names(page):
    return [
        text_of(n)
        for n in re.findall(r'class="profile-cat-name">(.*?)</span>', page, re.S)
    ]


def percentages(page):
    return [int(p) for p in re.findall(r"(\d+)%</span>", page)]


def input_tag(page, name):
    match = re.search(rf'<input\b[^>]*\bname="{name}"[^>]*>', page)
    assert match, f"Expected an input named {name!r}"
    return match.group(0)


def input_value(page, name):
    match = re.search(r'\bvalue="([^"]*)"', input_tag(page, name))
    return match.group(1) if match else ""


def clear_link(page):
    """Return the href of the "Clear" link, or None if there is no link."""
    for attrs, body in re.findall(r"<a\b([^>]*)>(.*?)</a>", page, re.S):
        if text_of(body) == "Clear":
            return re.search(r'href="([^"]*)"', attrs).group(1)
    return None


def error_text(page):
    match = re.search(r'<(\w+)\b[^>]*role="alert"[^>]*>(.*?)</\1>', page, re.S)
    return text_of(match.group(2)) if match else None


def history_heading_and_caption(page):
    heading = re.search(r'id="history-heading">(.*?)</h2>', page, re.S)
    caption = re.search(r"<caption[^>]*>(.*?)</caption>", page, re.S)
    assert heading and caption, "Expected a list heading and a table caption"
    return text_of(heading.group(1)), text_of(caption.group(1))


def assert_unfiltered_seed(page):
    assert_stats(page, "₹350.25", 8, "Bills")
    assert len(transaction_dates(page)) == 8
    assert len(category_names(page)) == 7
    assert history_heading_and_caption(page)[0] == "Recent transactions"


# ------------------------------------------------------------------ #
# Auth guard                                                          #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize(
    "query",
    [
        {"from": "2024-01-01"},
        {"to": "2024-01-31"},
        {"from": "2024-01-01", "to": "2024-01-31"},
        {"from": "abc"},
    ],
)
def test_filter_logged_out_redirects_to_login(client, query):
    resp = client.get("/profile", query_string=query)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


# ------------------------------------------------------------------ #
# Unfiltered page and form                                            #
# ------------------------------------------------------------------ #

def test_no_params_shows_all_seed_data(auth_client):
    page = fetch(auth_client)
    assert_unfiltered_seed(page)
    assert clear_link(page) is None, "No Clear link without parameters"
    assert error_text(page) is None


def test_filter_form_is_labelled_get_form_between_card_and_summary(auth_client):
    page = fetch(auth_client)
    match = re.search(r"<form\b([^>]*)>(.*?)</form>", page, re.S)
    assert match, "Expected a filter form"
    attrs, body = match.groups()
    assert 'method="get"' in attrs.lower()
    assert 'action="/profile"' in attrs
    for name in ("from", "to"):
        tag = input_tag(body, name)
        assert 'type="date"' in tag
        input_id = re.search(r'\bid="([^"]+)"', tag)
        assert input_id, f"Input {name!r} needs an id for its label"
        assert f'for="{input_id.group(1)}"' in body
    assert re.search(r"<button\b[^>]*>\s*Apply\s*</button>", body)
    assert page.index("Member since") < match.start() < page.index("Total spent")


# ------------------------------------------------------------------ #
# Filtering                                                           #
# ------------------------------------------------------------------ #

def test_range_day_1_to_3_filters_stats_list_and_categories(auth_client, day):
    page = fetch(auth_client, from_=day(1), to=day(3))
    assert_stats(page, "₹162.50", 3, "Bills")
    assert transaction_dates(page) == [day(3), day(2), day(1)]
    assert category_names(page) == ["Bills", "Transport", "Food"]


def test_percentages_are_relative_to_filtered_range(auth_client, day):
    page = fetch(auth_client, from_=day(1), to=day(3))
    # 120, 30 and 12.50 out of 162.50
    assert percentages(page) == [74, 18, 8]


def test_percentages_sum_to_100_when_rounding_is_uneven(auth_client, demo_id):
    for category in ("Food", "Bills", "Health"):
        add_expense(demo_id, 10.0, category, "2001-03-05", "Equal share")
    page = fetch(auth_client, from_="2001-03-05", to="2001-03-05")
    assert len(percentages(page)) == 3
    assert sum(percentages(page)) == 100


def test_same_from_and_to_selects_single_day(auth_client, day):
    page = fetch(auth_client, from_=day(8), to=day(8))
    assert_stats(page, "₹22.75", 1, "Food")
    assert transaction_dates(page) == [day(8)]
    assert category_names(page) == ["Food"]
    assert error_text(page) is None


def test_from_only_is_open_ended(auth_client, day):
    page = fetch(auth_client, from_=day(7))
    assert_stats(page, "₹37.75", 2, "Food")
    assert transaction_dates(page) == [day(8), day(7)]
    assert category_names(page) == ["Food", "Other"]


def test_to_only_is_open_ended(auth_client, day):
    page = fetch(auth_client, to=day(2))
    assert_stats(page, "₹42.50", 2, "Transport")
    assert transaction_dates(page) == [day(2), day(1)]
    assert category_names(page) == ["Transport", "Food"]


def test_range_with_no_expenses_shows_empty_states(auth_client):
    page = fetch(auth_client, from_="1999-01-01", to="1999-01-31")
    assert_stats(page, "₹0.00", 0, "—")
    assert "No transactions in this date range." in page
    assert "No spending in this date range." in page
    assert transaction_dates(page) == []
    assert category_names(page) == []


def test_filtered_page_keeps_inputs_and_shows_clear_link(auth_client, day):
    page = fetch(auth_client, from_=day(1), to=day(3))
    assert input_value(page, "from") == day(1)
    assert input_value(page, "to") == day(3)
    assert clear_link(page) == "/profile"


@pytest.mark.parametrize("param", ["from_", "to"])
def test_single_date_keeps_value_and_shows_clear_link(auth_client, day, param):
    page = fetch(auth_client, **{param: day(4)})
    name = param.rstrip("_")
    other = "to" if name == "from" else "from"
    assert input_value(page, name) == day(4)
    assert input_value(page, other) == ""
    assert clear_link(page) == "/profile"


def test_following_clear_returns_unfiltered_page(auth_client, day):
    filtered = fetch(auth_client, from_=day(8), to=day(8))
    resp = auth_client.get(clear_link(filtered))
    assert resp.status_code == 200
    page = resp.get_data(as_text=True)
    assert_unfiltered_seed(page)
    assert input_value(page, "from") == ""
    assert input_value(page, "to") == ""


def test_filtered_list_is_titled_transactions(auth_client, day):
    heading, caption = history_heading_and_caption(
        fetch(auth_client, from_=day(1))
    )
    assert heading == "Transactions"
    assert "transactions" in caption.lower()
    assert "recent" not in caption.lower()


def test_unfiltered_list_is_titled_recent_transactions(auth_client):
    heading, caption = history_heading_and_caption(fetch(auth_client))
    assert heading == "Recent transactions"
    assert "recent transactions" in caption.lower()


def test_user_card_is_not_affected_by_filter(auth_client):
    def card(page):
        match = re.search(
            r'<section class="profile-card".*?</section>', page, re.S
        )
        assert match, "Expected the user card"
        return match.group(0)

    filtered = card(fetch(auth_client, from_="1999-01-01", to="1999-01-31"))
    assert filtered == card(fetch(auth_client))
    for expected in ("Demo User", DEMO["email"], "Member since"):
        assert expected in filtered


# ------------------------------------------------------------------ #
# List length                                                         #
# ------------------------------------------------------------------ #

def add_many(user_id, count):
    for n in range(1, count + 1):
        add_expense(user_id, 1.0, "Food", f"2001-05-{n:02d}", f"Bulk {n}")


def test_unfiltered_list_is_limited_to_latest_10(auth_client, demo_id):
    add_many(demo_id, 15)
    page = fetch(auth_client)
    dates = transaction_dates(page)
    assert len(dates) == 10
    assert dates == sorted(dates, reverse=True)
    assert stats(page)["Transactions"] == "23"


def test_filtered_list_shows_every_match(auth_client, demo_id):
    add_many(demo_id, 15)
    page = fetch(auth_client, from_="2001-05-01", to="2001-05-31")
    assert stats(page)["Transactions"] == "15"
    assert transaction_dates(page) == [
        f"2001-05-{n:02d}" for n in range(15, 0, -1)
    ]


# ------------------------------------------------------------------ #
# Validation                                                          #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize(
    "bad",
    [
        "abc",
        "2024-13-01",
        "2023-02-29",
        "01/02/2024",
        "2024-01-01' OR '1'='1",
        "'; DROP TABLE expenses; --",
        "9" * 2000,
    ],
    ids=[
        "word", "month-13", "not-a-leap-year", "slashes",
        "sql-or", "sql-drop", "very-long",
    ],
)
@pytest.mark.parametrize("param", ["from_", "to"])
def test_malformed_date_shows_error_and_unfiltered_data(auth_client, param, bad):
    before = expense_snapshot()
    page = fetch(auth_client, **{param: bad})
    assert error_text(page), "Expected a validation error message"
    assert_unfiltered_seed(page)
    assert expense_snapshot() == before, "Expenses must be untouched"


@pytest.mark.parametrize("bad_param", ["from_", "to"])
def test_one_bad_date_means_no_filter_at_all(auth_client, day, bad_param):
    params = {"from_": day(8), "to": day(2)}
    params[bad_param] = "abc"
    page = fetch(auth_client, **params)
    assert error_text(page)
    assert_unfiltered_seed(page)


def test_from_after_to_shows_error_and_unfiltered_data(auth_client, day):
    page = fetch(auth_client, from_=day(5), to=day(2))
    assert error_text(page)
    assert_unfiltered_seed(page)
    assert clear_link(page) == "/profile"


@pytest.mark.parametrize(
    "query", [{"from_": ""}, {"to": ""}, {"from_": "", "to": ""}]
)
def test_empty_params_are_treated_as_not_supplied(auth_client, query):
    page = fetch(auth_client, **query)
    assert error_text(page) is None
    assert_unfiltered_seed(page)
    assert clear_link(page) is None


def test_empty_from_with_valid_to_filters_by_to(auth_client, day):
    page = fetch(auth_client, from_="", to=day(2))
    assert error_text(page) is None
    assert transaction_dates(page) == [day(2), day(1)]


@pytest.mark.skipif(
    sys.version_info < (3, 11),
    reason="date.fromisoformat accepts YYYYMMDD only from Python 3.11",
)
def test_queries_receive_normalised_date_not_raw_string(auth_client, day):
    compact = day(8).replace("-", "")
    page = fetch(auth_client, from_=compact, to=compact)
    assert transaction_dates(page) == [day(8)]
    assert input_value(page, "from") == day(8)


# ------------------------------------------------------------------ #
# User isolation and DB side effects                                  #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize(
    "query",
    [
        {"from_": "2001-07-01"},
        {"to": "2001-07-31"},
        {"from_": "2001-07-01", "to": "2001-07-31"},
    ],
)
def test_filter_never_shows_another_users_expenses(
    auth_client, demo_id, query
):
    other_id = db_module.create_user("Other", "other@example.com", "password123")
    add_expense(other_id, 9999.0, "Travel", "2001-07-10", "Private trip")
    add_expense(demo_id, 5.0, "Food", "2001-07-10", "Own snack")
    page = fetch(auth_client, **query)
    assert "Own snack" in page
    assert "Private trip" not in page
    assert "Travel" not in category_names(page)
    assert "9,999" not in page


def test_filtering_does_not_modify_the_database(auth_client, day):
    before = expense_snapshot()
    fetch(auth_client, from_=day(1), to=day(3))
    fetch(auth_client, from_="abc")
    assert expense_snapshot() == before


# ------------------------------------------------------------------ #
# Query helpers (signatures listed in the spec)                       #
# ------------------------------------------------------------------ #

def test_summary_stats_accepts_inclusive_date_range(demo_id, day):
    result = get_summary_stats(demo_id, date_from=day(1), date_to=day(3))
    assert result == {
        "total_spent": 162.50,
        "transaction_count": 3,
        "top_category": "Bills",
    }


def test_recent_transactions_accepts_date_range(demo_id, day):
    rows = get_recent_transactions(demo_id, date_from=day(2), date_to=day(4))
    assert [r["date"] for r in rows] == [day(4), day(3), day(2)]


def test_category_breakdown_accepts_date_range(demo_id, day):
    rows = get_category_breakdown(demo_id, date_from=day(7), date_to=day(8))
    assert [r["name"] for r in rows] == ["Food", "Other"]
    assert sum(r["percent"] for r in rows) == 100


def test_query_helpers_without_dates_cover_all_expenses(demo_id):
    assert get_summary_stats(demo_id)["transaction_count"] == 8
    assert len(get_recent_transactions(demo_id)) == 8
    assert len(get_category_breakdown(demo_id)) == 7


# ------------------------------------------------------------------ #
# Stylesheet rules                                                    #
# ------------------------------------------------------------------ #

def test_profile_stylesheet_has_no_hardcoded_hex_colours():
    path = os.path.join(ROOT, "static", "css", "profile.css")
    with open(path, encoding="utf-8") as f:
        css = f.read()
    assert re.search(r":[^;{}]*#[0-9a-fA-F]{3,8}\b", css) is None
