# Spec: Delete Expense

## Overview
Spendly lets a user record and correct an expense, but an expense entered by mistake
or twice cannot be removed: `/expenses/<id>/delete` is still a stub. This step
replaces the stub so a logged-in user can permanently remove one of their own
expenses, and adds a "Delete" link next to "Edit" on each row of the transaction
list on `/profile`. Deleting cannot be undone, so the link opens a confirmation page
and only the form on that page removes the row. It is the last expense action on the
roadmap after add (Step 7) and edit (Step 8).

## Depends on
- Step 1: Database setup (`expenses` table, `get_db()`)
- Step 3: Login / Logout (`session["user_id"]` is set on login)
- Step 5: Backend routes for profile (the transaction list on `/profile`)
- Step 6: Date filter (older expenses can be reached, then deleted)
- Step 8: Edit expense (`get_expense()`, the actions column, the ownership check)

## Routes
- `GET /expenses/<int:id>/delete` — show the expense and ask the user to confirm;
  changes nothing — logged-in
- `POST /expenses/<int:id>/delete` — delete the expense and redirect to
  `/profile` — logged-in

The existing `delete_expense` stub gains `methods=["GET", "POST"]`. No new URLs.

A `GET` must never delete: links can be followed by prefetchers, browser history or
another site.

## Database changes
No schema changes.

Addition to `database/db.py`:
- `delete_expense(expense_id, user_id)` — deletes one row with
  `WHERE id = ? AND user_id = ?`, commits, and closes the connection in a `finally`
  block

`get_expense(expense_id, user_id)` already exists and is used for the ownership check.

The route function in `app.py` is also named `delete_expense`, so the helper must be
imported under another name (for example
`from database.db import delete_expense as delete_expense_row`). The endpoint name
stays `delete_expense`.

## Templates
- **Create:** `templates/delete_expense.html` — extends `base.html`, with:
  - heading "Delete expense"
  - the expense's date, description ("—" when `NULL`), category and amount
    (`₹` with 2 decimals)
  - a sentence saying that this cannot be undone
  - a `method="post"` form whose `action` is `url_for('delete_expense', id=...)`,
    with a "Delete expense" button
  - a "Cancel" link to `url_for('profile')`
- **Modify:** `templates/profile.html` — add a "Delete" link after "Edit" in each
  row's actions cell, to `url_for('delete_expense', id=t.id)`, with an `aria-label`
  that identifies its row, in the same form as the "Edit" one

## Files to change
- `app.py` — implement `delete_expense`, import the new helper, remove the
  "Placeholder routes" banner (no stubs remain under it)
- `database/db.py` — add `delete_expense()`
- `templates/profile.html` — "Delete" link in the actions column
- `static/css/profile.css` — space the two row actions and colour "Delete" with
  `var(--danger)`, checking the mobile layout
- `CLAUDE.md` — mark `/expenses/<id>/delete` as implemented in the route table

## Files to create
- `templates/delete_expense.html`
- `static/css/delete_expense.css`

Tests for this step are written afterwards with `/test-feature 09-delete-expense`.

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug (no auth changes in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles; page styles go in `static/css/delete_expense.css`
- No JavaScript; confirmation is the separate page, not `confirm()`
- DB logic lives in `database/`, not in the route
- Internal links and the form `action` use `url_for()`
- Guard both methods with `_session_user()`; if it returns `None`, redirect to `/login`
- Take `user_id` from the session only and the expense id from the URL only, never
  from the form
- If the expense does not exist or belongs to another user, call `abort(404)` for
  both `GET` and `POST`, so the two cases cannot be told apart
- An id too large for SQLite must also give a 404, not a server error
- Delete the row for real; no soft-delete column
- On success, redirect (302) to `url_for('profile')`
- CSRF protection relies on the existing `SameSite=Lax` session cookie, as for add
  and edit
- Existing tests must keep passing
- Do not change the port (5001)

## Definition of done
- [ ] Visiting `/expenses/<id>/delete` while logged out redirects to `/login`
- [ ] Posting to it while logged out redirects to `/login` and deletes nothing
- [ ] Every row in the transaction list on `/profile` has "Edit" and "Delete" links,
      with and without a date filter
- [ ] "Delete" opens a page showing that expense's date, description, category and
      amount
- [ ] Opening or reloading the confirmation page deletes nothing
- [ ] "Cancel" returns to `/profile` and the expense is still there
- [ ] Confirming redirects to `/profile`; the row is gone, and the total, transaction
      count and category breakdown are updated
- [ ] Only the chosen expense is removed, even when another one has identical values
- [ ] Deleting the last expense shows the empty state on `/profile`
- [ ] Opening or posting to a non-existent expense, another user's expense, or one
      already deleted returns 404 and changes nothing
- [ ] The confirmation page and the transaction table are usable at a 375px screen
      width
- [ ] `pytest` passes
