"""Tests for the /analytics "Coming Soon" page and its navbar link."""


def login(client):
    client.post("/login", data={"email": "demo@spendly.com", "password": "demo123"})


def test_logged_out_visit_redirects_to_login(client):
    response = client.get("/analytics")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_stale_session_is_cleared_and_redirected(client):
    with client.session_transaction() as sess:
        sess["user_id"] = 9999

    response = client.get("/analytics")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_logged_in_visit_renders_coming_soon(client):
    login(client)

    response = client.get("/analytics")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "COMING SOON" in html
    assert "Advanced Analytics" in html
    assert "css/analytics.css" in html


def test_nav_link_hidden_when_logged_out(client):
    html = client.get("/").get_data(as_text=True)

    assert 'href="/analytics"' not in html


def test_nav_link_active_only_on_analytics_page(client):
    login(client)

    analytics_html = client.get("/analytics").get_data(as_text=True)
    profile_html = client.get("/profile").get_data(as_text=True)

    assert 'aria-current="page"' in analytics_html
    assert 'class="nav-link active"' in analytics_html
    assert 'href="/analytics"' in profile_html
    assert 'class="nav-link active"' not in profile_html
