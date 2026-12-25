"""Tests for .claude/specs/08-edit-expense.md.

The `app` and `client` fixtures come from tests/conftest.py, which gives every
test a freshly seeded temporary database. Helpers and the login fixtures are
reused from tests/test_07-add-expense.py.
"""

import importlib
import os
import re
import sqlite3
from datetime import date

import pytest
from flask import url_for

import database.db as db_module
from database.queries import get_recent_transactions

# The hyphen in the file name rules out a plain import statement.
step7 = importlib.import_module("test_07-add-expense")

auth_client = step7.auth_client
demo_id = step7.demo_id
other_user = step7.other_user
tracked_connections = step7.tracked_connections

PageParser = step7.PageParser
parse = step7.parse
run_sql = step7.run_sql
expense_snapshot = step7.expense_snapshot
error_messages = step7.error_messages
input_value = step7.input_value
option_value = step7.option_value
selected_category = step7.selected_category
table_rows = step7.table_rows
profile_stats = step7.profile_stats
valid_form = step7.valid_form
assert_saved = step7.assert_saved
assert_rejected = step7.assert_rejected
assert_redirects_to_login = step7.assert_redirects_to_login

ADD_URL = step7.ADD_URL
PROFILE_URL = step7.PROFILE_URL
ROOT = step7.ROOT
SPEC_CATEGORIES = step7.SPEC_CATEGORIES

EDIT_HREF = re.compile(r"^/expenses/(\d+)/edit$")
OLD_CREATED_AT = "2020-01-01 00:00:00"
MARCH = {"from": "2024-03-01", "to": "2024-03-31"}


# ------------------------------------------------------------------ #
# Helpers                                                             #
# ------------------------------------------------------------------ #

def edit_url(expense_id):
    return f"/expenses/{expense_id}/edit"


def add_row(user_id, amount=42.5, category="Food", day="2024-03-15",
            description="Team lunch"):
    """Insert an expense with an old created_at, so any change to it shows."""
    new_id = db_module.create_expense(
        user_id, amount, category, day, description
    )
    run_sql(
        "UPDATE expenses SET created_at = ? WHERE id = ?",
        (OLD_CREATED_AT, new_id),
    )
    return new_id


def get_row(expense_id):
    rows = run_sql("SELECT * FROM expenses WHERE id = ?", (expense_id,))
    assert len(rows) == 1, f"Expected expense {expense_id} to exist"
    return dict(rows[0])


def changed_form(**overrides):
    """A valid submission that differs from add_row() in every field."""
    form = valid_form(
        amount="99.99",
        category="Bills",
        date="2024-03-20",
        description="Water bill",
    )
    form.update(overrides)
    return form


def login(client, credentials):
    resp = client.post(
        "/login",
        data={k: credentials[k] for k in ("email", "password")},
    )
    assert resp.status_code == 302, "Login should succeed"


class LinkParser(PageParser):
    """PageParser that also keeps link attributes and table header cells."""

    def __init__(self):
        super().__init__()
        self.anchors = []
        self.headers = []
        self._header = None

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        attrs = {k: (v or "") for k, v in attrs}
        if tag == "a":
            self.anchors.append(attrs)
        elif tag == "th":
            self._header = {"classes": [], "text": ""}
            self.headers.append(self._header)
        if self._header is not None:
            self._header["classes"] += attrs.get("class", "").split()

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        if tag == "th":
            self._header = None

    def handle_data(self, data):
        super().handle_data(data)
        if self._header is not None:
            self._header["text"] += data


def profile_page(client, **params):
    resp = client.get(PROFILE_URL, query_string=params)
    assert resp.status_code == 200
    parser = LinkParser()
    parser.feed(resp.get_data(as_text=True))
    parser.close()
    return parser


def edit_links(page):
    return [a for a in page.anchors if EDIT_HREF.match(a.get("href", ""))]


def linked_ids(page):
    return [int(EDIT_HREF.match(a["href"]).group(1)) for a in edit_links(page)]


def row_for(client, expense_id, **params):
    """The /profile table row holding the Edit link for expense_id."""
    resp = client.get(PROFILE_URL, query_string=params)
    rows = [
        r for r in table_rows(resp) if f'href="{edit_url(expense_id)}"' in r
    ]
    assert len(rows) == 1, f"Expected one row for expense {expense_id}"
    return rows[0]


def breakdown(client, **params):
    """{category: amount text} from the category breakdown on /profile."""
    body = client.get(PROFILE_URL, query_string=params).get_data(as_text=True)
    pairs = re.findall(
        r'class="profile-cat-name">(.*?)</span>.*?'
        r'class="profile-cat-amount">\s*(₹[\d,.]+)',
        body,
        re.S,
    )
    return dict(pairs)


@pytest.fixture
def expense_id(demo_id):
    return add_row(demo_id)


@pytest.fixture
def other_expense_id(other_user):
    return add_row(
        other_user["id"],
        amount=8765.0,
        category="Health",
        description="Confidential clinic visit",
    )


# ------------------------------------------------------------------ #
# Auth guard                                                          #
# ------------------------------------------------------------------ #

class TestAuthGuard:
    def test_get_logged_out_redirects_to_login(self, client, expense_id):
        assert_redirects_to_login(client.get(edit_url(expense_id)))

    @pytest.mark.parametrize("target", [999999, 10**30])
    def test_get_logged_out_missing_expense_redirects_not_404(
        self, client, target
    ):
        assert_redirects_to_login(client.get(edit_url(target)))

    @pytest.mark.parametrize(
        "form",
        [changed_form(), changed_form(amount="abc"), {}],
        ids=["valid", "invalid", "empty"],
    )
    def test_post_logged_out_redirects_and_changes_nothing(
        self, client, expense_id, form
    ):
        before = expense_snapshot()
        resp = client.post(edit_url(expense_id), data=form)
        assert_redirects_to_login(resp)
        assert expense_snapshot() == before

    def test_post_logged_out_with_forged_user_id_changes_nothing(
        self, client, demo_id, expense_id
    ):
        before = expense_snapshot()
        resp = client.post(
            edit_url(expense_id),
            data=changed_form(user_id=str(demo_id)),
        )
        assert_redirects_to_login(resp)
        assert expense_snapshot() == before

    @pytest.mark.parametrize("method", ["get", "post"])
    def test_after_logout_redirects_and_changes_nothing(
        self, auth_client, expense_id, method
    ):
        auth_client.get("/logout")
        before = expense_snapshot()
        data = changed_form() if method == "post" else None
        resp = getattr(auth_client, method)(edit_url(expense_id), data=data)
        assert_redirects_to_login(resp)
        assert expense_snapshot() == before

    @pytest.mark.parametrize("method", ["get", "post"])
    def test_stale_session_redirects_to_login(
        self, client, expense_id, method
    ):
        with client.session_transaction() as sess:
            sess["user_id"] = 99999
            sess["user_name"] = "Ghost"
        before = expense_snapshot()
        data = changed_form() if method == "post" else None

        resp = getattr(client, method)(edit_url(expense_id), data=data)

        assert_redirects_to_login(resp)
        assert expense_snapshot() == before
        with client.session_transaction() as sess:
            assert "user_id" not in sess, "Stale session should be cleared"


# ------------------------------------------------------------------ #
# Ownership and missing expenses                                      #
# ------------------------------------------------------------------ #

class TestNotFound:
    @pytest.mark.parametrize("target", [0, 999999, 2**63 - 1, 2**63, 10**30])
    @pytest.mark.parametrize("method", ["get", "post"])
    def test_missing_or_oversized_id_returns_404(
        self, auth_client, target, method
    ):
        before = expense_snapshot()
        data = changed_form() if method == "post" else None
        resp = getattr(auth_client, method)(edit_url(target), data=data)
        assert resp.status_code == 404
        assert expense_snapshot() == before

    @pytest.mark.parametrize("target", ["abc", "-1", "1.5", "1%20OR%201=1"])
    def test_non_integer_id_returns_404(self, auth_client, target):
        before = expense_snapshot()
        resp = auth_client.post(edit_url(target), data=changed_form())
        assert resp.status_code == 404
        assert expense_snapshot() == before

    def test_get_other_users_expense_returns_404_without_leaking(
        self, auth_client, other_expense_id
    ):
        resp = auth_client.get(edit_url(other_expense_id))
        assert resp.status_code == 404
        body = resp.get_data(as_text=True)
        assert "Confidential clinic visit" not in body
        assert "8765" not in body

    @pytest.mark.parametrize(
        "form",
        [changed_form(), changed_form(amount="abc"), {}],
        ids=["valid", "invalid", "empty"],
    )
    def test_post_other_users_expense_returns_404_and_changes_nothing(
        self, auth_client, other_expense_id, form
    ):
        before = expense_snapshot()
        resp = auth_client.post(edit_url(other_expense_id), data=form)
        assert resp.status_code == 404
        assert expense_snapshot() == before

    @pytest.mark.parametrize("method", ["get", "post"])
    def test_other_users_and_missing_expense_look_the_same(
        self, auth_client, other_expense_id, method
    ):
        data = changed_form() if method == "post" else None
        send = getattr(auth_client, method)
        theirs = send(edit_url(other_expense_id), data=data)
        missing = send(edit_url(999999), data=data)
        assert theirs.status_code == missing.status_code == 404
        assert theirs.data == missing.data

    def test_post_to_expense_removed_after_form_load_returns_404(
        self, auth_client, expense_id
    ):
        assert auth_client.get(edit_url(expense_id)).status_code == 200
        run_sql("DELETE FROM expenses WHERE id = ?", (expense_id,))
        before = expense_snapshot()

        resp = auth_client.post(edit_url(expense_id), data=changed_form())

        assert resp.status_code == 404
        assert expense_snapshot() == before, "Nothing may be re-created"


# ------------------------------------------------------------------ #
# The pre-filled form                                                 #
# ------------------------------------------------------------------ #

class TestForm:
    def test_form_is_filled_with_saved_values(self, auth_client, expense_id):
        resp = auth_client.get(edit_url(expense_id))
        assert resp.status_code == 200
        page = parse(resp)
        assert input_value(page, "amount") == "42.50"
        assert selected_category(page) == "Food"
        assert input_value(page, "date") == "2024-03-15"
        assert input_value(page, "description") == "Team lunch"
        assert error_messages(page) == [], "A fresh form shows no error"

    def test_heading_is_edit_expense(self, auth_client, expense_id):
        body = auth_client.get(edit_url(expense_id)).get_data(as_text=True)
        assert re.search(r"<h1\b[^>]*>\s*Edit expense\s*</h1>", body)

    def test_form_posts_to_its_own_edit_url(
        self, app, auth_client, expense_id
    ):
        with app.test_request_context():
            expected = url_for("edit_expense", id=expense_id)
        page = parse(auth_client.get(edit_url(expense_id)))
        assert any(
            f.get("method", "").lower() == "post"
            and f.get("action") == expected
            for f in page.forms
        ), f"Expected a POST form targeting {expected}"

    @pytest.mark.parametrize(
        "stored, shown",
        [
            (5, "5.00"),
            (0.01, "0.01"),
            (12.3, "12.30"),
            (1234.5, "1234.50"),
            (10_000_000, "10000000.00"),
        ],
    )
    def test_amount_is_shown_with_two_decimals(
        self, auth_client, demo_id, stored, shown
    ):
        target = add_row(demo_id, amount=stored)
        page = parse(auth_client.get(edit_url(target)))
        assert input_value(page, "amount") == shown

    @pytest.mark.parametrize("category", SPEC_CATEGORIES)
    def test_saved_category_is_selected(
        self, auth_client, demo_id, category
    ):
        target = add_row(demo_id, category=category)
        page = parse(auth_client.get(edit_url(target)))
        assert selected_category(page) == category
        values = [option_value(o) for o in page.options["category"]]
        assert [v for v in values if v] == SPEC_CATEGORIES

    def test_null_description_is_an_empty_field(self, auth_client, demo_id):
        target = add_row(demo_id, description=None)
        page = parse(auth_client.get(edit_url(target)))
        assert input_value(page, "description") == ""

    def test_saved_markup_in_description_is_escaped(
        self, auth_client, demo_id
    ):
        payload = '"><script>alert(1)</script>'
        target = add_row(demo_id, description=payload)
        resp = auth_client.get(edit_url(target))
        assert input_value(parse(resp), "description") == payload
        assert "<script>alert(1)</script>" not in resp.get_data(as_text=True)

    @pytest.mark.parametrize("name", ["amount", "date", "description"])
    def test_field_limits_match_add_form(
        self, auth_client, expense_id, name
    ):
        add_page = parse(auth_client.get(ADD_URL))
        edit_page = parse(auth_client.get(edit_url(expense_id)))
        keys = ("type", "step", "min", "max", "maxlength", "required")
        assert name in edit_page.inputs
        for key in keys:
            assert (
                edit_page.inputs[name].get(key)
                == add_page.inputs[name].get(key)
            ), f"{name} {key!r} differs from the add form"

    def test_category_is_required(self, auth_client, expense_id):
        page = parse(auth_client.get(edit_url(expense_id)))
        assert "required" in page.selects["category"]

    def test_has_save_changes_button_and_cancel_link(
        self, auth_client, expense_id
    ):
        page = parse(auth_client.get(edit_url(expense_id)))
        assert "Save changes" in [b["text"].strip() for b in page.buttons]
        cancel = [a for a in page.links if a["text"].strip() == "Cancel"]
        assert cancel, "Expected a Cancel link"
        assert cancel[0]["href"] == PROFILE_URL

    def test_following_cancel_saves_nothing(self, auth_client, expense_id):
        before = expense_snapshot()
        page = parse(auth_client.get(edit_url(expense_id)))
        href = next(
            a["href"] for a in page.links if a["text"].strip() == "Cancel"
        )
        assert auth_client.get(href).status_code == 200
        assert expense_snapshot() == before

    def test_get_with_query_parameters_changes_nothing(
        self, auth_client, expense_id
    ):
        before = expense_snapshot()
        resp = auth_client.get(
            edit_url(expense_id), query_string=changed_form()
        )
        assert resp.status_code == 200
        assert input_value(parse(resp), "amount") == "42.50"
        assert expense_snapshot() == before

    def test_page_uses_base_layout_and_own_stylesheet(
        self, auth_client, expense_id
    ):
        page = parse(auth_client.get(edit_url(expense_id)))
        for name in ("css/style.css", "css/edit_expense.css"):
            assert any(name in href for href in page.stylesheets), name

    def test_page_has_no_inline_styles(self, auth_client, expense_id):
        page = parse(auth_client.get(edit_url(expense_id)))
        assert page.style_attributes == 0
        assert page.style_tags == 0

    @pytest.mark.parametrize("filename", ["edit_expense.css", "profile.css"])
    def test_stylesheet_has_no_hardcoded_hex_colours(self, filename):
        path = os.path.join(ROOT, "static", "css", filename)
        with open(path, encoding="utf-8") as f:
            css = f.read()
        assert re.search(r":[^;{}]*#[0-9a-fA-F]{3,8}\b", css) is None

    @pytest.mark.parametrize("method", ["put", "patch", "delete"])
    def test_unsupported_method_returns_405(
        self, auth_client, expense_id, method
    ):
        before = expense_snapshot()
        resp = getattr(auth_client, method)(edit_url(expense_id))
        assert resp.status_code == 405
        assert expense_snapshot() == before


# ------------------------------------------------------------------ #
# Edit links on /profile                                              #
# ------------------------------------------------------------------ #

class TestProfileLinks:
    def test_every_row_has_one_edit_link_in_list_order(
        self, auth_client, demo_id, expense_id
    ):
        expected = [
            r["id"]
            for r in run_sql(
                "SELECT id FROM expenses WHERE user_id = ? "
                "ORDER BY date DESC, id DESC",
                (demo_id,),
            )
        ]
        page = profile_page(auth_client)
        assert linked_ids(page) == expected
        assert [
            x["text"].strip()
            for x in page.links
            if EDIT_HREF.match(x["href"] or "")
        ] == ["Edit"] * len(expected)

    def test_filtered_list_links_only_the_rows_shown(
        self, auth_client, expense_id
    ):
        page = profile_page(auth_client, **MARCH)
        assert linked_ids(page) == [expense_id]

    def test_older_rows_reached_by_filter_all_have_links(
        self, auth_client, demo_id
    ):
        ids = [add_row(demo_id, day=f"2024-03-{n:02d}") for n in range(1, 13)]
        page = profile_page(auth_client, **MARCH)
        assert linked_ids(page) == ids[::-1]

    @pytest.mark.parametrize("params", [{}, MARCH], ids=["all", "filtered"])
    def test_each_link_opens_the_form_for_its_expense(
        self, auth_client, expense_id, params
    ):
        ids = linked_ids(profile_page(auth_client, **params))
        assert expense_id in ids
        for target in ids:
            resp = auth_client.get(edit_url(target))
            assert resp.status_code == 200
            row = get_row(target)
            page = parse(resp)
            assert input_value(page, "amount") == f"{row['amount']:.2f}"
            assert input_value(page, "date") == row["date"]
            assert selected_category(page) == row["category"]
            assert input_value(page, "description") == (
                row["description"] or ""
            )

    def test_each_link_has_an_aria_label_identifying_its_row(
        self, auth_client, expense_id
    ):
        links = edit_links(profile_page(auth_client))
        labels = [a.get("aria-label", "").strip() for a in links]
        assert labels and all(labels), "Every Edit link needs an aria-label"
        assert len(set(labels)) == len(labels), "Labels must differ per row"

    def test_actions_column_has_screen_reader_only_header(self, auth_client):
        headers = profile_page(auth_client).headers
        assert len(headers) == 5
        assert headers[-1]["text"].strip(), "The column needs a label"
        assert "sr-only" in headers[-1]["classes"]

    def test_empty_row_spans_five_columns(self, auth_client):
        resp = auth_client.get(
            PROFILE_URL,
            query_string={"from": "1900-01-01", "to": "1900-01-02"},
        )
        body = resp.get_data(as_text=True)
        assert 'colspan="5"' in body
        assert 'colspan="4"' not in body

    def test_other_users_expenses_are_not_linked(
        self, auth_client, expense_id, other_expense_id
    ):
        assert other_expense_id not in linked_ids(profile_page(auth_client))
        assert linked_ids(profile_page(auth_client, **MARCH)) == [expense_id]


# ------------------------------------------------------------------ #
# Successful edit                                                     #
# ------------------------------------------------------------------ #

class TestSuccess:
    def test_valid_post_redirects_and_updates_the_row(
        self, auth_client, demo_id, expense_id
    ):
        assert_saved(auth_client.post(
            edit_url(expense_id), data=changed_form()
        ))
        assert get_row(expense_id) == {
            "id": expense_id,
            "user_id": demo_id,
            "amount": pytest.approx(99.99),
            "category": "Bills",
            "date": "2024-03-20",
            "description": "Water bill",
            "created_at": OLD_CREATED_AT,
        }

    def test_only_the_target_row_changes(
        self, auth_client, demo_id, expense_id, other_expense_id
    ):
        twin = add_row(demo_id)
        before = expense_snapshot()

        assert_saved(auth_client.post(
            edit_url(expense_id), data=changed_form()
        ))

        after = expense_snapshot()
        assert len(after) == len(before), "Editing must not add or remove"
        changed = [new[0] for old, new in zip(before, after) if old != new]
        assert changed == [expense_id]
        assert twin != expense_id

    def test_list_total_and_breakdown_show_new_values(
        self, auth_client, expense_id
    ):
        before = profile_stats(auth_client, **MARCH)
        assert before["Total spent"] == "₹42.50"
        assert breakdown(auth_client, **MARCH) == {"Food": "₹42.50"}
        overall = profile_stats(auth_client)
        assert overall["Total spent"] == "₹392.75"
        assert overall["Transactions"] == "9"

        resp = auth_client.post(
            edit_url(expense_id),
            data=changed_form(),
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert resp.request.path == PROFILE_URL

        after = profile_stats(auth_client, **MARCH)
        assert after["Total spent"] == "₹99.99"
        assert after["Transactions"] == "1"
        assert after["Top category"] == "Bills"
        assert breakdown(auth_client, **MARCH) == {"Bills": "₹99.99"}
        overall = profile_stats(auth_client)
        assert overall["Total spent"] == "₹450.24"
        assert overall["Transactions"] == "9"

        row = row_for(auth_client, expense_id)
        for text in ("2024-03-20", "Water bill", "Bills", "₹99.99"):
            assert text in row
        assert "Team lunch" not in row

    def test_moving_the_date_moves_it_between_filters(
        self, auth_client, expense_id
    ):
        assert_saved(auth_client.post(
            edit_url(expense_id), data=changed_form(date="1999-06-15")
        ))
        assert linked_ids(profile_page(auth_client, **MARCH)) == []
        june = {"from": "1999-06-15", "to": "1999-06-15"}
        assert linked_ids(profile_page(auth_client, **june)) == [expense_id]

    @pytest.mark.parametrize(
        "amount, category, day, description",
        [
            (42.5, "Food", "2024-03-15", "Team lunch"),
            (0.01, "Other", "2099-01-01", None),
            (10_000_000.0, "Shopping", "1999-12-31", "x" * 200),
        ],
        ids=["typical", "null-description", "limits"],
    )
    def test_saving_the_prefilled_form_unchanged_keeps_the_row(
        self, auth_client, demo_id, amount, category, day, description
    ):
        target = add_row(demo_id, amount, category, day, description)
        before = expense_snapshot()
        page = parse(auth_client.get(edit_url(target)))
        form = {
            name: input_value(page, name)
            for name in ("amount", "date", "description")
        }
        form["category"] = selected_category(page)

        assert_saved(auth_client.post(edit_url(target), data=form))
        assert expense_snapshot() == before

    @pytest.mark.parametrize("raw", ["", "   ", " \t "])
    def test_cleared_description_is_saved_as_null_and_listed_as_dash(
        self, auth_client, expense_id, raw
    ):
        assert_saved(auth_client.post(
            edit_url(expense_id), data=changed_form(description=raw)
        ))
        assert get_row(expense_id)["description"] is None
        row = row_for(auth_client, expense_id)
        assert "—" in row or "&mdash;" in row
        assert "None" not in row

    def test_omitted_description_is_saved_as_null(
        self, auth_client, expense_id
    ):
        form = changed_form()
        del form["description"]
        assert_saved(auth_client.post(edit_url(expense_id), data=form))
        assert get_row(expense_id)["description"] is None

    def test_description_can_be_added(self, auth_client, demo_id):
        target = add_row(demo_id, description=None)
        assert_saved(auth_client.post(
            edit_url(target), data=changed_form(description="  Bus fare  ")
        ))
        assert get_row(target)["description"] == "Bus fare"

    @pytest.mark.parametrize(
        "raw, stored",
        [
            ("0.01", 0.01),
            ("0.006", 0.01),
            ("12.346", 12.35),
            ("1e3", 1000.0),
            ("10000000", 10_000_000.0),
        ],
    )
    def test_valid_amount_is_saved_rounded(
        self, auth_client, expense_id, raw, stored
    ):
        assert_saved(auth_client.post(
            edit_url(expense_id), data=changed_form(amount=raw)
        ))
        assert get_row(expense_id)["amount"] == pytest.approx(
            stored, abs=1e-9
        )

    @pytest.mark.parametrize("category", SPEC_CATEGORIES)
    def test_every_category_is_accepted(
        self, auth_client, expense_id, category
    ):
        assert_saved(auth_client.post(
            edit_url(expense_id), data=changed_form(category=category)
        ))
        assert get_row(expense_id)["category"] == category

    @pytest.mark.parametrize(
        "day",
        ["1999-12-31", "2024-02-29", date.today().isoformat(), "2099-01-01"],
    )
    def test_past_and_future_dates_are_accepted(
        self, auth_client, expense_id, day
    ):
        assert_saved(auth_client.post(
            edit_url(expense_id), data=changed_form(date=day)
        ))
        assert get_row(expense_id)["date"] == day

    @pytest.mark.parametrize(
        "text",
        [
            "x" * 200,
            "'); DROP TABLE expenses; --",
            "O'Brien's \"special\"",
            "Café ☕ ₹ नमस्ते",
        ],
        ids=["max-length", "sql", "quotes", "unicode"],
    )
    def test_description_is_stored_literally(
        self, auth_client, expense_id, text
    ):
        count = len(expense_snapshot())
        assert_saved(auth_client.post(
            edit_url(expense_id), data=changed_form(description=text)
        ))
        assert get_row(expense_id)["description"] == text
        assert len(expense_snapshot()) == count

    def test_html_in_description_is_escaped_on_profile(
        self, auth_client, expense_id
    ):
        payload = "<script>alert(1)</script>"
        assert_saved(auth_client.post(
            edit_url(expense_id), data=changed_form(description=payload)
        ))
        resp = auth_client.get(PROFILE_URL, query_string=MARCH)
        body = resp.get_data(as_text=True)
        assert payload not in body
        assert "&lt;script&gt;" in body

    def test_forged_ids_and_timestamps_are_ignored(
        self, auth_client, demo_id, expense_id, other_user, other_expense_id
    ):
        theirs = get_row(other_expense_id)
        forged = {
            "id": str(other_expense_id),
            "expense_id": str(other_expense_id),
            "user_id": str(other_user["id"]),
            "created_at": "1970-01-01 00:00:00",
        }

        assert_saved(auth_client.post(
            edit_url(expense_id),
            query_string=forged,
            data=changed_form(**forged),
        ))

        mine = get_row(expense_id)
        assert mine["user_id"] == demo_id
        assert mine["created_at"] == OLD_CREATED_AT
        assert mine["description"] == "Water bill"
        assert get_row(other_expense_id) == theirs

    def test_non_demo_user_can_edit_their_own_expense(
        self, client, other_user, other_expense_id
    ):
        login(client, other_user)
        assert_saved(client.post(
            edit_url(other_expense_id), data=changed_form()
        ))
        row = get_row(other_expense_id)
        assert row["user_id"] == other_user["id"]
        assert row["description"] == "Water bill"


# ------------------------------------------------------------------ #
# Validation errors                                                   #
# ------------------------------------------------------------------ #

INVALID_FIELDS = (
    [("amount", v) for v in step7.BAD_AMOUNTS]
    + [("category", v) for v in step7.BAD_CATEGORIES]
    + [("date", v) for v in step7.BAD_DATES]
    + [("description", "x" * 201)]
)


class TestValidation:
    @pytest.mark.parametrize("field, bad", INVALID_FIELDS)
    def test_bad_value_shows_error_and_changes_nothing(
        self, auth_client, expense_id, field, bad
    ):
        before = expense_snapshot()
        resp = auth_client.post(
            edit_url(expense_id), data=changed_form(**{field: bad})
        )
        assert_rejected(resp, before)

    @pytest.mark.parametrize("field", ["amount", "category", "date"])
    def test_missing_required_field_shows_error_and_changes_nothing(
        self, auth_client, expense_id, field
    ):
        form = changed_form()
        del form[field]
        before = expense_snapshot()
        resp = auth_client.post(edit_url(expense_id), data=form)
        assert_rejected(resp, before)

    def test_several_bad_fields_show_one_error(
        self, auth_client, expense_id
    ):
        before = expense_snapshot()
        resp = auth_client.post(edit_url(expense_id), data={
            "amount": "abc",
            "category": "Travel",
            "date": "nope",
            "description": "x" * 201,
        })
        assert_rejected(resp, before)

    @pytest.mark.parametrize(
        "override",
        [
            {"amount": "0"},
            {"category": "Travel"},
            {"date": "nope"},
            {"description": "x" * 201},
        ],
        ids=["amount", "category", "date", "description"],
    )
    def test_error_message_matches_add_form(
        self, auth_client, expense_id, override
    ):
        form = changed_form(**override)
        added = error_messages(parse(auth_client.post(ADD_URL, data=form)))
        edited = error_messages(
            parse(auth_client.post(edit_url(expense_id), data=form))
        )
        assert len(added) == 1
        assert edited == added

    @pytest.mark.parametrize(
        "field, bad",
        [
            ("amount", "-5"),
            ("amount", "abc"),
            ("amount", ""),
            ("amount", "12.346x"),
            ("date", "2023-02-29"),
            ("date", ""),
            ("description", "x" * 201),
        ],
        ids=[
            "negative-amount", "text-amount", "empty-amount",
            "trailing-text-amount", "impossible-date", "empty-date",
            "long-description",
        ],
    )
    def test_typed_values_stay_filled_in(
        self, auth_client, expense_id, field, bad
    ):
        form = changed_form(category="Health", **{field: bad})
        before = expense_snapshot()
        page = assert_rejected(
            auth_client.post(edit_url(expense_id), data=form), before
        )
        for name in ("amount", "date", "description"):
            assert input_value(page, name) == form[name], f"{name} was lost"
        assert selected_category(page) == "Health"

    def test_cleared_description_is_not_restored_after_failure(
        self, auth_client, expense_id
    ):
        before = expense_snapshot()
        resp = auth_client.post(
            edit_url(expense_id),
            data=changed_form(amount="0", description=""),
        )
        page = assert_rejected(resp, before)
        assert input_value(page, "description") == ""

    def test_failed_form_still_targets_the_same_expense(
        self, auth_client, expense_id
    ):
        before = expense_snapshot()
        resp = auth_client.post(
            edit_url(expense_id), data=changed_form(amount="0")
        )
        page = assert_rejected(resp, before)
        assert any(
            f.get("action") == edit_url(expense_id) for f in page.forms
        )

    def test_corrected_resubmission_updates_the_row(
        self, auth_client, expense_id
    ):
        count = len(expense_snapshot())
        auth_client.post(edit_url(expense_id), data=changed_form(amount="0"))
        assert_saved(auth_client.post(
            edit_url(expense_id), data=changed_form()
        ))
        assert get_row(expense_id)["amount"] == pytest.approx(99.99)
        assert len(expense_snapshot()) == count


# ------------------------------------------------------------------ #
# database/                                                           #
# ------------------------------------------------------------------ #

class TestGetExpense:
    def test_returns_the_owners_row(self, demo_id, expense_id):
        row = db_module.get_expense(expense_id, demo_id)
        assert dict(row) == {
            "id": expense_id,
            "amount": 42.5,
            "category": "Food",
            "date": "2024-03-15",
            "description": "Team lunch",
        }

    def test_returns_none_for_another_user(self, other_user, expense_id):
        assert db_module.get_expense(expense_id, other_user["id"]) is None

    def test_returns_none_for_missing_expense(self, demo_id):
        assert db_module.get_expense(999999, demo_id) is None

    def test_closes_its_connection(self, demo_id, tracked_connections):
        db_module.get_expense(1, demo_id)
        assert tracked_connections, "Expected a connection to be opened"
        assert all(c.closed for c in tracked_connections)


class TestUpdateExpense:
    def test_updates_and_commits_the_owners_row(self, demo_id, expense_id):
        db_module.update_expense(
            expense_id, demo_id, 7.25, "Other", "2024-01-02", None
        )
        assert get_row(expense_id) == {
            "id": expense_id,
            "user_id": demo_id,
            "amount": 7.25,
            "category": "Other",
            "date": "2024-01-02",
            "description": None,
            "created_at": OLD_CREATED_AT,
        }

    def test_another_user_cannot_update(self, other_user, expense_id):
        before = expense_snapshot()
        db_module.update_expense(
            expense_id, other_user["id"], 7.25, "Other", "2024-01-02", "x"
        )
        assert expense_snapshot() == before

    def test_missing_expense_changes_and_creates_nothing(self, demo_id):
        before = expense_snapshot()
        db_module.update_expense(
            999999, demo_id, 7.25, "Other", "2024-01-02", "x"
        )
        assert expense_snapshot() == before

    def test_closes_connection_on_success(
        self, demo_id, expense_id, tracked_connections
    ):
        db_module.update_expense(
            expense_id, demo_id, 7.25, "Other", "2024-01-02", None
        )
        assert tracked_connections, "Expected a connection to be opened"
        assert all(c.closed for c in tracked_connections)

    def test_closes_connection_on_failure(
        self, demo_id, expense_id, tracked_connections
    ):
        with pytest.raises(sqlite3.IntegrityError):
            db_module.update_expense(
                expense_id, demo_id, None, "Other", "2024-01-02", None
            )
        assert tracked_connections, "Expected a connection to be opened"
        assert all(c.closed for c in tracked_connections)


class TestRecentTransactions:
    def test_each_transaction_includes_its_id(self, demo_id, expense_id):
        rows = get_recent_transactions(
            demo_id, date_from=MARCH["from"], date_to=MARCH["to"]
        )
        assert [r["id"] for r in rows] == [expense_id]
