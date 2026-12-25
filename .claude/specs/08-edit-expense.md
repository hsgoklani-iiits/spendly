# Spec: Edit Expense

## Overview
Spendly lets a user record an expense, but a mistake in the amount, category, date
or description cannot be corrected: `/expenses/<id>/edit` is still a stub. This step
replaces the stub with a pre-filled form that lets a logged-in user change one of
their own expenses, and adds an "Edit" link to each row of the transaction list on
`/profile`. It reuses the validation from Step 7 and comes before delete (Step 9),
which will use the same per-row actions and ownership check.

## Depends on
- Step 1: Database setup (`expenses` table, `get_db()`)
- Step 3: Login / Logout (`session["user_id"]` is set on login)
- Step 5: Backend routes for profile (the transaction list on `/profile`)
- Step 6: Date filter (older expenses can be reached, then edited)
- Step 7: Add expense (`CATEGORIES`, `_parse_expense_form`, the form layout)

## Routes
- `GET /expenses/<int:id>/edit` — render the form filled with the saved values — logged-in
- `POST /expenses/<int:id>/edit` — validate, update the expense and redirect to
  `/profile`; re-render the form with an error on failure — logged-in

The existing `edit_expense` stub gains `methods=["GET", "POST"]`. No new URLs.

## Database changes
No schema changes. `expenses` in `database/db.py` already has every column needed.

Additions to `database/db.py`:
- `get_expense(expense_id, user_id)` — returns the row (`id`, `amount`, `category`,
  `date`, `description`) only when it belongs to `user_id`, otherwise `None`
- `update_expense(expense_id, user_id, amount, category, expense_date, description)` —
  updates one row with `WHERE id = ? AND user_id = ?`, commits, and closes the
  connection in a `finally` block

`user_id` and `created_at` are never changed by an edit.

Change to `database/_tx.py`: `get_recent_transactions()` also selects and returns
`id`, so each row can link to its edit page.

## Templates
- **Create:** `templates/edit_expense.html` — extends `base.html`; same fields, limits
  and layout as `add_expense.html`, with:
  - heading "Edit expense"
  - `action` set to `url_for('edit_expense', id=...)`
  - every field pre-filled, the amount shown with 2 decimals, the saved category
    selected and a `NULL` description shown as an empty field
  - a "Save changes" button and a "Cancel" link to `url_for('profile')`
  - an error message area with `role="alert"`
- **Modify:** `templates/profile.html` — add an actions column to the transaction
  table with an "Edit" link per row to `url_for('edit_expense', id=t.id)`; give the
  column header a screen-reader-only label and each link an `aria-label` that
  identifies its row; change the empty-row `colspan` from 4 to 5

## Files to change
- `app.py` — implement `edit_expense`, import `get_expense` and `update_expense`,
  import `abort`
- `database/db.py` — add `get_expense()` and `update_expense()`
- `database/_tx.py` — include `id` in each transaction
- `templates/profile.html` — "Edit" link column
- `static/css/profile.css` — style the actions column, including the mobile layout
- `tests/test_queries_transactions.py` — the assertion on the exact set of
  transaction keys must include `id`
- `CLAUDE.md` — mark `/expenses/<id>/edit` as implemented in the route table

## Files to create
- `templates/edit_expense.html`
- `static/css/edit_expense.css`

Tests for this step are written afterwards with `/test-feature 08-edit-expense`.

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug (no auth changes in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles; page styles go in `static/css/edit_expense.css`
- No JavaScript needed; this is a plain POST form
- DB logic lives in `database/`, not in the route
- Internal links and the form `action` use `url_for()`
- Guard both methods with `_session_user()`; if it returns `None`, redirect to `/login`
- Take `user_id` from the session only and the expense id from the URL only, never
  from the form
- If the expense does not exist or belongs to another user, call `abort(404)` for
  both `GET` and `POST`, so the two cases cannot be told apart
- An id too large for SQLite must also give a 404, not a server error
- Validate with the existing `_parse_expense_form()`; do not write a second set of rules
- On failure, re-render with status 200, one specific error message and everything
  the user typed still filled in; the saved expense stays unchanged
- On success, redirect (302) to `url_for('profile')`
- Leave the delete stub unchanged
- Existing tests must keep passing
- Do not change the port (5001)

## Definition of done
- [ ] Visiting `/expenses/<id>/edit` while logged out redirects to `/login`
- [ ] Posting to it while logged out redirects to `/login` and changes nothing
- [ ] Every row in the transaction list on `/profile` has an "Edit" link that opens
      the form for that expense, with and without a date filter
- [ ] The form loads with the saved amount, category, date and description
- [ ] A valid change redirects to `/profile`, and the list, total and category
      breakdown show the new values
- [ ] Editing updates the existing row; the transaction count does not change
- [ ] Clearing the description saves it, and the list shows "—"
- [ ] An empty, zero, negative or non-numeric amount, a category outside the list or
      a malformed date shows an error and changes nothing
- [ ] After a failed submit, the entered values are still in the form
- [ ] Opening or posting to a non-existent expense, or another user's expense,
      returns 404 and changes nothing
- [ ] "Cancel" returns to `/profile` without saving
- [ ] The form and the transaction table are usable at a 375px screen width
- [ ] `pytest` passes
