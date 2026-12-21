import pytest

DEMO = {"email": "demo@spendly.com", "password": "demo123"}


def login(client, **overrides):
    return client.post("/login", data={**DEMO, **overrides})


def test_get_login_renders_form(client):
    resp = client.get("/login")
    assert resp.status_code == 200
    assert b'action="/login"' in resp.data
    assert b"Sign in" in resp.data


def test_demo_login_redirects_and_sets_session(client):
    resp = login(client)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")
    with client.session_transaction() as sess:
        assert sess["user_id"]
        assert sess["user_name"] == "Demo User"
        assert "password_hash" not in sess


def test_navbar_when_signed_in_and_out(client):
    login(client)
    html = client.get("/").data
    assert b"Demo User" in html
    assert b"Sign out" in html
    assert b"Get started" not in html

    client.get("/logout")
    html = client.get("/").data
    assert b"Sign out" not in html
    assert b"Get started" in html


def test_email_is_trimmed_and_case_insensitive(client):
    resp = login(client, email="  Demo@Spendly.COM ")
    assert resp.status_code == 302
    with client.session_transaction() as sess:
        assert sess["user_id"]


@pytest.mark.parametrize(
    "overrides",
    [{"password": "wrong-password"}, {"email": "nobody@example.com"}],
)
def test_bad_credentials_share_one_message(client, overrides):
    resp = login(client, **overrides)
    assert resp.status_code == 200
    assert b"Invalid email or password." in resp.data
    with client.session_transaction() as sess:
        assert "user_id" not in sess


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"email": ""}, b"Email is required."),
        ({"email": "   "}, b"Email is required."),
        ({"password": ""}, b"Password is required."),
    ],
)
def test_missing_fields(client, overrides, message):
    resp = login(client, **overrides)
    assert resp.status_code == 200
    assert message in resp.data
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_failed_login_keeps_email_not_password(client):
    resp = login(client, password="wrong-password")
    assert b'value="demo@spendly.com"' in resp.data
    assert b"wrong-password" not in resp.data


def test_registered_user_can_log_in(client):
    client.post(
        "/register",
        data={"name": "New User", "email": "new@example.com", "password": "password123"},
    )
    resp = login(client, email="new@example.com", password="password123")
    assert resp.status_code == 302
    with client.session_transaction() as sess:
        assert sess["user_name"] == "New User"


def test_logout_clears_session(client):
    login(client)
    resp = client.get("/logout")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_logout_without_session_is_ok(client):
    resp = client.get("/logout")
    assert resp.status_code == 302


@pytest.mark.parametrize("path", ["/login", "/register"])
def test_signed_in_visitor_is_redirected_from_auth_pages(client, path):
    login(client)
    resp = client.get(path)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


def test_logout_link_uses_url_for(client):
    login(client)
    assert b'href="/logout"' in client.get("/").data
