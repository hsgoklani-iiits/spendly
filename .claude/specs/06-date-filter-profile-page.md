# Spec: Date Filter for Profile Page

## Overview
The profile page currently summarises all of a user's expenses, with no way to
look at a particular period. This step adds a "From / To" date filter to
`/profile` so a logged-in user can narrow the summary stats, transaction list
and category breakdown to a date range. It builds on the live queries from
Step 5 and comes before the add, edit and delete expense steps.

## Depends on
- Step 1: Database setup (`expenses.date` stored as `YYYY-MM-DD` text)
- Step 3: Login / Logout (`session["user_id"]` is set on login)
- Step 4: Profile page UI
- Step 5: Backend routes for profile (live query helpers)

## Routes
No new routes. The existing `GET /profile` route (logged-in) accepts two
optional query parameters:

- `from` — start date, `YYYY-MM-DD`, inclusive
- `to` — end date, `YYYY-MM-DD`, inclusive

Either may be supplied alone, giving an open-ended range.

## Database changes
No database changes. `expenses.date` is `TEXT` in ISO format, so string
comparison orders dates correctly.

## Templates
- **Create:** none
- **Modify:** `templates/profile.html`
  - Add a filter form between the user card and the summary: `method="get"`,
    `action="{{ url_for('profile') }}"`, two labelled `<input type="date">`
    fields, and an "Apply" button
  - Keep the submitted dates filled in after applying
  - Show a "Clear" link to `url_for('profile')` when `from` or `to` is present
  - Show the validation error message when the input is rejected
  - Title the list "Transactions" when a filter is active and "Recent
    transactions" otherwise, and update the table caption to match
  - When a filter matches nothing, show "No transactions in this date range."
    and "No spending in this date range."

## Files to change
- `app.py` — read and validate `from` / `to`, pass the dates to the queries and
  the form values to the template
- `database/_stats.py` — `get_summary_stats(user_id, date_from=None, date_to=None)`
- `database/_tx.py` — `get_recent_transactions(user_id, limit=10, date_from=None, date_to=None)`
- `database/_breakdown.py` — `get_category_breakdown(user_id, date_from=None, date_to=None)`
- `templates/profile.html` — filter form, headings and empty states
- `static/css/profile.css` — filter form styles, including the mobile layout

`database/queries.py` only re-exports these helpers and needs no change.

## Files to create
No new application files. Tests are written afterwards with
`/test-feature 06-date-filter-profile-page`.

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only. Keep the SQL static, for example
  `AND (? IS NULL OR date >= ?)`; never build it with f-strings or
  concatenated values
- Passwords hashed with werkzeug (no auth changes in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles
- No JavaScript needed; the filter is a plain GET form
- DB logic stays in `database/`, not in the route
- Every query must still filter by the session's `user_id`
- Parse dates with `datetime.date.fromisoformat` and pass the parsed
  `.isoformat()` result to the queries, never the raw string
- Treat an empty parameter as not supplied
- If either date is malformed, or `from` is after `to`, render the page with
  status 200, show an error, and apply no filter
- With no filter, the list shows the latest 10 transactions, as it does now.
  With a filter, it shows every matching transaction, so the rows agree with
  the summary count
- Category percentages are calculated within the filtered range and still sum
  to 100
- The user card (name, email, member since) is not affected by the filter
- Existing tests must keep passing

## Definition of done
The seed user's expenses fall on days 1–8 of the month in which the database
was first seeded ("seed month" below).

- [ ] `/profile` with no parameters looks as before, apart from the new form:
      ₹350.25 total, 8 transactions for an untouched seed database
- [ ] Filtering from day 1 to day 3 of the seed month shows ₹162.50, 3
      transactions, top category "Bills" and 3 categories
- [ ] Setting both dates to day 8 shows 1 transaction of ₹22.75, category "Food"
- [ ] Supplying only "From" (day 7) shows 2 transactions
- [ ] Supplying only "To" (day 2) shows 2 transactions
- [ ] A range with no expenses shows ₹0.00, 0 transactions, top category "—"
      and both date-range empty messages
- [ ] The chosen dates remain in the inputs, and the URL holds `from` and `to`
- [ ] "Clear" returns to the unfiltered page
- [ ] `/profile?from=abc` and a `from` later than `to` show an error and the
      unfiltered data, with no server error
- [ ] Visiting `/profile?from=...` while logged out redirects to `/login`
- [ ] The form is usable at a 375px screen width
