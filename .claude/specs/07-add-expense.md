# Spec: Add Expense

## Overview
Spendly can show a user's expenses but offers no way to record one: `/expenses/add`
is still a stub, so the only data is what `seed_db()` inserts. This step replaces
the stub with a form that lets a logged-in user save an expense (amount, category,
date and optional description) to SQLite. It is the first step that writes expense
data, and the edit and delete steps (8 and 9) build on it.

## Depends on
- Step 1: Database setup (`expenses` table, `get_db()`)
- Step 3: Login / Logout (`session["user_id"]` is set on login)
- Step 5: Backend routes for profile (saved expenses appear on `/profile`)
- Step 6: Date filter (an expense dated in the past or future can be found by range)

## Routes
- `GET /expenses/add` — render the empty form, with the date set to today — logged-in
- `POST /expenses/add` — validate, save the expense and redirect to `/profile`;
  re-render the form with an error on failure — logged-in

The existing `add_expense` stub gains `methods=["GET", "POST"]`. No new URLs.

## Database changes
No schema changes. `expenses` in `database/db.py` already has `user_id`, `amount`,
`category`, `date`, `description` and `created_at`.

Additions to `database/db.py`:
- `CATEGORIES` — the fixed list from Step 1: Food, Transport, Bills, Health,
  Entertainment, Shopping, Other
- `create_expense(user_id, amount, category, expense_date, description)` — inserts one row
  with a parameterised query, commits, closes the connection in a `finally` block
  and returns the new id

## Templates
- **Create:** `templates/add_expense.html` — extends `base.html`; a `method="post"`
  form with:
  - `amount` — number input, `step="0.01"`, `min="0.01"`, required, labelled in ₹
  - `category` — select built from `CATEGORIES`, required, with no category preselected
  - `date` — date input, required
  - `description` — text input, optional, `maxlength="200"`
  - a "Save expense" button and a "Cancel" link to `url_for('profile')`
  - an error message area with `role="alert"`
- **Modify:** `templates/profile.html` — add an "Add expense" link to
  `url_for('add_expense')`

## Files to change
- `app.py` — implement `add_expense`, import `create_expense` and `CATEGORIES`
- `database/db.py` — add `CATEGORIES` and `create_expense()`
- `templates/profile.html` — "Add expense" link
- `static/css/profile.css` — placement of that link, including the mobile layout
- `CLAUDE.md` — mark `/expenses/add` as implemented in the route table

## Files to create
- `templates/add_expense.html`
- `static/css/add_expense.css`

Tests are written afterwards with `/test-feature 07-add-expense`.

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug (no auth changes in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles; page styles go in `static/css/add_expense.css`
- No JavaScript needed; this is a plain POST form
- DB logic lives in `database/`, not in the route
- Internal links and the form `action` use `url_for()`
- Guard both methods the same way `/profile` does: with no `user_id` in the session,
  or a user that no longer exists, redirect to `/login` (clearing a stale session)
- Take `user_id` from the session only, never from the form
- Validate on the server, even where the HTML input already restricts the value:
  - `amount` parses as a number, is finite (reject `nan` and `inf`), is at least
    0.01 after rounding to 2 decimals and is at most 10,000,000
  - `category` is exactly one of `CATEGORIES`
  - `date` parses with `datetime.date.fromisoformat`; store its `.isoformat()`
    result. Past and future dates are both allowed
  - `description` is stripped, is at most 200 characters, and is stored as `NULL`
    when empty
- On failure, re-render with status 200, one specific error message and everything
  the user typed still filled in
- On success, redirect (302) to `url_for('profile')` so a refresh does not submit twice
- Leave the edit and delete stubs unchanged
- Existing tests must keep passing
- Do not change the port (5001)

## Definition of done
- [ ] Visiting `/expenses/add` while logged out redirects to `/login`
- [ ] Posting to `/expenses/add` while logged out redirects to `/login` and saves nothing
- [ ] While logged in, the form loads with today's date and all seven categories
- [ ] The "Add expense" link on `/profile` opens the form
- [ ] A valid submission redirects to `/profile`, and the total and transaction count
      include the new expense
- [ ] An expense dated today with an empty description appears in the list with "—"
- [ ] An empty, zero, negative or non-numeric amount shows an error and saves nothing
- [ ] A category outside the list or a malformed date shows an error and saves nothing
- [ ] After a failed submit, the entered values are still in the form
- [ ] A new expense is visible only to the user who added it
- [ ] "Cancel" returns to `/profile` without saving
- [ ] The form is usable at a 375px screen width
- [ ] `pytest` passes
