import os
import sqlite3
from datetime import date

from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database.db import create_user, get_user_by_email, init_db, seed_db
from database.queries import (
    RECENT_LIMIT,
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
    get_user_by_id,
)

app = Flask(__name__)
app.secret_key = os.environ.get("SPENDLY_SECRET_KEY", "dev-only-insecure-key")

with app.app_context():
    init_db()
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


@app.route("/profile")
def profile():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))
    user = get_user_by_id(user_id)
    if user is None:
        session.clear()
        return redirect(url_for("login"))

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
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))
    if get_user_by_id(user_id) is None:
        session.clear()
        return redirect(url_for("login"))

    return render_template("analytics.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #


@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
