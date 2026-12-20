# Spec: Login and Logout

## Overview

Turn the existing `/login` page into a working sign-in flow and replace the `/logout` stub with a real sign-out. Today `GET /login` only renders the form, and submitting it fails because the route does not accept POST. This step checks the submitted credentials against the `users` table, starts a Flask session for the user, and lets them end it again. It is the first step that introduces sessions, and every later logged-in feature (profile, add/edit/delete expense) depends on it.

## Depends on

- Step 1 — Database setup (`get_db()`, `users` table)
- Step 2 — Registration (`get_user_by_email()`, users with werkzeug password hashes, redirect to `/login` after sign-up)

## Routes

- `GET /login` — render the sign-in form — public (already exists; a visitor who is already signed in is redirected to `/`)
- `POST /login` — validate the credentials, start a session, redirect to `/` on success, re-render the form with an error on failure — public
- `GET /logout` — clear the session and redirect to `/` — public (harmless if nobody is signed in)

The existing `login` view gains `methods=["GET", "POST"]`. The existing `logout` stub is replaced with a real view. No new URLs are added.

`GET /register` also redirects to `/` when the visitor is already signed in. `POST /register` behaviour is unchanged.

## Database changes

No database changes. The `users` table already has everything needed.

No new helpers are required: `get_user_by_email(email)` from Step 2 returns the row, and the route verifies the password with `check_password_hash` against `row["password_hash"]`.

## Templates

- **Create:** none
- **Modify:**
  - `templates/login.html`
    - Change `action="/login"` to `action="{{ url_for('login') }}"`.
    - Re-populate the `email` input after a failed submit (never the password).
    - Keep the existing `{% if error %}` block for showing errors.
  - `templates/base.html`
    - In the navbar, show `Sign in` and `Get started` only when no user is signed in. When `session.user_id` is set, show the user's name and a `Sign out` link built with `url_for('logout')`.

Errors use the `error` template variable, not flash messages.

## Files to change

- `app.py`
  - Set `app.secret_key` (read from an environment variable, with a development fallback).
  - Import `session` and `check_password_hash`.
  - Make `/login` accept POST and handle the form.
  - Replace the `/logout` stub.
  - Redirect signed-in visitors away from `/login` and `/register`.
- `templates/login.html` — `url_for` action, keep the entered email after an error
- `templates/base.html` — signed-in vs signed-out navbar
- `CLAUDE.md` — update the route table (`/login` handles POST, `/logout` is implemented)
- `tests/conftest.py` — add a `login` helper fixture only if it keeps the new tests short; do not change existing fixtures

## Files to create

- `tests/test_auth.py` — pytest tests for login and logout (see Definition of done)

## New dependencies

No new dependencies. Sessions use Flask's built-in signed cookie session.

## Rules for implementation

- No SQLAlchemy or ORMs
- Parameterised queries only — never f-strings or string formatting in SQL
- Passwords verified with werkzeug (`check_password_hash`); never log or echo the plain password
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- DB logic lives in `database/db.py` only, never inline in the route. Reuse `get_user_by_email()`
- The route does one thing: read the form, call the helper, check the hash, set the session, redirect or render
- The secret key comes from an environment variable (for example `SPENDLY_SECRET_KEY`) with a clearly named development fallback. Never hardcode a production secret
- Normalise the email the same way registration does (strip and lowercase) before the lookup
- Validation and checks, in this order:
  1. `email` and `password` are both non-empty (after stripping the email)
  2. a user with that email exists
  3. `check_password_hash(row["password_hash"], password)` is true
- Steps 2 and 3 must fail with the **same** message, `Invalid email or password.`, so the form never reveals whether an email is registered. A missing field gets its own message
- On failure, re-render `login.html` with `error=<message>`, status 200, and the entered `email` passed back
- On success, call `session.clear()` first, then store `user_id` and `user_name` in the session, then redirect to `url_for('landing')`. Do not redirect to `/profile`: it is still a stub (Step 4)
- `GET /logout` calls `session.clear()` and redirects to `url_for('landing')`. It must not raise an error when no one is signed in
- Store only `user_id` and `user_name` in the session. Never store the password hash
- Use `abort()` for HTTP errors, never bare error strings
- Do not implement any other stub route (`/profile`, `/expenses/...`) and do not add login-required protection to them. That belongs to the steps that implement them
- Do not change the port (5001)

## Definition of done

- [ ] `GET /login` still renders the form with status 200 for a signed-out visitor
- [ ] Submitting the form no longer fails with 405
- [ ] Logging in as the seeded demo user (`demo@spendly.com` / `demo123`) redirects (302) to `/`
- [ ] After a successful login the session holds the user's `user_id` and `user_name`, and the navbar shows the name and a `Sign out` link instead of `Sign in` and `Get started`
- [ ] The email is matched case-insensitively and ignoring surrounding spaces (`  Demo@Spendly.com ` works)
- [ ] A wrong password and an unknown email both show exactly `Invalid email or password.` and create no session
- [ ] An empty email or empty password shows a specific error and creates no session
- [ ] After a failed submit, the email field keeps what was typed and the password field is empty
- [ ] A user who registers through `/register` can then log in with the same credentials
- [ ] `GET /logout` clears the session, redirects (302) to `/`, and the navbar returns to `Sign in` and `Get started`
- [ ] `GET /logout` with no active session redirects to `/` without an error
- [ ] A signed-in visitor who opens `/login` or `/register` is redirected to `/`
- [ ] The `/login` form `action` and the `Sign out` link are generated with `url_for`, not hardcoded
- [ ] The session secret is read from an environment variable and the repository contains no real secret
- [ ] No SQL string formatting anywhere; every query uses `?` placeholders
- [ ] `/profile` and the `/expenses/...` stubs are unchanged
- [ ] `pytest` passes (existing registration tests included), and the tests use a temporary database, not `expense_tracker.db`
- [ ] The app starts with `python app.py` on port 5001 without errors
