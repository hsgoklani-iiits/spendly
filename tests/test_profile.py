import os
import re

DEMO = {"email": "demo@spendly.com", "password": "demo123"}
TEMPLATE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "templates",
    "profile.html",
)


def login(client):
    return client.post("/login", data=DEMO)


def test_profile_redirects_when_logged_out(client):
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_profile_ok_when_logged_in(client):
    login(client)
    assert client.get("/profile").status_code == 200


def test_profile_shows_user_info(client):
    login(client)
    html = client.get("/profile").data
    assert b"Demo User" in html
    assert b"demo@spendly.com" in html
    assert b"Member since" in html


def test_profile_shows_stats(client):
    login(client)
    html = client.get("/profile").data
    assert "₹350.25".encode() in html
    assert b"Top category" in html
    assert b"Bills" in html
    assert b"Transactions" in html


def test_profile_transaction_table_rows(client):
    login(client)
    html = client.get("/profile").data.decode()
    assert html.count('class="badge ') == 8
    assert "<table" in html
    assert "None" not in html


def test_profile_transactions_newest_first(client):
    login(client)
    html = client.get("/profile").data.decode()
    assert html.index("Groceries") < html.index("Lunch at cafe")


def test_profile_category_breakdown(client):
    login(client)
    html = client.get("/profile").data.decode()
    assert html.count("profile-cat-row") == 7
    percents = [int(p) for p in re.findall(r"· (\d+)%", html)]
    assert sum(percents) == 100


def test_profile_new_user_sees_empty_state(client):
    client.post(
        "/register",
        data={"name": "New Person", "email": "new@example.com", "password": "password123"},
    )
    client.post("/login", data={"email": "new@example.com", "password": "password123"})
    resp = client.get("/profile")
    html = resp.data.decode()
    assert resp.status_code == 200
    assert "₹0.00" in html
    assert "No transactions yet." in html
    assert "No spending to show yet." in html
    assert "profile-cat-row" not in html


def test_profile_stale_session_redirects_to_login(client):
    with client.session_transaction() as sess:
        sess["user_id"] = 9999
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_profile_navbar_logged_in(client):
    login(client)
    html = client.get("/profile").data
    assert b"Sign out" in html
    assert b"Get started" not in html


def test_profile_loads_its_stylesheet(client):
    login(client)
    assert b"css/profile.css" in client.get("/profile").data


def test_profile_template_has_no_hex_or_inline_style():
    with open(TEMPLATE, encoding="utf-8") as f:
        src = f.read()
    assert re.search(r"#[0-9a-fA-F]{3,8}\b", src) is None
    assert "style=" not in src
