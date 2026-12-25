from database._common import slug
from database.db import get_db


RECENT_LIMIT = 10


def get_recent_transactions(
    user_id, limit=RECENT_LIMIT, date_from=None, date_to=None
):
    """Newest first. limit=None returns every matching row."""
    params = {
        "user_id": user_id,
        "date_from": date_from,
        "date_to": date_to,
        # SQLite reads a negative LIMIT as "no limit"
        "limit": -1 if limit is None else limit,
    }
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT id, date, description, category, amount FROM expenses "
            "WHERE user_id = :user_id "
            "AND (:date_from IS NULL OR date >= :date_from) "
            "AND (:date_to IS NULL OR date <= :date_to) "
            "ORDER BY date DESC, id DESC LIMIT :limit",
            params,
        ).fetchall()
    finally:
        conn.close()
    return [
        {
            "id": row["id"],
            "date": row["date"],
            "description": row["description"] or "",
            "category": row["category"],
            "slug": slug(row["category"]),
            "amount": float(row["amount"]),
        }
        for row in rows
    ]
