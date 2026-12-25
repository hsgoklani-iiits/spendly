"""Tests for .claude/specs/07-add-expense.md.

The `app` and `client` fixtures come from tests/conftest.py, which gives every
test a freshly seeded temporary database.
"""

import os
import re
import sqlite3
import sys
from datetime import date, timedelta
from html.parser import HTMLParser

import pytest

import database.db as db_module

ADD_URL = "/expenses/add"
PROFILE_URL = "/profile"
DEMO = {"email": "demo@spendly.com", "password": "demo123"}
SPEC_CATEGORIES = [
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------------ #
# DB helpers                                                          #
# ------------------------------------------------------------------ #

def run_sql(sql, params=()):
    conn = db_module.get_db()
    try:
        rows = conn.execute(sql, params).fetchall()
        conn.commit()
        return rows
    finally:
        conn.close()


def expense_snapshot():
    return [tuple(r) for r in run_sql("SELECT * FROM expenses ORDER BY id")]


def new_expenses(before):
    """Return the expense rows added since `before` (an expense_snapshot)."""
    old_ids = {row[0] for row in before}
    return [
        r
        for r in run_sql("SELECT * FROM expenses ORDER BY id")
        if r["id"] not in old_ids
    ]


def only_new_expense(before):
    rows = new_expenses(before)
    assert len(rows) == 1, f"Expected exactly one new row, got {len(rows)}"
    return rows[0]


# ------------------------------------------------------------------ #
# HTML helpers                                                        #
# ------------------------------------------------------------------ #

class PageParser(HTMLParser):
    """Collect the forms, fields, links, buttons and alerts of a page."""

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input",
            "link", "meta", "source", "track", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.forms = []
        self.inputs = {}
        self.selects = {}
        self.options = {}
        self.links = []
        self.buttons = []
        self.alerts = []
        self.labels = []
        self.stylesheets = []
        self.style_attributes = 0
        self.style_tags = 0
        self._select = None
        self._option = None
        self._link = None
        self._button = None
        self._label = None
        self._alert_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = {k: (v if v is not None else "") for k, v in attrs}
        if "style" in attrs:
            self.style_attributes += 1
        if tag == "style":
            self.style_tags += 1

        if self._alert_depth and tag not in self.VOID:
            self._alert_depth += 1
        elif attrs.get("role") == "alert":
            self.alerts.append("")
            self._alert_depth = 1

        if tag == "form":
            self.forms.append(attrs)
        elif tag == "input":
            self.inputs[attrs.get("name")] = attrs
        elif tag == "select":
            self._select = attrs.get("name")
            self.selects[self._select] = attrs
            self.options[self._select] = []
        elif tag == "option" and self._select:
            self._option = {"attrs": attrs, "text": ""}
            self.options[self._select].append(self._option)
        elif tag == "a":
            self._link = {"href": attrs.get("href"), "text": ""}
            self.links.append(self._link)
        elif tag == "button":
            self._button = {"attrs": attrs, "text": ""}
            self.buttons.append(self._button)
        elif tag == "label":
            self._label = {"for": attrs.get("for"), "text": ""}
            self.labels.append(self._label)
        elif tag == "link" and attrs.get("rel") == "stylesheet":
            self.stylesheets.append(attrs.get("href", ""))

    def handle_endtag(self, tag):
        if self._alert_depth and tag not in self.VOID:
            self._alert_depth -= 1
        if tag == "select":
            self._select = None
        elif tag == "option":
            self._option = None
        elif tag == "a":
            self._link = None
        elif tag == "button":
            self._button = None
        elif tag == "label":
            self._label = None

    def handle_data(self, data):
        if self._alert_depth:
            self.alerts[-1] += data
        for target in (self._option, self._link, self._button, self._label):
            if target is not None:
                target["text"] += data


def parse(resp):
    parser = PageParser()
    parser.feed(resp.get_data(as_text=True))
    parser.close()
    return parser


def error_messages(page):
    """Non-empty role="alert" texts."""
    return [" ".join(a.split()) for a in page.alerts if a.strip()]


def input_value(page, name):
    assert name in page.inputs, f"Expected an input named {name!r}"
    return page.inputs[name].get("value", "")


def option_value(option):
    return option["attrs"].get("value", option["text"].strip())


def selected_category(page):
    """The value a browser would show as chosen in the category select."""
    options = page.options.get("category")
    assert options, "Expected a category select with options"
    chosen = [o for o in options if "selected" in o["attrs"]]
    return option_value(chosen[-1] if chosen else options[0])


def table_rows(resp):
    body = resp.get_data(as_text=True)
    return re.findall(r"<tr\b.*?</tr>", body, re.S)


def profile_stats(client, **params):
    resp = client.get(PROFILE_URL, query_string=params)
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    def text(fragment):
        return " ".join(re.sub(r"<[^>]+>", " ", fragment).split())

    labels = re.findall(r'class="dash-stat-label">(.*?)</div>', body, re.S)
    values = re.findall(r'class="dash-stat-value">(.*?)</div>', body, re.S)
    return {text(k): text(v) for k, v in zip(labels, values)}


# ------------------------------------------------------------------ #
# Fixtures                                                            #
# ------------------------------------------------------------------ #

@pytest.fixture
def auth_client(client):
    resp = client.post("/login", data=DEMO)
    assert resp.status_code == 302, "Demo login should succeed"
    return client


@pytest.fixture
def demo_id(app):
    return run_sql("SELECT id FROM users WHERE email = ?", (DEMO["email"],))[0][0]


@pytest.fixture
def other_user(app):
    credentials = {"email": "other@example.com", "password": "password123"}
    user_id = db_module.create_user("Other Person", **credentials)
    return {"id": user_id, **credentials}


def valid_form(**overrides):
    form = {
        "amount": "42.50",
        "category": "Food",
        "date": "2024-03-15",
        "description": "Team lunch",
    }
    form.update(overrides)
    return form


def assert_saved(resp):
    assert resp.status_code == 302, "A valid submission should redirect"
    assert resp.headers["Location"].endswith(PROFILE_URL)


def assert_rejected(resp, before):
    """Re-rendered form, one error message, database untouched."""
    assert resp.status_code == 200, "A failed submit re-renders with 200"
    page = parse(resp)
    assert len(error_messages(page)) == 1, "Expected one error message"
    assert "amount" in page.inputs, "Expected the form to be rendered again"
    assert expense_snapshot() == before, "Nothing may be saved on failure"
    return page


def assert_redirects_to_login(resp):
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


# ------------------------------------------------------------------ #
# Auth guard                                                          #
# ------------------------------------------------------------------ #

class TestAuthGuard:
    def test_get_logged_out_redirects_to_login(self, client):
        assert_redirects_to_login(client.get(ADD_URL))

    @pytest.mark.parametrize(
        "form",
        [valid_form(), valid_form(amount="abc"), {}],
        ids=["valid", "invalid", "empty"],
    )
    def test_post_logged_out_redirects_and_saves_nothing(self, client, form):
        before = expense_snapshot()
        assert_redirects_to_login(client.post(ADD_URL, data=form))
        assert expense_snapshot() == before

    def test_post_logged_out_with_forged_user_id_saves_nothing(
        self, client, demo_id
    ):
        before = expense_snapshot()
        resp = client.post(ADD_URL, data=valid_form(user_id=str(demo_id)))
        assert_redirects_to_login(resp)
        assert expense_snapshot() == before

    def test_post_after_logout_redirects_and_saves_nothing(self, auth_client):
        auth_client.get("/logout")
        before = expense_snapshot()
        assert_redirects_to_login(
            auth_client.post(ADD_URL, data=valid_form())
        )
        assert expense_snapshot() == before

    @pytest.mark.parametrize("method", ["get", "post"])
    def test_stale_session_redirects_and_is_cleared(self, client, method):
        with client.session_transaction() as sess:
            sess["user_id"] = 99999
            sess["user_name"] = "Ghost"
        before = expense_snapshot()

        data = valid_form() if method == "post" else None
        resp = getattr(client, method)(ADD_URL, data=data)

        assert_redirects_to_login(resp)
        assert expense_snapshot() == before
        with client.session_transaction() as sess:
            assert "user_id" not in sess, "Stale session should be cleared"

    def test_user_deleted_after_login_cannot_add(self, client, other_user):
        client.post(
            "/login",
            data={k: other_user[k] for k in ("email", "password")},
        )
        run_sql("DELETE FROM users WHERE id = ?", (other_user["id"],))
        before = expense_snapshot()

        assert_redirects_to_login(client.post(ADD_URL, data=valid_form()))
        assert expense_snapshot() == before


# ------------------------------------------------------------------ #
# The empty form and links                                            #
# ------------------------------------------------------------------ #

class TestForm:
    def test_get_returns_form_posting_to_add_url(self, auth_client):
        resp = auth_client.get(ADD_URL)
        assert resp.status_code == 200
        page = parse(resp)
        assert any(
            f.get("method", "").lower() == "post" and f.get("action") == ADD_URL
            for f in page.forms
        ), "Expected a POST form targeting /expenses/add"
        assert error_messages(page) == [], "A fresh form shows no error"

    def test_date_defaults_to_today(self, auth_client):
        first = date.today().isoformat()
        page = parse(auth_client.get(ADD_URL))
        last = date.today().isoformat()
        assert input_value(page, "date") in (first, last)

    def test_amount_input_attributes(self, auth_client):
        amount = parse(auth_client.get(ADD_URL)).inputs["amount"]
        assert amount.get("type") == "number"
        assert amount.get("step") == "0.01"
        assert amount.get("min") == "0.01"
        assert "required" in amount
        assert amount.get("value", "") == ""

    def test_amount_is_labelled_in_rupees(self, auth_client):
        page = parse(auth_client.get(ADD_URL))
        amount_id = page.inputs["amount"].get("id")
        assert amount_id, "The amount input needs an id for its label"
        labels = [
            lab["text"] for lab in page.labels if lab["for"] == amount_id
        ]
        assert labels, "Expected a label for the amount input"
        assert "₹" in labels[0]

    def test_date_and_description_input_attributes(self, auth_client):
        page = parse(auth_client.get(ADD_URL))
        assert page.inputs["date"].get("type") == "date"
        assert "required" in page.inputs["date"]
        description = page.inputs["description"]
        assert description.get("type", "text") == "text"
        assert description.get("maxlength") == "200"
        assert "required" not in description
        assert description.get("value", "") == ""

    def test_category_select_lists_the_seven_categories(self, auth_client):
        page = parse(auth_client.get(ADD_URL))
        assert "required" in page.selects["category"]
        values = [option_value(o) for o in page.options["category"]]
        assert [v for v in values if v] == SPEC_CATEGORIES

    def test_no_category_is_preselected(self, auth_client):
        page = parse(auth_client.get(ADD_URL))
        assert selected_category(page) == ""

    def test_has_save_button_and_cancel_link(self, auth_client):
        page = parse(auth_client.get(ADD_URL))
        assert "Save expense" in [b["text"].strip() for b in page.buttons]
        cancel = [a for a in page.links if a["text"].strip() == "Cancel"]
        assert cancel, "Expected a Cancel link"
        assert cancel[0]["href"] == PROFILE_URL

    def test_following_cancel_saves_nothing(self, auth_client):
        before = expense_snapshot()
        page = parse(auth_client.get(ADD_URL))
        href = next(
            a["href"] for a in page.links if a["text"].strip() == "Cancel"
        )
        assert auth_client.get(href).status_code == 200
        assert expense_snapshot() == before

    def test_get_with_query_parameters_saves_nothing(self, auth_client):
        before = expense_snapshot()
        resp = auth_client.get(ADD_URL, query_string=valid_form())
        assert resp.status_code == 200
        assert expense_snapshot() == before

    def test_profile_has_add_expense_link(self, auth_client):
        page = parse(auth_client.get(PROFILE_URL))
        links = [a for a in page.links if a["href"] == ADD_URL]
        assert links, "Expected a link to /expenses/add on the profile page"
        assert any("Add expense" in a["text"] for a in links)

    def test_page_uses_base_layout_and_own_stylesheet(self, auth_client):
        page = parse(auth_client.get(ADD_URL))
        for name in ("css/style.css", "css/add_expense.css"):
            assert any(name in href for href in page.stylesheets), name

    def test_page_has_no_inline_styles(self, auth_client):
        page = parse(auth_client.get(ADD_URL))
        assert page.style_attributes == 0
        assert page.style_tags == 0

    @pytest.mark.parametrize("filename", ["add_expense.css", "profile.css"])
    def test_stylesheet_has_no_hardcoded_hex_colours(self, filename):
        path = os.path.join(ROOT, "static", "css", filename)
        with open(path, encoding="utf-8") as f:
            css = f.read()
        assert re.search(r":[^;{}]*#[0-9a-fA-F]{3,8}\b", css) is None

    @pytest.mark.parametrize("method", ["put", "patch", "delete"])
    def test_unsupported_method_returns_405(self, auth_client, method):
        before = expense_snapshot()
        resp = getattr(auth_client, method)(ADD_URL)
        assert resp.status_code == 405
        assert expense_snapshot() == before


# ------------------------------------------------------------------ #
# Successful submission                                               #
# ------------------------------------------------------------------ #

class TestSuccess:
    def test_valid_post_redirects_and_saves_one_row(self, auth_client, demo_id):
        before = expense_snapshot()
        assert_saved(auth_client.post(ADD_URL, data=valid_form()))

        row = only_new_expense(before)
        assert row["user_id"] == demo_id
        assert row["amount"] == pytest.approx(42.50)
        assert row["category"] == "Food"
        assert row["date"] == "2024-03-15"
        assert row["description"] == "Team lunch"
        assert row["created_at"]

    def test_profile_total_and_count_include_new_expense(self, auth_client):
        before = profile_stats(auth_client)
        assert before["Total spent"] == "₹350.25"
        assert before["Transactions"] == "8"

        resp = auth_client.post(
            ADD_URL,
            data=valid_form(amount="100", date=date.today().isoformat()),
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert resp.request.path == PROFILE_URL

        after = profile_stats(auth_client)
        assert after["Total spent"] == "₹450.25"
        assert after["Transactions"] == "9"

    def test_reloading_after_redirect_does_not_submit_twice(self, auth_client):
        before = expense_snapshot()
        resp = auth_client.post(ADD_URL, data=valid_form())
        auth_client.get(resp.headers["Location"])
        auth_client.get(resp.headers["Location"])
        assert len(new_expenses(before)) == 1

    def test_today_without_description_is_listed_with_dash(self, auth_client):
        before = expense_snapshot()
        assert_saved(auth_client.post(
            ADD_URL,
            data=valid_form(
                amount="7.77",
                date=date.today().isoformat(),
                description="",
            ),
        ))
        assert only_new_expense(before)["description"] is None

        rows = [
            r for r in table_rows(auth_client.get(PROFILE_URL)) if "7.77" in r
        ]
        assert len(rows) == 1, "Expected the new expense in the list"
        assert "—" in rows[0] or "&mdash;" in rows[0]
        assert "None" not in rows[0]

    @pytest.mark.parametrize("category", SPEC_CATEGORIES)
    def test_every_category_is_accepted(self, auth_client, category):
        before = expense_snapshot()
        assert_saved(auth_client.post(
            ADD_URL, data=valid_form(category=category)
        ))
        assert only_new_expense(before)["category"] == category

    @pytest.mark.parametrize(
        "raw, stored",
        [
            ("0.01", 0.01),
            ("0.006", 0.01),
            ("5", 5.0),
            ("12.346", 12.35),
            ("12.344", 12.34),
            ("1e3", 1000.0),
            ("10000000", 10_000_000.0),
            ("10000000.00", 10_000_000.0),
        ],
    )
    def test_valid_amount_is_saved_rounded(self, auth_client, raw, stored):
        before = expense_snapshot()
        assert_saved(auth_client.post(ADD_URL, data=valid_form(amount=raw)))
        assert only_new_expense(before)["amount"] == pytest.approx(
            stored, abs=1e-9
        )

    @pytest.mark.parametrize(
        "day",
        [
            "1999-12-31",
            "2024-02-29",
            (date.today() - timedelta(days=1)).isoformat(),
            (date.today() + timedelta(days=1)).isoformat(),
            "2099-01-01",
        ],
    )
    def test_past_and_future_dates_are_accepted(self, auth_client, day):
        before = expense_snapshot()
        assert_saved(auth_client.post(ADD_URL, data=valid_form(date=day)))
        assert only_new_expense(before)["date"] == day

    @pytest.mark.skipif(
        sys.version_info < (3, 11),
        reason="date.fromisoformat accepts YYYYMMDD only from Python 3.11",
    )
    def test_date_is_stored_in_isoformat(self, auth_client):
        before = expense_snapshot()
        assert_saved(auth_client.post(
            ADD_URL, data=valid_form(date="20240315")
        ))
        assert only_new_expense(before)["date"] == "2024-03-15"

    @pytest.mark.parametrize("day", ["1999-06-15", "2099-06-15"])
    def test_new_expense_is_found_by_date_filter(self, auth_client, day):
        assert_saved(auth_client.post(
            ADD_URL, data=valid_form(amount="33", date=day)
        ))
        result = profile_stats(auth_client, **{"from": day, "to": day})
        assert result["Transactions"] == "1"
        assert result["Total spent"] == "₹33.00"

    @pytest.mark.parametrize("raw", ["", "   ", " \t "])
    def test_blank_description_is_stored_as_null(self, auth_client, raw):
        before = expense_snapshot()
        assert_saved(auth_client.post(
            ADD_URL, data=valid_form(description=raw)
        ))
        assert only_new_expense(before)["description"] is None

    def test_omitted_description_is_stored_as_null(self, auth_client):
        form = valid_form()
        del form["description"]
        before = expense_snapshot()
        assert_saved(auth_client.post(ADD_URL, data=form))
        assert only_new_expense(before)["description"] is None

    def test_description_is_stripped(self, auth_client):
        before = expense_snapshot()
        assert_saved(auth_client.post(
            ADD_URL, data=valid_form(description="   Bus fare  ")
        ))
        assert only_new_expense(before)["description"] == "Bus fare"

    @pytest.mark.parametrize(
        "raw", ["x" * 200, "  " + "x" * 200 + "  "], ids=["exact", "padded"]
    )
    def test_200_character_description_is_accepted(self, auth_client, raw):
        before = expense_snapshot()
        assert_saved(auth_client.post(
            ADD_URL, data=valid_form(description=raw)
        ))
        assert only_new_expense(before)["description"] == "x" * 200

    @pytest.mark.parametrize(
        "text",
        [
            "'); DROP TABLE expenses; --",
            "O'Brien's \"special\"",
            "Café ☕ ₹ नमस्ते",
        ],
        ids=["sql", "quotes", "unicode"],
    )
    def test_special_characters_are_stored_literally(self, auth_client, text):
        before = expense_snapshot()
        assert_saved(auth_client.post(
            ADD_URL, data=valid_form(description=text)
        ))
        assert only_new_expense(before)["description"] == text
        assert len(expense_snapshot()) == len(before) + 1

    def test_html_in_description_is_escaped_on_profile(self, auth_client):
        payload = "<script>alert(1)</script>"
        assert_saved(auth_client.post(
            ADD_URL,
            data=valid_form(
                description=payload, date=date.today().isoformat()
            ),
        ))
        body = auth_client.get(PROFILE_URL).get_data(as_text=True)
        assert payload not in body
        assert "&lt;script&gt;" in body


# ------------------------------------------------------------------ #
# Validation errors                                                   #
# ------------------------------------------------------------------ #

BAD_AMOUNTS = [
    "", "   ", "0", "0.00", "-0", "-5", "-0.01", "0.004", "abc", "12abc",
    "1,000", "12.5.5", "₹50", "nan", "NaN", "inf", "-inf", "Infinity",
    "1e309", "10000000.01", "10000001", "1; DROP TABLE expenses", "9" * 500,
]

BAD_CATEGORIES = [
    "", "Travel", "food", "FOOD", " Food", "Food ", "Food,Bills",
    "Food' OR '1'='1", "x" * 1000,
]

BAD_DATES = [
    "", "abc", "2024-13-01", "2024-00-10", "2023-02-29", "2024-04-31",
    "15/03/2024", "03-15-2024", "2024-03-15T10:00:00", "today",
    "2024-01-01' OR '1'='1", "9" * 500,
]


class TestValidation:
    @pytest.mark.parametrize("amount", BAD_AMOUNTS)
    def test_bad_amount_shows_error_and_saves_nothing(
        self, auth_client, amount
    ):
        before = expense_snapshot()
        resp = auth_client.post(ADD_URL, data=valid_form(amount=amount))
        assert_rejected(resp, before)

    @pytest.mark.parametrize("category", BAD_CATEGORIES)
    def test_bad_category_shows_error_and_saves_nothing(
        self, auth_client, category
    ):
        before = expense_snapshot()
        resp = auth_client.post(ADD_URL, data=valid_form(category=category))
        assert_rejected(resp, before)

    @pytest.mark.parametrize("day", BAD_DATES)
    def test_bad_date_shows_error_and_saves_nothing(self, auth_client, day):
        before = expense_snapshot()
        resp = auth_client.post(ADD_URL, data=valid_form(date=day))
        assert_rejected(resp, before)

    @pytest.mark.parametrize("length", [201, 5000])
    def test_long_description_shows_error_and_saves_nothing(
        self, auth_client, length
    ):
        before = expense_snapshot()
        resp = auth_client.post(
            ADD_URL, data=valid_form(description="x" * length)
        )
        assert_rejected(resp, before)

    @pytest.mark.parametrize("field", ["amount", "category", "date"])
    def test_missing_required_field_shows_error_and_saves_nothing(
        self, auth_client, field
    ):
        form = valid_form()
        del form[field]
        before = expense_snapshot()
        assert_rejected(auth_client.post(ADD_URL, data=form), before)

    def test_empty_post_shows_one_error(self, auth_client):
        before = expense_snapshot()
        assert_rejected(auth_client.post(ADD_URL, data={}), before)

    def test_several_bad_fields_show_one_error(self, auth_client):
        before = expense_snapshot()
        resp = auth_client.post(ADD_URL, data={
            "amount": "abc",
            "category": "Travel",
            "date": "nope",
            "description": "x" * 201,
        })
        assert_rejected(resp, before)

    def test_each_field_has_its_own_error_message(self, auth_client):
        messages = []
        for override in (
            {"amount": "0"},
            {"category": "Travel"},
            {"date": "nope"},
            {"description": "x" * 201},
        ):
            resp = auth_client.post(ADD_URL, data=valid_form(**override))
            found = error_messages(parse(resp))
            assert len(found) == 1, f"Expected one error for {override}"
            messages.append(found[0])
        assert len(set(messages)) == 4, f"Errors must be specific: {messages}"


class TestValuesKeptAfterFailure:
    @pytest.mark.parametrize(
        "field, bad",
        [
            ("amount", "-5"),
            ("amount", "abc"),
            ("amount", ""),
            ("date", "2023-02-29"),
            ("date", ""),
            ("description", "x" * 201),
        ],
        ids=[
            "negative-amount", "text-amount", "empty-amount",
            "impossible-date", "empty-date", "long-description",
        ],
    )
    def test_all_typed_values_stay_filled_in(self, auth_client, field, bad):
        form = valid_form(category="Health", **{field: bad})
        before = expense_snapshot()
        page = assert_rejected(auth_client.post(ADD_URL, data=form), before)

        for name in ("amount", "date", "description"):
            assert input_value(page, name) == form[name], f"{name} was lost"
        assert selected_category(page) == "Health"

    def test_bad_category_keeps_other_values(self, auth_client):
        form = valid_form(category="Travel")
        before = expense_snapshot()
        page = assert_rejected(auth_client.post(ADD_URL, data=form), before)

        for name in ("amount", "date", "description"):
            assert input_value(page, name) == form[name], f"{name} was lost"

    def test_values_are_kept_exactly_as_typed(self, auth_client):
        """No rounding or stripping of what is shown back to the user."""
        form = valid_form(
            amount="12.346", category="Travel", description="  Bus fare  "
        )
        before = expense_snapshot()
        page = assert_rejected(auth_client.post(ADD_URL, data=form), before)

        assert input_value(page, "amount") == "12.346"
        assert input_value(page, "description") == "  Bus fare  "

    def test_markup_in_values_is_escaped_and_preserved(self, auth_client):
        payload = '"><script>alert(1)</script>'
        before = expense_snapshot()
        resp = auth_client.post(
            ADD_URL, data=valid_form(amount="abc", description=payload)
        )
        page = assert_rejected(resp, before)
        assert input_value(page, "description") == payload
        assert "<script>alert(1)</script>" not in resp.get_data(as_text=True)

    def test_corrected_resubmission_saves_exactly_one_row(self, auth_client):
        before = expense_snapshot()
        auth_client.post(ADD_URL, data=valid_form(amount="0"))
        assert_saved(auth_client.post(ADD_URL, data=valid_form()))
        assert len(new_expenses(before)) == 1


# ------------------------------------------------------------------ #
# Ownership and isolation                                             #
# ------------------------------------------------------------------ #

class TestOwnership:
    def test_forged_user_id_in_form_is_ignored(
        self, auth_client, demo_id, other_user
    ):
        before = expense_snapshot()
        assert_saved(auth_client.post(
            ADD_URL, data=valid_form(user_id=str(other_user["id"]))
        ))
        assert only_new_expense(before)["user_id"] == demo_id

    def test_forged_user_id_in_query_string_is_ignored(
        self, auth_client, demo_id, other_user
    ):
        before = expense_snapshot()
        assert_saved(auth_client.post(
            ADD_URL,
            query_string={"user_id": other_user["id"]},
            data=valid_form(),
        ))
        assert only_new_expense(before)["user_id"] == demo_id

    def test_new_expense_is_hidden_from_other_users(
        self, app, auth_client, other_user
    ):
        assert_saved(auth_client.post(
            ADD_URL,
            data=valid_form(amount="4321", description="Private purchase"),
        ))
        mine = auth_client.get(PROFILE_URL).get_data(as_text=True)
        only_day = {"from": "2024-03-15", "to": "2024-03-15"}
        mine_filtered = auth_client.get(PROFILE_URL, query_string=only_day)
        assert "Private purchase" in mine_filtered.get_data(as_text=True)
        assert "4,321" in mine

        other = app.test_client()
        login = other.post(
            "/login",
            data={k: other_user[k] for k in ("email", "password")},
        )
        assert login.status_code == 302
        for params in ({}, only_day):
            resp = other.get(PROFILE_URL, query_string=params)
            body = resp.get_data(as_text=True)
            assert "Private purchase" not in body
            assert "4,321" not in body
        assert profile_stats(other)["Transactions"] == "0"

    def test_expense_belongs_to_the_logged_in_user(self, client, other_user):
        client.post(
            "/login",
            data={k: other_user[k] for k in ("email", "password")},
        )
        before = expense_snapshot()
        assert_saved(client.post(ADD_URL, data=valid_form()))
        assert only_new_expense(before)["user_id"] == other_user["id"]


# ------------------------------------------------------------------ #
# database/db.py                                                      #
# ------------------------------------------------------------------ #

class TrackedConnection:
    """Wrap a sqlite3 connection and record whether it was closed."""

    def __init__(self, conn):
        self._conn = conn
        self.closed = False

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        self.closed = True
        self._conn.close()


@pytest.fixture
def tracked_connections(app, monkeypatch):
    opened = []
    real_get_db = db_module.get_db

    def get_db():
        opened.append(TrackedConnection(real_get_db()))
        return opened[-1]

    monkeypatch.setattr(db_module, "get_db", get_db)
    return opened


class TestCreateExpense:
    def test_categories_constant_matches_spec(self):
        assert list(db_module.CATEGORIES) == SPEC_CATEGORIES

    def test_inserts_one_row_and_returns_its_id(self, demo_id):
        before = expense_snapshot()
        new_id = db_module.create_expense(
            demo_id, 9.5, "Bills", "2024-01-02", "Water"
        )
        row = only_new_expense(before)
        assert row["id"] == new_id
        assert (
            row["user_id"], row["amount"], row["category"],
            row["date"], row["description"],
        ) == (demo_id, 9.5, "Bills", "2024-01-02", "Water")

    def test_none_description_is_stored_as_null(self, demo_id):
        new_id = db_module.create_expense(
            demo_id, 1.0, "Other", "2024-01-02", None
        )
        rows = run_sql(
            "SELECT description IS NULL FROM expenses WHERE id = ?", (new_id,)
        )
        assert rows[0][0] == 1

    def test_unknown_user_violates_foreign_key(self, app):
        before = expense_snapshot()
        with pytest.raises(sqlite3.IntegrityError):
            db_module.create_expense(
                99999, 1.0, "Food", "2024-01-02", None
            )
        assert expense_snapshot() == before

    def test_closes_connection_on_success(self, demo_id, tracked_connections):
        db_module.create_expense(demo_id, 1.0, "Food", "2024-01-02", None)
        assert tracked_connections, "Expected a connection to be opened"
        assert all(c.closed for c in tracked_connections)

    def test_closes_connection_on_failure(self, tracked_connections):
        with pytest.raises(sqlite3.IntegrityError):
            db_module.create_expense(99999, 1.0, "Food", "2024-01-02", None)
        assert tracked_connections, "Expected a connection to be opened"
        assert all(c.closed for c in tracked_connections)
