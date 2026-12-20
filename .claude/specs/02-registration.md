# Spec: Registration

## Overview

Turn the existing `/register` page into a working sign-up flow. Today `GET /register` only renders the form, and submitting it returns a 405 because the route does not accept POST. This step adds form handling: validate the input, hash the password, create the user in SQLite, and send the visitor on to the login page. It is the first step that writes user-supplied data to the database, and login and sessions build on it.

## Depends on

- Step 1 — Database setup (`get_db()`, `init_db()`, `users` table with a UNIQUE `email` column)

## Routes

- `GET /register` — render the empty registration form — public (already exists, unchanged)
- `POST /register` — validate the form, create the user, redirect to `/login` on success, re-render the form with an error on failure — public

The existing `register` view function gains `methods=["GET", "POST"]`. No new URLs are added.

## Database changes

No database changes. The `users` table already has `name`, `email` (UNIQUE, NOT NULL), `password_hash` and `created_at`.

New helpers in `database/db.py` (functions only, no schema change):

- `create_user(name, email, password)` — hashes the password with `generate_password_hash`, inserts the row with a parameterised query, commits, and returns the new user id. A duplicate email raises `sqlite3.IntegrityError`, which is not caught inside the helper.
- `get_user_by_email(email)` — returns the matching `sqlite3.Row` or `None`. Login (a later step) will reuse it.

Both helpers open their connection with `get_db()` and close it in a `finally` block.

## Templates

- **Create:** none
- **Modify:**
  - `templates/register.html`
    - Change `action="/register"` to `action="{{ url_for('register') }}"`.
    - Re-populate the `name` and `email` inputs after a failed submit (never the password).
    - Keep the existing `{% if error %}` block for showing errors.

`base.html` is not changed. Errors use the `error` template variable, not flash messages.

## Files to change

- `app.py` — allow POST on `/register`, add the form handling, import `request`, `redirect` and `url_for`
- `database/db.py` — add `create_user()` and `get_user_by_email()`
- `templates/register.html` — `url_for` action, keep entered values after an error
- `CLAUDE.md` — update the route table (`/register` now handles POST) and remove the stale "`db.py` is empty" warning

## Files to create

- `tests/test_registration.py` — pytest tests for the registration flow (see Definition of done)
- `tests/conftest.py` — fixtures that point `DB_PATH` at a temporary database so tests never touch `expense_tracker.db`

## New dependencies

No new dependencies. `pytest` and `pytest-flask` are already in `requirements.txt`.

## Rules for implementation

- No SQLAlchemy or ORMs
- Parameterised queries only — never f-strings or string formatting in SQL
- Passwords hashed with werkzeug (`generate_password_hash`); never store or log the plain password
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- DB logic lives in `database/db.py` only, never inline in the route
- The route does one thing: read the form, call the helpers, render or redirect
- Validation, run server-side in this order:
  1. `name` is not empty after `strip()`
  2. `email` is not empty and contains `@` with text on both sides (a basic format check), lowercased and stripped before use
  3. `password` is at least 8 characters
  4. the email is not already registered
- A duplicate email is detected by catching `sqlite3.IntegrityError` from `create_user()`, not only by a pre-check, so concurrent sign-ups cannot slip through
- On a validation failure, re-render `register.html` with `error=<message>` and status 200, with the entered `name` and `email` passed back
- On success, redirect to `url_for('login')`. Do not create a session; login is a later step
- Do not reveal anything beyond "an account with this email already exists" for duplicates
- Use `abort()` for HTTP errors, never bare error strings
- Do not implement any stub route (`/logout`, `/profile`, `/expenses/...`)
- Do not change the port (5001)

## Definition of done

- [ ] `GET /register` still renders the form with status 200
- [ ] Submitting the form no longer returns 405
- [ ] A valid submission creates a row in `users` and redirects (302) to `/login`
- [ ] The stored `password_hash` is a werkzeug hash and is not equal to the submitted password
- [ ] The stored email is lowercased and stripped
- [ ] Submitting an email that already exists (for example `demo@spendly.com`) shows an error and creates no second row
- [ ] The same email in a different case (`Demo@Spendly.com`) is also rejected as a duplicate
- [ ] An empty name, a malformed email, or a password shorter than 8 characters each show a specific error and create no row
- [ ] After a failed submit, the name and email fields keep what was typed, and the password field is empty
- [ ] The form `action` is generated with `url_for('register')`, not hardcoded
- [ ] No SQL string formatting anywhere; every query uses `?` placeholders
- [ ] `pytest` passes, and the tests use a temporary database, not `expense_tracker.db`
- [ ] The app starts with `python app.py` on port 5001 without errors
