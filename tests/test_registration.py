import sqlite3

import pytest
from werkzeug.security import check_password_hash

import database.db as db_module

VALID = {"name": "Test User", "email": "test@example.com", "password": "password123"}


def post(client, **overrides):
    return client.post("/register", data={**VALID, **overrides})


def test_get_register_renders_form(client):
    resp = client.get("/register")
    assert resp.status_code == 200
    assert b'name="email"' in resp.data
    assert b'action="/register"' in resp.data


def test_valid_signup_redirects_to_login(client):
    resp = post(client)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_valid_signup_creates_hashed_user(client, user_count):
    before = user_count()
    post(client)
    assert user_count() == before + 1
    row = db_module.get_user_by_email("test@example.com")
    assert row["name"] == "Test User"
    assert row["password_hash"] != "password123"
    assert check_password_hash(row["password_hash"], "password123")


def test_email_is_stripped_and_lowercased(client):
    post(client, email="  Test@Example.COM ")
    assert db_module.get_user_by_email("test@example.com") is not None


def test_no_session_created(client):
    resp = post(client)
    assert "Set-Cookie" not in resp.headers


@pytest.mark.parametrize("email", ["demo@spendly.com", "Demo@Spendly.com"])
def test_duplicate_email_rejected(client, user_count, email):
    before = user_count()
    resp = post(client, email=email)
    assert resp.status_code == 200
    assert b"already exists" in resp.data
    assert user_count() == before


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"name": ""}, b"Name is required"),
        ({"name": "   "}, b"Name is required"),
        ({"email": ""}, b"valid email"),
        ({"email": "nope"}, b"valid email"),
        ({"email": "@x.com"}, b"valid email"),
        ({"email": "a@"}, b"valid email"),
        ({"password": "short"}, b"at least 8"),
        ({"password": "1234567"}, b"at least 8"),
    ],
)
def test_validation_errors(client, user_count, overrides, message):
    before = user_count()
    resp = post(client, **overrides)
    assert resp.status_code == 200
    assert message in resp.data
    assert user_count() == before


def test_missing_name_field(client, user_count):
    before = user_count()
    resp = client.post(
        "/register", data={"email": "x@y.com", "password": "password123"}
    )
    assert resp.status_code == 200
    assert b"Name is required" in resp.data
    assert user_count() == before


def test_validation_order(client):
    resp = post(client, name="", email="bad", password="x")
    assert b"Name is required" in resp.data
    resp = post(client, email="bad", password="x")
    assert b"valid email" in resp.data


def test_password_exactly_8_chars_ok(client):
    assert post(client, password="12345678").status_code == 302


def test_failed_submit_repopulates_name_and_email_not_password(client):
    resp = post(client, password="short")
    assert b'value="Test User"' in resp.data
    assert b'value="test@example.com"' in resp.data
    assert b"short" not in resp.data.replace(b"Password must be", b"")


def test_repopulated_value_is_escaped(client):
    resp = post(client, name="<script>x</script>", password="short")
    assert b"<script>x</script>" not in resp.data


def test_create_user_duplicate_raises(app):
    with app.app_context():
        db_module.create_user("A", "dup@example.com", "password123")
        with pytest.raises(sqlite3.IntegrityError):
            db_module.create_user("B", "dup@example.com", "password123")


def test_get_user_by_email(app):
    with app.app_context():
        assert db_module.get_user_by_email("demo@spendly.com") is not None
        assert db_module.get_user_by_email("nobody@example.com") is None


def test_tests_use_temp_db():
    assert not db_module.DB_PATH.endswith("expense_tracker.db")
