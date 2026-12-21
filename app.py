import os
import sqlite3

from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database.db import create_user, get_db, get_user_by_email, init_db, seed_db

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


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

def _profile_context():
    # Hardcoded display data. Step 5 replaces this with real DB lookups.
    return {
        "user": {
            "name": "Demo User",
            "email": "demo@spendly.com",
            "initials": "DU",
            "member_since": "January 2025",
        },
        "stats": {
            "total_spent": 18450,
            "transaction_count": 8,
            "top_category": "Food",
        },
        "transactions": [
            {"date": "2025-03-14", "description": "Lunch at cafe", "category": "Food", "slug": "food", "amount": 450},
            {"date": "2025-03-12", "description": "Metro card top-up", "category": "Travel", "slug": "travel", "amount": 1200},
            {"date": "2025-03-10", "description": "Electricity bill", "category": "Bills", "slug": "bills", "amount": 3400},
            {"date": "2025-03-07", "description": "New shoes", "category": "Shopping", "slug": "shopping", "amount": 2800},
            {"date": "2025-03-05", "description": "Pharmacy", "category": "Health", "slug": "health", "amount": 900},
            {"date": "2025-03-03", "description": "Groceries", "category": "Food", "slug": "food", "amount": 5300},
            {"date": "2025-03-02", "description": "Weekend dinner", "category": "Food", "slug": "food", "amount": 450},
            {"date": "2025-03-01", "description": "Cab to airport", "category": "Travel", "slug": "travel", "amount": 3950},
        ],
        "categories": [
            {"name": "Food", "slug": "food", "amount": 6200, "percent": 34},
            {"name": "Travel", "slug": "travel", "amount": 5150, "percent": 28},
            {"name": "Bills", "slug": "bills", "amount": 3400, "percent": 18},
            {"name": "Shopping", "slug": "shopping", "amount": 2800, "percent": 15},
            {"name": "Health", "slug": "health", "amount": 900, "percent": 5},
        ],
    }


@app.route("/profile")
def profile():
    if not session.get("user_id"):
        return redirect(url_for("login"))
    return render_template("profile.html", **_profile_context())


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
