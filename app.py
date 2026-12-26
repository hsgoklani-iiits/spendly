import math
import os
import sqlite3
from datetime import date

from flask import Flask, abort, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database.db import (
    CATEGORIES,
    create_expense,
    create_user,
    delete_expense as delete_expense_row,
    get_expense,
    get_user_by_email,
    init_db,
    seed_db,
    update_expense,
)
from database.queries import (
    RECENT_LIMIT,
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
    get_user_by_id,
)

app = Flask(__name__)
app.secret_key = os.environ.get("SPENDLY_SECRET_KEY", "dev-only-insecure-key")
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

MAX_AMOUNT = 10_000_000
MAX_DESCRIPTION_LENGTH = 200

with app.app_context():
    init_db()
    # The demo account has a public password, so deployments turn it off
    if os.environ.get("SPENDLY_SEED_DEMO", "1") == "1":
        seed_db()


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        if session.get("user_id"):
            return redirect(url_for("profile"))
        return render_template("register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    local, at, domain = email.partition("@")
    error = None
    if not name:
        error = "Name is required."
    elif not (local and at and domain):
        error = "Enter a valid email address."
    elif len(password) < 8:
        error = "Password must be at least 8 characters."
    else:
        try:
            create_user(name, email, password)
        except sqlite3.IntegrityError:
            error = "An account with this email already exists."

    if error:
        return render_template("register.html", error=error, name=name, email=email)
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if session.get("user_id"):
            return redirect(url_for("profile"))
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email:
        error = "Email is required."
    elif not password:
        error = "Password is required."
    else:
        user = get_user_by_email(email)
        if user is None or not check_password_hash(user["password_hash"], password):
            error = "Invalid email or password."
        else:
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            return redirect(url_for("profile"))

    return render_template("login.html", error=error, email=email)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("landing"))


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


def _parse_date(raw):
    """Return raw as an ISO date string, or None if it is empty or not a date."""
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError:
        return None


def _parse_date_filter(raw_from, raw_to):
    """Return (date_from, date_to, error). Dates are ISO strings or None."""
    date_from, date_to = _parse_date(raw_from), _parse_date(raw_to)
    error = None
    if (raw_from and not date_from) or (raw_to and not date_to):
        error = "Enter dates in YYYY-MM-DD format."
    elif date_from and date_to and date_from > date_to:
        error = '"From" date must be on or before "To" date.'
    return date_from, date_to, error


def _session_user():
    """Return the signed-in user, or None. A stale session is cleared."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    user = get_user_by_id(user_id)
    if user is None:
        session.clear()
    return user


@app.route("/profile")
def profile():
    user = _session_user()
    if user is None:
        return redirect(url_for("login"))
    user_id = user["id"]

    raw_from = request.args.get("from", "").strip()
    raw_to = request.args.get("to", "").strip()
    form_from, form_to, error = _parse_date_filter(raw_from, raw_to)
    date_from, date_to = (None, None) if error else (form_from, form_to)
    is_filtered = bool(date_from or date_to)

    return render_template(
        "profile.html",
        user=user,
        stats=get_summary_stats(user_id, date_from, date_to),
        transactions=get_recent_transactions(
            user_id,
            limit=None if is_filtered else RECENT_LIMIT,
            date_from=date_from,
            date_to=date_to,
        ),
        categories=get_category_breakdown(user_id, date_from, date_to),
        form_from=form_from or "",
        form_to=form_to or "",
        error=error,
        is_filtered=is_filtered,
        has_params=bool(raw_from or raw_to),
    )


@app.route("/analytics")
def analytics():
    if _session_user() is None:
        return redirect(url_for("login"))

    return render_template("analytics.html")


def _parse_expense_form(form):
    """Return (values, error). values is None when there is an error."""
    try:
        amount = round(float(form.get("amount", "")), 2)
    except ValueError:
        amount = math.nan
    # nan and inf both fail this range check
    if not 0.01 <= amount <= MAX_AMOUNT:
        return None, "Enter an amount between ₹0.01 and ₹1,00,00,000."

    category = form.get("category", "")
    if category not in CATEGORIES:
        return None, "Choose a category from the list."

    expense_date = _parse_date(form.get("date", "").strip())
    if not expense_date:
        return None, "Enter a valid date."

    description = form.get("description", "").strip()
    if len(description) > MAX_DESCRIPTION_LENGTH:
        return None, f"Description must be {MAX_DESCRIPTION_LENGTH} characters or fewer."

    values = {
        "amount": amount,
        "category": category,
        "expense_date": expense_date,
        "description": description or None,
    }
    return values, None


def _render_expense_form(template, **context):
    return render_template(
        template,
        categories=CATEGORIES,
        max_amount=MAX_AMOUNT,
        max_description_length=MAX_DESCRIPTION_LENGTH,
        **context,
    )


@app.route("/expenses/add", methods=["GET", "POST"])
def add_expense():
    user = _session_user()
    if user is None:
        return redirect(url_for("login"))

    form, error = {"date": date.today().isoformat()}, None
    if request.method == "POST":
        form = request.form
        values, error = _parse_expense_form(form)
        if not error:
            create_expense(user["id"], **values)
            return redirect(url_for("profile"))

    return _render_expense_form("add_expense.html", form=form, error=error)


@app.route("/expenses/<int:id>/edit", methods=["GET", "POST"])
def edit_expense(id):
    user = _session_user()
    if user is None:
        return redirect(url_for("login"))
    expense = get_expense(id, user["id"])
    if expense is None:
        abort(404)

    error = None
    if request.method == "POST":
        form = request.form
        values, error = _parse_expense_form(form)
        if not error:
            update_expense(id, user["id"], **values)
            return redirect(url_for("profile"))
    else:
        form = {
            "amount": f"{expense['amount']:.2f}",
            "category": expense["category"],
            "date": expense["date"],
            "description": expense["description"] or "",
        }

    return _render_expense_form(
        "edit_expense.html", expense_id=id, form=form, error=error
    )


@app.route("/expenses/<int:id>/delete", methods=["GET", "POST"])
def delete_expense(id):
    user = _session_user()
    if user is None:
        return redirect(url_for("login"))
    expense = get_expense(id, user["id"])
    if expense is None:
        abort(404)

    if request.method == "POST":
        delete_expense_row(id, user["id"])
        return redirect(url_for("profile"))

    return render_template("delete_expense.html", expense=expense)


if __name__ == "__main__":
    app.run(debug=True, port=5001)
